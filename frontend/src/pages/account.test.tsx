import { screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, NetworkError } from '../api/books';
import { READER, mocked, resetApiMocks } from '../test/mockApi';
import { renderApp } from '../test/render';
import type { ReadingStats } from '../types';

vi.mock('../api/books', async () => (await import('../test/mockApiFactory')).default());

const UNCONFIRMED = { ...READER, email_verified: false };

beforeEach(() => {
  resetApiMocks();
  mocked.listBooks.mockResolvedValue([]);
});

describe('confirm your email: the reminder', () => {
  const notice = () => screen.queryByRole('group', { name: 'Confirm your email' });

  it('shows only while the email is unconfirmed', async () => {
    await renderApp('/');
    expect(notice()).not.toBeInTheDocument();
  });

  it('stays away when there is no email at all', async () => {
    mocked.getMe.mockResolvedValue({ ...UNCONFIRMED, email: null });
    await renderApp('/');
    expect(notice()).not.toBeInTheDocument();
  });

  it('sends the link again', async () => {
    mocked.getMe.mockResolvedValue(UNCONFIRMED);
    mocked.resendConfirmation.mockResolvedValue("We've sent you a link.");
    const { user } = await renderApp('/');
    expect(notice()).toHaveTextContent('reader@example.com');
    await user.click(screen.getByRole('button', { name: 'Send again' }));
    expect(await screen.findByText("We've sent you a link.")).toBeInTheDocument();
    expect(notice()).toBeInTheDocument();
  });

  it('shows the limit, and goes away if it was confirmed elsewhere', async () => {
    mocked.getMe.mockResolvedValue(UNCONFIRMED);
    mocked.resendConfirmation
      .mockRejectedValueOnce(new ApiError(429, 'We already sent a few.', null))
      .mockRejectedValueOnce(new ApiError(409, 'Your email is already confirmed', null));
    const { user } = await renderApp('/');
    await user.click(screen.getByRole('button', { name: 'Send again' }));
    expect(await screen.findByText('We already sent a few.')).toBeInTheDocument();

    mocked.getMe.mockResolvedValue(READER);
    await user.click(screen.getByRole('button', { name: 'Send again' }));
    await waitFor(() => expect(notice()).not.toBeInTheDocument());
  });
});

