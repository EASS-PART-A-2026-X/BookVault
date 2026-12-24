import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { toAvatarImage } from '../lib/image';
import { READER, mocked, resetApiMocks } from '../test/mockApi';
import { renderApp } from '../test/render';
import { Avatar } from './Avatar';

vi.mock('../api/books', async () => (await import('../test/mockApiFactory')).default());
// jsdom can't draw pictures; the e2e test uses the real thing.
vi.mock('../lib/image', () => ({ toAvatarImage: vi.fn() }));

const withPicture = { ...READER, avatar_url: '/avatars/me' };
const photo = new File(['photo'], 'photo.jpg', { type: 'image/jpeg' });
const small = new Blob(['small'], { type: 'image/jpeg' });

beforeEach(() => {
  resetApiMocks();
  vi.mocked(toAvatarImage).mockReset().mockResolvedValue(small);
});

describe('Avatar', () => {
  it('shows the picture, or initials when there is none or it fails to load', () => {
    const { container, rerender } = render(<Avatar person={withPicture} />);
    const img = container.querySelector('img')!;
    expect(img).toHaveAttribute('src', '/api/avatars/me');
    fireEvent.error(img);
    expect(container.querySelector('img')).toBeNull();
    expect(screen.getByText('R')).toBeInTheDocument();
    rerender(<Avatar person={{ ...withPicture, avatar_url: '/avatars/new' }} />);
    expect(container.querySelector('img')).toHaveAttribute('src', '/api/avatars/new');
    rerender(<Avatar person={READER} />);
    expect(screen.getByText('R')).toBeInTheDocument();
  });
});

describe('your profile picture under Edit profile', () => {
  const pictures = (container: HTMLElement) => container.querySelectorAll('img.avatar');

  it('uploads the shrunken picture and shows it, also in the header', async () => {
    mocked.uploadPicture.mockResolvedValue(withPicture);
    const { user, container } = await renderApp('/profile/edit');
    expect(screen.queryByRole('button', { name: 'Remove my picture' })).not.toBeInTheDocument();
    // Something typed but not saved must survive.
    await user.type(screen.getByLabelText('Display name'), ' Two');
    await user.upload(screen.getByLabelText('Profile picture'), photo);
    expect(await screen.findByText('Profile picture saved.')).toBeInTheDocument();
    expect(toAvatarImage).toHaveBeenCalledWith(photo);
    expect(mocked.uploadPicture).toHaveBeenCalledWith(small);
    expect(pictures(container)).toHaveLength(2);
    expect(screen.getByRole('button', { name: 'Change picture' })).toBeEnabled();
    expect(screen.getByLabelText('Display name')).toHaveValue('Reader Two');
  });

  it('removes it again', async () => {
    mocked.getMe.mockResolvedValue(withPicture);
    mocked.removePicture.mockResolvedValue(READER);
    const { user, container } = await renderApp('/profile/edit');
    expect(pictures(container)).toHaveLength(2);
    await user.click(screen.getByRole('button', { name: 'Remove my picture' }));
    expect(await screen.findByRole('button', { name: 'Add picture' })).toBeInTheDocument();
    expect(pictures(container)).toHaveLength(0);
  });
});
