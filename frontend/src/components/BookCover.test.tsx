import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { COVER_POLL_MS } from '../hooks/usePolling';
import { NetworkError } from '../api/books';
import type { Book } from '../types';
import { makeBook } from '../test/fixtures';
import { mocked, resetApiMocks } from '../test/mockApi';
import { renderApp } from '../test/render';
import { BookCover } from './BookCover';

vi.mock('../api/books', async () => (await import('../test/mockApiFactory')).default());

const picture = (container: HTMLElement) => container.querySelector('img.cover');

describe('book cover', () => {
  it('shows the picture through our own API', () => {
    const { container } = render(<BookCover book={makeBook({ cover_url: '/covers/abc' })} />);
    expect(picture(container)).toHaveAttribute('src', '/api/covers/abc');
    expect(picture(container)).toHaveAttribute('alt', ''); // the title is next to it
  });

  it('shows a plain cover with the title when there is none, or it doesn’t load', () => {
    const book = makeBook({ title: 'חולית' });
    const { container, rerender } = render(<BookCover book={book} />);
    expect(screen.getByText('חולית')).toBeInTheDocument();
    rerender(<BookCover book={{ ...book, cover_url: '/covers/abc' }} />);
    fireEvent.error(picture(container)!);
    expect(picture(container)).toBeNull();
    expect(screen.getByText('חולית')).toBeInTheDocument();
  });
});

describe('waiting for a cover', () => {
  beforeEach(() => {
    resetApiMocks();
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it('appears in the list by itself, and then the list stops asking', async () => {
    const book = makeBook({ title: 'Dune', cover_pending: true });
    mocked.listBooks.mockResolvedValue([book]);
    const { container } = await renderApp('/');
    await screen.findByRole('heading', { name: 'Dune' });
    expect(picture(container)).toBeNull();

    mocked.listBooks.mockResolvedValue([
      { ...book, cover_url: '/covers/abc', cover_pending: false },
    ]);
    await act(() => vi.advanceTimersByTimeAsync(COVER_POLL_MS));
    expect(picture(container)).toHaveAttribute('src', '/api/covers/abc');

    mocked.listBooks.mockClear();
    await act(() => vi.advanceTimersByTimeAsync(COVER_POLL_MS * 2));
    expect(mocked.listBooks).not.toHaveBeenCalled();
  });

  it('lets a slow refresh of the list finish', async () => {
    mocked.listBooks.mockResolvedValue([makeBook({ title: 'Dune', cover_pending: true })]);
    await renderApp('/');
    await screen.findByRole('heading', { name: 'Dune' });

    mocked.listBooks.mockClear();
    mocked.listBooks.mockReturnValue(new Promise(() => {}));
    await act(() => vi.advanceTimersByTimeAsync(COVER_POLL_MS * 4));
    expect(mocked.listBooks).toHaveBeenCalledTimes(1);
  });

  it('appears on the book’s own page by itself, even if one refresh fails', async () => {
    const book = makeBook({ title: 'Dune', cover_pending: true });
    mocked.getBook.mockResolvedValue(book);
    const { container } = await renderApp(`/books/${book.id}`);
    await screen.findByRole('heading', { name: 'Dune' });

    mocked.getBook.mockRejectedValue(new NetworkError());
    await act(() => vi.advanceTimersByTimeAsync(COVER_POLL_MS));
    expect(screen.getByRole('heading', { name: 'Dune' })).toBeInTheDocument();

    mocked.getBook.mockResolvedValue({ ...book, cover_url: '/covers/abc', cover_pending: false });
    await act(() => vi.advanceTimersByTimeAsync(COVER_POLL_MS));
    expect(picture(container)).toHaveAttribute('src', '/api/covers/abc');

    mocked.getBook.mockClear();
    await act(() => vi.advanceTimersByTimeAsync(COVER_POLL_MS * 2));
    expect(mocked.getBook).not.toHaveBeenCalled();
  });

  it('a refresh that started before a change doesn’t undo it', async () => {
    const book = makeBook({ title: 'Dune', is_read: false, cover_pending: true });
    mocked.getBook.mockResolvedValue(book);
    await renderApp(`/books/${book.id}`);
    await screen.findByRole('heading', { name: 'Dune' });

    let answer!: (book: Book) => void;
    mocked.getBook.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    await act(() => vi.advanceTimersByTimeAsync(COVER_POLL_MS));
    mocked.updateBook.mockResolvedValue({ ...book, is_read: true, cover_pending: false });
    fireEvent.click(screen.getByRole('button', { name: 'Mark as read' }));
    await screen.findByRole('button', { name: 'Mark as unread' });
    await act(async () => answer(book));
    expect(screen.getByRole('button', { name: 'Mark as unread' })).toBeInTheDocument();
  });
});
