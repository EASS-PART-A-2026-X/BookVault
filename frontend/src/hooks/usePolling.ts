import { useEffect } from 'react';

/** How often to look for news from other people (new follow requests). */
export const POLL_MS = 10_000;

/**
 * How often to look for the cover of a book that was just added: the server usually has it
 * within a few seconds. Pause it while a refresh is running (pass `pending && !loading`),
 * so a slow connection isn't interrupted by the next refresh.
 */
export const COVER_POLL_MS = 2_000;

/**
 * Call `refresh` every `ms` while the tab is visible, and at once when the reader comes
 * back to it. A hidden tab asks for nothing. `refresh` must be stable (useCallback).
 */
export function usePolling(refresh: () => void, enabled = true, ms = POLL_MS) {
  useEffect(() => {
    if (!enabled) return;
    const refreshIfVisible = () => {
      if (document.visibilityState === 'visible') refresh();
    };
    const timer = window.setInterval(refreshIfVisible, ms);
    document.addEventListener('visibilitychange', refreshIfVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', refreshIfVisible);
    };
  }, [refresh, enabled, ms]);
}