describe('confirm your email: the link', () => {
  it('confirms after a click and drops the token from the URL', async () => {
    mocked.getMe.mockResolvedValue(UNCONFIRMED);
    mocked.confirmEmail.mockResolvedValue(undefined);
    const { user } = await renderApp('/confirm-email?token=abc');
    expect(screen.getByTestId('location')).toHaveTextContent(/^\/confirm-email$/);
    expect(mocked.confirmEmail).not.toHaveBeenCalled(); // opening it isn't enough
    mocked.getMe.mockResolvedValue(READER);
    await user.click(screen.getByRole('button', { name: 'Confirm my email' }));
    expect(mocked.confirmEmail).toHaveBeenCalledWith('abc');
    expect(await screen.findByRole('heading', { name: 'Email confirmed' })).toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: 'Go to your books' }));
    expect(screen.queryByRole('group', { name: 'Confirm your email' })).not.toBeInTheDocument();
  });

  it('works logged out, and explains a bad link', async () => {
    mocked.getMe.mockRejectedValue(new ApiError(401, 'Not authenticated', null));
    mocked.confirmEmail.mockRejectedValue(new ApiError(400, 'This link has expired.', null));
    const { user } = await renderApp('/confirm-email?token=old');
    await user.click(screen.getByRole('button', { name: 'Confirm my email' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('This link has expired.');
    expect(screen.getByRole('link', { name: 'Go to log in' })).toBeInTheDocument();
  });

  it('says so when the link has no token', async () => {
    await renderApp('/confirm-email');
    expect(screen.getByRole('alert')).toHaveTextContent('This link is incomplete.');
    expect(screen.queryByRole('button', { name: 'Confirm my email' })).not.toBeInTheDocument();
  });
});

describe('delete my account', () => {
  async function open(password?: string) {
    const { user } = await renderApp('/settings');
    const section = await screen.findByRole('region', { name: 'Delete my account' });
    if (password) await user.type(within(section).getByLabelText('Current password'), password);
    await user.click(within(section).getByRole('button', { name: 'Delete my account' }));
    return { user, section };
  }

  it('needs the password first', async () => {
    const { section } = await open();
    expect(within(section).getByText('Enter your current password.')).toBeInTheDocument();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  });

  it('asks again, and Cancel deletes nothing', async () => {
    const { user } = await open('my password');
    const dialog = screen.getByRole('alertdialog', { name: 'Delete your account for good?' });
    expect(dialog).toHaveTextContent('@reader');
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(mocked.deleteAccount).not.toHaveBeenCalled();
  });

  it('deletes and goes to the login page', async () => {
    mocked.deleteAccount.mockResolvedValue(undefined);
    const { user } = await open('my password');
    await user.click(screen.getByRole('button', { name: 'Delete everything' }));
    expect(mocked.deleteAccount).toHaveBeenCalledWith('my password');
    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument();
    expect(screen.getByText('Your account and your books were deleted.')).toBeInTheDocument();
  });

  it('keeps you logged in after a wrong password or no connection', async () => {
    mocked.deleteAccount
      .mockRejectedValueOnce(new ApiError(400, 'Current password is incorrect', null))
      .mockRejectedValueOnce(new NetworkError());
    const { user, section } = await open('nope');
    await user.click(screen.getByRole('button', { name: 'Delete everything' }));
    expect(
      await within(section).findByText('That’s not your current password.'),
    ).toBeInTheDocument();
    await user.click(within(section).getByRole('button', { name: 'Delete my account' }));
    await user.click(screen.getByRole('button', { name: 'Delete everything' }));
    expect(await within(section).findByRole('alert')).toHaveTextContent(/can.t reach the server/i);
    expect(screen.getByRole('button', { name: 'Log out' })).toBeInTheDocument();
  });
});

describe('statistics', () => {
  const STATS: ReadingStats = {
    books: 3,
    read: 2,
    average_rating: 4,
    favorite_genre: 'Sci-Fi',
    genres: [
      { genre: 'Sci-Fi', books: 2, read: 2 },
      { genre: 'Mystery', books: 1, read: 0 },
    ],
    ratings: [5, 4, 3, 2, 1].map((rating) => ({ rating, books: rating === 4 ? 1 : 0 })),
  };

  it('shows the numbers, and a genre opens its books', async () => {
    mocked.getStats.mockResolvedValue(STATS);
    const { user } = await renderApp('/stats');
    expect(await screen.findByText('67% of your books')).toBeInTheDocument();
    expect(screen.getByText('4.0')).toBeInTheDocument();
    const genres = screen.getByRole('table', { name: 'Books by genre' });
    expect(within(genres).getByRole('row', { name: 'Sci-Fi 2 2' })).toBeInTheDocument();
    const ratings = screen.getByRole('table', { name: 'Books by rating' });
    expect(within(ratings).getByRole('row', { name: '4 stars 1' })).toBeInTheDocument();
    expect(within(ratings).getByRole('row', { name: '1 star 0' })).toBeInTheDocument();
    await user.click(within(genres).getByRole('link', { name: 'Mystery' }));
    expect(screen.getByTestId('location')).toHaveTextContent('/?genre=Mystery');
  });

  it('copes with nothing read or rated', async () => {
    mocked.getStats.mockResolvedValue({
      ...STATS,
      read: 0,
      average_rating: null,
      favorite_genre: null,
    });
    await renderApp('/stats');
    expect(await screen.findByText('No ratings yet')).toBeInTheDocument();
    expect(screen.getByText('No books read yet')).toBeInTheDocument();
  });

  it('invites you to add a book when the vault is empty, and shows errors', async () => {
    mocked.getStats
      .mockRejectedValueOnce(new NetworkError())
      .mockResolvedValueOnce({ ...STATS, books: 0, read: 0 });
    const { user } = await renderApp('/stats');
    await user.click(await screen.findByRole('button', { name: /try again|retry/i }));
    expect(await screen.findByText('Nothing to count yet')).toBeInTheDocument();
  });
});
