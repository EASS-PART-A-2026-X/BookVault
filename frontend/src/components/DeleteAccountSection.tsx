import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';
import { ApiError, deleteAccount } from '../api/books';
import { useAuth } from '../auth/context';
import { describeError } from '../lib/errors';
import { useToast } from '../toast/context';
import { ConfirmDialog } from './ConfirmDialog';
import { TextField } from './TextField';

/** Delete the account for good: the password first, then "are you sure?". */
export function DeleteAccountSection({ username }: { username: string }) {
  const { endSession } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [password, setPassword] = useState('');
  const [fieldError, setFieldError] = useState<string>();
  const [formError, setFormError] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const [deleting, setDeleting] = useState(false);

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    setFieldError(password ? undefined : 'Enter your current password.');
    if (password) setAsking(true);
  }

  async function handleDelete() {
    setDeleting(true);
    try {
      await deleteAccount(password);
      endSession();
      toast.success('Your account and your books were deleted.');
      navigate('/login', { replace: true });
    } catch (error) {
      setDeleting(false);
      setAsking(false);
      if (error instanceof ApiError && error.status === 400) {
        setFieldError('That’s not your current password.');
      } else {
        const { title, message } = describeError(error);
        setFormError(`${title}. ${message}`);
      }
    }
  }

  return (
    <div className="card" aria-labelledby="delete-heading" role="region">
      <h2 id="delete-heading" className="settings-heading">
        Delete my account
      </h2>
      <p className="muted settings-note">
        Removes your account, your books and reviews, and everyone you follow or who follows you.
        This can’t be undone.
      </p>
      <form className="book-form" onSubmit={handleSubmit} noValidate>
        {formError && (
          <div className="alert alert--error" role="alert">
            {formError}
          </div>
        )}
        <TextField
          id="delete_current_password"
          label="Current password"
          type="password"
          value={password}
          onChange={(value) => {
            setPassword(value);
            setFieldError(undefined);
          }}
          error={fieldError}
          autoComplete="current-password"
        />
        <div className="form-actions">
          <button
            type="submit"
            className="btn btn--danger-ghost"
            onMouseDown={(e) => e.preventDefault()}
          >
            Delete my account
          </button>
        </div>
      </form>
      <ConfirmDialog
        open={asking}
        title="Delete your account for good?"
        confirmLabel="Delete everything"
        danger
        busy={deleting}
        onConfirm={handleDelete}
        onCancel={() => setAsking(false)}
      >
        <p>
          <strong>@{username}</strong> and all its books will be gone. There is no way to get them
          back.
        </p>
      </ConfirmDialog>
    </div>
  );
}
