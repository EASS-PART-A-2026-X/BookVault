import { useState, type FormEvent } from 'react';
import {
  ApiError,
  ValidationError,
  changeEmail,
  changePassword,
  changeUsername,
  updateProfile,
} from '../api/books';
import { useAuth } from '../auth/context';
import { ConfirmEmailNotice } from '../components/ConfirmEmailNotice';
import { DeleteAccountSection } from '../components/DeleteAccountSection';
import { TextField } from '../components/TextField';
import { validateEmail, validateNewPassword, validateUsername } from '../lib/authValidation';
import { describeError, mapIssuesToFields } from '../lib/errors';
import { useToast } from '../toast/context';
import {
  EMAIL_MAX_LENGTH,
  PASSWORD_MIN_LENGTH,
  normalizeEmail,
  normalizeUsername,
  type User,
} from '../types';

/** Your account: username, password, email, who can see your books, and deleting it.
 * (Picture, display name and bio are on EditProfilePage.) */
export function SettingsPage() {
  const { user, setUser } = useAuth();
  if (!user) return null;
  return (
    <section className="narrow" aria-labelledby="settings-heading">
      <h1 id="settings-heading" className="page-title">
        Settings
      </h1>
      <p className="muted settings-intro">
        Signed in as <strong>@{user.username}</strong>
      </p>
      <UsernameSection user={user} onSaved={setUser} />
      <PasswordSection />
      <EmailSection user={user} onSaved={setUser} />
      <PrivacySection user={user} onSaved={setUser} />
      <DeleteAccountSection username={user.username} />
    </section>
  );
}

interface SectionProps {
  user: User;
  onSaved: (user: User) => void;
}

