import { useEffect, useState } from 'react';
import { isAbortError } from '../api/books';
import type { NameCount } from '../types';

/**
 * Names in use with their book counts (for filter dropdowns and form suggestions).
 * Refetches when `refreshKey` changes, e.g. after the book list reloads. Failures are
 * non-fatal: the list just stays as it was (the page shows its own error banner).
 */
export function useCounts(
  what: string,
  load: (signal: AbortSignal) => Promise<NameCount[]>,
  refreshKey: unknown,
): NameCount[] {
  const [counts, setCounts] = useState<NameCount[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal).then(setCounts, (error: unknown) => {
      if (!isAbortError(error)) console.warn(`Could not load ${what}`, error);
    });
    return () => controller.abort();
  }, [what, load, refreshKey]);

  return counts;
}
