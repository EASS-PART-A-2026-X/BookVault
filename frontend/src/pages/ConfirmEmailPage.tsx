import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { ApiError, confirmEmail, getMe } from '../api/books';
import { useAuth } from '../auth/context';
import { describeError } from '../lib/errors';
import { AuthCard } from './LoginPage';

/**
 * Opened from the emailed link: /confirm-email?token=… It asks for a click, because mail
 * programs open links by themselves to scan them.
 */
export function ConfirmEmailPage() {
  const { user, setUser } = useAuth();
  const [params, setParams] = useSearchParams();
  // Read once, then dropped from the address bar so it doesn't stay in the history.
  const [token] = useState(() => params.get('token') ?? '');
  const [status, setStatus] = useState<'ready' | 'saving' | 'done'>('ready');
  const [error, setError] = useState(
    token ? null : 'This link is incomplete. Open the link from the email again.',
  );

  useEffect(() => {
    if (params.has('token')) setParams({}, { replace: true });
  }, [params, setParams]);

  async function handleConfirm() {
    setStatus('saving');
    setError(null);
    try {
      await confirmEmail(token);
      // The link may be for another account than the one logged in here, so ask again.
      if (user) await getMe().then(setUser, () => undefined);
      setStatus('done');
    } catch (e) {
      const { title, message } = describeError(e);
      setError(e instanceof ApiError && e.status === 400 ? e.message : `${title}. ${message}`);
      setStatus('ready');
    }
  }

  const next = user ? <Link to="/">Go to your books</Link> : <Link to="/login">Go to log in</Link>;

  if (status === 'done') {
    return (
      <AuthCard title="Email confirmed" subtitle="Thank you! You’re all set.">
        <div className="alert alert--success" role="status">
          If you ever forget your password, we can send you a link.
        </div>
        <p className="auth-switch">{next}</p>
      </AuthCard>
    );
  }
  return (
    <AuthCard title="Confirm your email" subtitle="One click and you’re done.">
      {error && (
        <div className="alert alert--error" role="alert">
          {error}
        </div>
      )}
      {token && (
        <button
          type="button"
          className="btn btn--primary btn--block"
          onClick={handleConfirm}
          disabled={status === 'saving'}
        >
          {status === 'saving' ? 'Confirming…' : 'Confirm my email'}
        </button>
      )}
      <p className="auth-switch">{next}</p>
    </AuthCard>
  );
}