/** The name you log in with. Needs the current password to change. */
function UsernameSection({ user, onSaved }: SectionProps) {
  const toast = useToast();
  const [username, setUsername] = useState(user.username);
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState<{ username?: string; current_password?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const dirty = normalizeUsername(username) !== user.username;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    const clientErrors: typeof errors = {};
    const usernameError = validateUsername(username);
    if (usernameError) clientErrors.username = usernameError;
    if (!password) clientErrors.current_password = 'Enter your current password.';
    setErrors(clientErrors);
    setFormError(null);
    if (Object.keys(clientErrors).length) return;

    setSaving(true);
    try {
      const updated = await changeUsername(normalizeUsername(username), password);
      onSaved(updated);
      setUsername(updated.username);
      setPassword('');
      toast.success(`You’re @${updated.username} now. Use it the next time you log in.`);
    } catch (error) {
      if (error instanceof ApiError && error.status === 400) {
        setErrors({ current_password: 'That’s not your current password.' });
      } else if (error instanceof ApiError && error.status === 409) {
        setErrors({ username: 'That username is already taken.' });
      } else if (error instanceof ValidationError) {
        const mapped = mapIssuesToFields(error.issues, ['username', 'current_password'] as const);
        setErrors(mapped.fieldErrors);
        if (mapped.formErrors.length) setFormError(mapped.formErrors.join(' '));
      } else {
        setFormError(describeAccountError(error));
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="card" aria-labelledby="username-heading" role="region">
      <h2 id="username-heading" className="settings-heading">
        Username
      </h2>
      <form
        className="book-form"
        onSubmit={handleSubmit}
        noValidate
        aria-busy={saving || undefined}
      >
        {formError && (
          <div className="alert alert--error" role="alert">
            {formError}
          </div>
        )}
        <fieldset className="book-form__fields" disabled={saving}>
          <TextField
            id="account_username"
            label="Username"
            value={username}
            onChange={setUsername}
            error={errors.username}
            hint="The name you log in with. 3–30 characters: letters, numbers, “_” and “.”"
            autoComplete="username"
          />
          <TextField
            id="username_current_password"
            label="Current password"
            type="password"
            value={password}
            onChange={setPassword}
            error={errors.current_password}
            autoComplete="current-password"
          />
          <div className="form-actions">
            <button
              type="submit"
              className="btn btn--primary"
              disabled={!dirty}
              onMouseDown={(e) => e.preventDefault()}
            >
              {saving ? 'Saving…' : 'Save username'}
            </button>
          </div>
        </fieldset>
      </form>
    </div>
  );
}

const VISIBILITY = [
  [false, 'Private', 'People must ask to follow you, and you approve each request.'],
  [true, 'Public', 'Anyone can see your books and follow you without asking.'],
] as const;

/** Private or public. */
function PrivacySection({ user, onSaved }: SectionProps) {
  const toast = useToast();
  const [isPublic, setIsPublic] = useState(user.is_public);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    setFormError(null);
    setSaving(true);
    try {
      const updated = await updateProfile({ is_public: isPublic });
      onSaved(updated);
      toast.success(
        updated.is_public
          ? 'Your profile is public now: pending requests were accepted.'
          : 'Your profile is private now.',
      );
    } catch (error) {
      setFormError(describeAccountError(error));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="card" aria-labelledby="privacy-heading" role="region">
      <h2 id="privacy-heading" className="settings-heading">
        Private or public
      </h2>
      <form
        className="book-form"
        onSubmit={handleSubmit}
        noValidate
        aria-busy={saving || undefined}
      >
        {formError && (
          <div className="alert alert--error" role="alert">
            {formError}
          </div>
        )}
        <fieldset className="book-form__fields" disabled={saving}>
          <fieldset className="privacy">
            <legend className="label">Who can see your books and reviews?</legend>
            {VISIBILITY.map(([value, name, description]) => (
              <label
                key={name}
                className={
                  isPublic === value ? 'privacy__option privacy__option--on' : 'privacy__option'
                }
              >
                <input
                  type="radio"
                  name="visibility"
                  checked={isPublic === value}
                  onChange={() => setIsPublic(value)}
                />
                <span>
                  <strong>{name}</strong>
                  <span className="muted small">{description}</span>
                </span>
              </label>
            ))}
          </fieldset>
          <div className="form-actions">
            <button
              type="submit"
              className="btn btn--primary"
              disabled={isPublic === user.is_public}
              onMouseDown={(e) => e.preventDefault()}
            >
              {saving ? 'Saving…' : 'Save privacy'}
            </button>
          </div>
        </fieldset>
      </form>
    </div>
  );
}

/** Problems that belong to no field (no connection, server error). */
function describeAccountError(error: unknown): string {
  const { title, message } = describeError(error);
  return `${title}. ${message}`;
}

/** The private email that reset links go to. Needs the current password to change. */
function EmailSection({ user, onSaved }: SectionProps) {
  const toast = useToast();
  const [email, setEmail] = useState(user.email ?? '');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState<{ email?: string; current_password?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const dirty = normalizeEmail(email) !== (user.email ?? '');

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    const clientErrors: typeof errors = {};
    const emailError = validateEmail(email);
    if (emailError) clientErrors.email = emailError;
    if (!password) clientErrors.current_password = 'Enter your current password.';
    setErrors(clientErrors);
    setFormError(null);
    if (Object.keys(clientErrors).length) return;

    setSaving(true);
    try {
      const updated = await changeEmail(normalizeEmail(email), password);
      onSaved(updated);
      setEmail(updated.email ?? '');
      setPassword('');
      toast.success(
        updated.email_verified
          ? 'Email saved.'
          : 'Email saved. Open the link we sent there to confirm it.',
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 400) {
        setErrors({ current_password: 'That’s not your current password.' });
      } else if (error instanceof ApiError && error.status === 409) {
        setErrors({ email: 'That email is already used by another account.' });
      } else if (error instanceof ValidationError) {
        const mapped = mapIssuesToFields(error.issues, ['email', 'current_password'] as const);
        setErrors(mapped.fieldErrors);
        if (mapped.formErrors.length) setFormError(mapped.formErrors.join(' '));
      } else {
        setFormError(describeAccountError(error));
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="card" aria-labelledby="email-heading" role="region">
      <h2 id="email-heading" className="settings-heading">
        Email
      </h2>
      {!user.email && (
        <div className="alert alert--warning" role="status">
          Your account has no email yet, so you can’t reset a forgotten password. Add one below.
        </div>
      )}
      <ConfirmEmailNotice />
      <form
        className="book-form"
        onSubmit={handleSubmit}
        noValidate
        aria-busy={saving || undefined}
      >
        {formError && (
          <div className="alert alert--error" role="alert">
            {formError}
          </div>
        )}
        <fieldset className="book-form__fields" disabled={saving}>
          <TextField
            id="account_email"
            label="Email"
            type="email"
            value={email}
            onChange={setEmail}
            error={errors.email}
            hint="Private: used to confirm it’s you and to reset a forgotten password."
            autoComplete="email"
            maxLength={EMAIL_MAX_LENGTH}
          />
          <TextField
            id="email_current_password"
            label="Current password"
            type="password"
            value={password}
            onChange={setPassword}
            error={errors.current_password}
            autoComplete="current-password"
          />
          <div className="form-actions">
            <button
              type="submit"
              className="btn btn--primary"
              disabled={!dirty}
              onMouseDown={(e) => e.preventDefault()}
            >
              {saving ? 'Saving…' : 'Save email'}
            </button>
          </div>
        </fieldset>
      </form>
    </div>
  );
}

type PasswordField = 'current_password' | 'new_password' | 'confirm';

/** Change the password. Logs out other devices; this one stays logged in. */
function PasswordSection() {
  const toast = useToast();
  const empty = { current_password: '', new_password: '', confirm: '' };
  const [values, setValues] = useState<Record<PasswordField, string>>(empty);
  const [errors, setErrors] = useState<Partial<Record<PasswordField, string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  function set(field: PasswordField, value: string) {
    setValues((prev) => ({ ...prev, [field]: value }));
    if (errors[field]) setErrors((prev) => ({ ...prev, [field]: undefined }));
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    const clientErrors: Partial<Record<PasswordField, string>> = {};
    if (!values.current_password) clientErrors.current_password = 'Enter your current password.';
    const newError = validateNewPassword(values.new_password);
    if (newError) clientErrors.new_password = newError;
    if (values.confirm !== values.new_password) clientErrors.confirm = 'Passwords don’t match.';
    setErrors(clientErrors);
    setFormError(null);
    if (Object.keys(clientErrors).length) return;

    setSaving(true);
    try {
      await changePassword(values.current_password, values.new_password);
      setValues(empty);
      toast.success('Password changed. Your other devices were logged out.');
    } catch (error) {
      if (error instanceof ApiError && error.status === 400) {
        setErrors({ current_password: 'That’s not your current password.' });
      } else if (error instanceof ValidationError) {
        const mapped = mapIssuesToFields(error.issues, [
          'current_password',
          'new_password',
        ] as const);
        setErrors(mapped.fieldErrors);
        if (mapped.formErrors.length) setFormError(mapped.formErrors.join(' '));
      } else {
        setFormError(describeAccountError(error));
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="card" aria-labelledby="password-heading" role="region">
      <h2 id="password-heading" className="settings-heading">
        Password
      </h2>
      <form
        className="book-form"
        onSubmit={handleSubmit}
        noValidate
        aria-busy={saving || undefined}
      >
        {formError && (
          <div className="alert alert--error" role="alert">
            {formError}
          </div>
        )}
        <fieldset className="book-form__fields" disabled={saving}>
          <TextField
            id="current_password"
            label="Current password"
            type="password"
            value={values.current_password}
            onChange={(v) => set('current_password', v)}
            error={errors.current_password}
            autoComplete="current-password"
          />
          <TextField
            id="new_password"
            label="New password"
            type="password"
            value={values.new_password}
            onChange={(v) => set('new_password', v)}
            error={errors.new_password}
            hint={`At least ${PASSWORD_MIN_LENGTH} characters. Your other devices will be logged out.`}
            autoComplete="new-password"
          />
          <TextField
            id="confirm_password"
            label="Confirm new password"
            type="password"
            value={values.confirm}
            onChange={(v) => set('confirm', v)}
            error={errors.confirm}
            autoComplete="new-password"
          />
          <div className="form-actions">
            <button
              type="submit"
              className="btn btn--primary"
              onMouseDown={(e) => e.preventDefault()}
            >
              {saving ? 'Saving…' : 'Change password'}
            </button>
          </div>
        </fieldset>
      </form>
    </div>
  );
}
