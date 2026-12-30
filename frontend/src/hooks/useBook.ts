import { useCallback, useEffect, useRef, useState } from 'react';
import { getBook, isAbortError } from '../api/books';
import type { Book } from '../types';

interface Result {
  key: string | null;
  book?: Book;
  error?: unknown;
}

/**
 * Fetch one book. `setBook` lets the page apply a successful update locally; it drops a
 * refresh that is still running, whose answer could be from before the update.
 */
export function useBook(id: number) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Result>({ key: null });
  const key = `${id}#${attempt}`;
  const request = useRef<{ key: string; controller: AbortController } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    request.current = { key, controller };
    getBook(id, controller.signal).then(
      (book) => {
        if (!controller.signal.aborted) setResult({ key, book });
      },
      (error: unknown) => {
        if (!isAbortError(error)) setResult((prev) => ({ ...prev, key, error }));
      },
    );
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const loading = result.key !== key;
  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  const setBook = useCallback((book: Book) => {
    request.current?.controller.abort();
    setResult({ key: request.current?.key ?? null, book });
  }, []);

  return {
    // Both kept while reloading and when a refresh fails: the last error stays up (as
    // "Retrying…") until a request succeeds, matching useBooks.
    book: result.book,
    error: result.error,
    loading,
    reload,
    setBook,
  };
}
