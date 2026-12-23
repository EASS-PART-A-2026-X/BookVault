import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { POLL_MS } from '../hooks/usePolling';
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
    await act(() => vi.advanceTimersByTimeAsync(POLL_MS));
    expect(picture(container)).toHaveAttribute('src', '/api/covers/abc');

    mocked.listBooks.mockClear();
    await act(() => vi.advanceTimersByTimeAsync(POLL_MS * 2));
    expect(mocked.listBooks).not.toHaveBeenCalled();
  });
});
