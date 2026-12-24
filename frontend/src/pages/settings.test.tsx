import { screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, NetworkError, ValidationError } from '../api/books';
import { READER, mocked, resetApiMocks } from '../test/mockApi';
import { logOut, renderApp } from '../test/render';

vi.mock('../api/books', async () => (await import('../test/mockApiFactory')).default());

beforeEach(() => {
  resetApiMocks();
  mocked.listBooks.mockResolvedValue([]);
});

describe('the menu in the header', () => {
  const menuButton = () => screen.getByRole('button', { name: 'Menu' });
  const settingsLink = () => screen.queryByRole('link', { name: 'Settings' });

  it('sits right of the profile picture and opens Settings', async () => {
    const { user } = await renderApp('/');
    const profile = screen.getByRole('link', { name: 'Reader' });
    expect(profile.compareDocumentPosition(menuButton())).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(menuButton()).toHaveAttribute('aria-expanded', 'false');
    expect(settingsLink()).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Log out' })).not.toBeInTheDocument();

    await user.click(menuButton());
    expect(menuButton()).toHaveAttribute('aria-expanded', 'true');
    await user.click(settingsLink()!);
    expect(screen.getByRole('heading', { name: 'Settings' })).toBeInTheDocument();
    expect(settingsLink()).not.toBeInTheDocument(); // closed again
  });

  it('closes with Escape, a click elsewhere, the button, or tabbing on', async () => {
    const { user } = await renderApp('/');
    await user.click(menuButton());
    await user.keyboard('{Escape}');
    expect(settingsLink()).not.toBeInTheDocument();
    expect(menuButton()).toHaveFocus();

    await user.click(menuButton());
    await user.click(screen.getByRole('heading', { name: 'Your books' }));
    expect(settingsLink()).not.toBeInTheDocument();

    await user.click(menuButton());
    await user.click(menuButton());
    expect(settingsLink()).not.toBeInTheDocument();

    await user.click(menuButton());
    await user.tab();
    expect(settingsLink()).toHaveFocus();
    await user.tab();
    await user.tab();
    expect(settingsLink()).not.toBeInTheDocument();
  });

  it('says so when logging out fails, and you can try again', async () => {
    mocked.logout.mockRejectedValueOnce(new NetworkError());
    const { user } = await renderApp('/');
    await logOut(user);
    expect(await screen.findByText(/Couldn’t log out/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Log out' })).toBeEnabled();
  });
});

describe('settings and edit profile are separate pages', () => {
  it('settings has the account, not the profile', async () => {
    await renderApp('/settings');
    for (const name of ['Username', 'Password', 'Email', 'Private or public', 'Delete my account'])
      expect(screen.getByRole('region', { name })).toBeInTheDocument();
    expect(screen.queryByLabelText('Display name')).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/^Bio/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Profile picture')).not.toBeInTheDocument();
  });

  it('edit profile has the picture, display name and bio, and nothing else', async () => {
    await renderApp('/profile/edit');
    expect(screen.getByRole('heading', { name: 'Edit profile' })).toBeInTheDocument();
    expect(screen.getByLabelText('Profile picture')).toBeInTheDocument();
    expect(screen.getByLabelText('Display name')).toBeInTheDocument();
    expect(screen.getByLabelText(/^Bio/)).toBeInTheDocument();
    expect(screen.queryByRole('radio')).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/password/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /delete/i })).not.toBeInTheDocument();
  });
});

describe('settings: username', () => {
  async function open() {
    const { user } = await renderApp('/settings');
    const section = within(screen.getByRole('region', { name: 'Username' }));
    async function submit(username: string, password: string) {
      await user.clear(section.getByLabelText('Username'));
      await user.type(section.getByLabelText('Username'), username);
      await user.clear(section.getByLabelText('Current password'));
      if (password) await user.type(section.getByLabelText('Current password'), password);
      await user.click(section.getByRole('button', { name: 'Save username' }));
    }
    return { section, submit };
  }

  it('changes it, also in the header', async () => {
    mocked.changeUsername.mockResolvedValue({ ...READER, username: 'bookworm' });
    const { section, submit } = await open();
    expect(section.getByRole('button', { name: 'Save username' })).toBeDisabled();
    await submit(' BookWorm ', 'my password');
    expect(mocked.changeUsername).toHaveBeenCalledWith('bookworm', 'my password');
    expect(await screen.findByText(/You’re @bookworm now/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Reader' })).toHaveAttribute('href', '/u/bookworm');
    expect(section.getByLabelText('Username')).toHaveValue('bookworm');
    expect(section.getByLabelText('Current password')).toHaveValue('');
  });

  it('checks the name and the password before sending', async () => {
    const { section, submit } = await open();
    await submit('no spaces', '');
    expect(section.getByText(/Use only letters, numbers/)).toBeInTheDocument();
    expect(section.getByText('Enter your current password.')).toBeInTheDocument();
    expect(mocked.changeUsername).not.toHaveBeenCalled();
  });

  it.each([
    [new ApiError(409, 'Username already taken', null), 'That username is already taken.'],
    [new ApiError(400, 'Current password is incorrect', null), 'That’s not your current password.'],
    [
      new ValidationError([{ type: 'x', loc: ['body', 'username'], msg: 'Server says no' }]),
      'Server says no',
    ],
    [new NetworkError(), /can.t reach the server/i],
  ])('explains a refusal (%s)', async (error, message) => {
    mocked.changeUsername.mockRejectedValue(error);
    const { section, submit } = await open();
    await submit('mira', 'my password');
    expect(await section.findByText(message)).toBeInTheDocument();
    expect(section.getByLabelText('Username')).toHaveValue('mira');
  });
});

describe('settings: private or public', () => {
  async function open() {
    const { user } = await renderApp('/settings');
    return { user, section: within(screen.getByRole('region', { name: 'Private or public' })) };
  }

  it('goes public and back to private', async () => {
    mocked.updateProfile
      .mockResolvedValueOnce({ ...READER, is_public: true })
      .mockResolvedValueOnce(READER);
    const { user, section } = await open();
    const save = section.getByRole('button', { name: 'Save privacy' });
    expect(save).toBeDisabled(); // nothing changed yet
    await user.click(section.getByRole('radio', { name: /Public/ }));
    await user.click(save);
    expect(mocked.updateProfile).toHaveBeenLastCalledWith({ is_public: true });
    expect(
      await screen.findByText('Your profile is public now: pending requests were accepted.'),
    ).toBeInTheDocument();
    expect(save).toBeDisabled();

    await user.click(section.getByRole('radio', { name: /Private/ }));
    await user.click(save);
    expect(mocked.updateProfile).toHaveBeenLastCalledWith({ is_public: false });
    expect(await screen.findByText('Your profile is private now.')).toBeInTheDocument();
  });

  it('shows a failure', async () => {
    mocked.updateProfile.mockRejectedValue(new NetworkError());
    const { user, section } = await open();
    await user.click(section.getByRole('radio', { name: /Public/ }));
    await user.click(section.getByRole('button', { name: 'Save privacy' }));
    expect(await section.findByRole('alert')).toHaveTextContent(/can.t reach the server/i);
  });
});
