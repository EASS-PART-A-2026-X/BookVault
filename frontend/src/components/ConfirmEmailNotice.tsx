import { useState } from 'react';
import { ApiError, getMe, resendConfirmation } from '../api/books';
import { useAuth } from '../auth/context';
import { describeError } from '../lib/errors';
import { useToast } from '../toast/context';

/** Reminder until the emailed link is opened. Nothing is locked meanwhile. */
export function ConfirmEmailNotice() {
  const { user, setUser } = useAuth();
  const toast = useToast();
  const [sending, setSending] = useState(false);
  if (!user?.email || user.email_verified) return null;

  async function sendAgain() {
    setSending(true);
    try {
      toast.success(await resendConfirmation());
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        // Confirmed meanwhile, e.g. on their phone: catch up, and this notice goes away.
        toast.success('Your email is already confirmed.');
        await getMe().then(setUser, () => undefined);
      } else if (error instanceof ApiError && error.status === 429) {
        toast.error(error.message);
      } else {
        toast.error(describeError(error).message);
      }
    } finally {
      setSending(false);
    }
  }

  return (
    <div
      className="alert alert--warning confirm-notice"
      role="group"
      aria-label="Confirm your email"
    >
      <span>
        <strong>Confirm your email.</strong> Open the link we sent to {user.email}. Not there? Check
        your spam folder.
      </span>
      <button
        type="button"
        className="btn btn--ghost btn--small"
        onClick={sendAgain}
        disabled={sending}
      >
        {sending ? 'Sending…' : 'Send again'}
      </button>
    </div>
  );
}
