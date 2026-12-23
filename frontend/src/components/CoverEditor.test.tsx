import { screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/books';
import { toCoverImage } from '../lib/image';
import { makeBook } from '../test/fixtures';
import { mocked, resetApiMocks } from '../test/mockApi';
import { renderApp } from '../test/render';

vi.mock('../api/books', async () => (await import('../test/mockApiFactory')).default());
// jsdom can't draw pictures; the e2e test uses the real thing.
vi.mock('../lib/image', () => ({ toCoverImage: vi.fn() }));

const book = makeBook({ id: 7, title: 'האגף הרביעי' });
const withOwn = { ...book, cover_url: '/covers/mine', cover_is_own: true };
const photo = new File(['photo'], 'photo.jpg', { type: 'image/jpeg' });
const small = new Blob(['small'], { type: 'image/jpeg' });

describe('your own cover', () => {
  beforeEach(() => {
    resetApiMocks();
    vi.mocked(toCoverImage).mockReset().mockResolvedValue(small);
    mocked.getBook.mockResolvedValue(book);
  });

  it('sends the shrunken picture, not the original, and shows it', async () => {
    mocked.uploadCover.mockResolvedValue(withOwn);
    const { user, container } = await renderApp('/books/7');
    expect(await screen.findByRole('button', { name: 'Add cover' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Remove my picture' })).not.toBeInTheDocument();
    await user.upload(screen.getByLabelText('Cover picture'), photo);
    expect(await screen.findByText('Cover saved.')).toBeInTheDocument();
    expect(toCoverImage).toHaveBeenCalledWith(photo);
    expect(mocked.uploadCover).toHaveBeenCalledWith(7, small);
    expect(container.querySelector('img.cover')).toHaveAttribute('src', '/api/covers/mine');
    expect(screen.getByRole('button', { name: 'Change cover' })).toBeEnabled();
  });

  it('removes it again', async () => {
    mocked.getBook.mockResolvedValue(withOwn);
    mocked.removeCover.mockResolvedValue(book);
    const { user } = await renderApp('/books/7');
    await user.click(await screen.findByRole('button', { name: 'Remove my picture' }));
    expect(mocked.removeCover).toHaveBeenCalledWith(7);
    expect(await screen.findByRole('button', { name: 'Add cover' })).toBeInTheDocument();
  });

  it('explains a file that is no picture, and a server error', async () => {
    vi.mocked(toCoverImage).mockRejectedValueOnce(new Error('not a picture'));
    mocked.uploadCover.mockRejectedValue(new ApiError(413, 'The picture is too big', null));
    const { user } = await renderApp('/books/7');
    const input = await screen.findByLabelText('Cover picture');
    await user.upload(input, photo);
    expect(await screen.findByText(/can’t be opened as a picture/)).toBeInTheDocument();
    expect(mocked.uploadCover).not.toHaveBeenCalled();
    await user.upload(input, photo);
    await waitFor(() => expect(mocked.uploadCover).toHaveBeenCalled());
    expect(await screen.findByText(/picture is too big/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Add cover' })).toBeEnabled();
  });
});
