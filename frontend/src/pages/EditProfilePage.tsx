import { useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import { ValidationError, removePicture, updateProfile, uploadPicture } from '../api/books';
import { useAuth } from '../auth/context';
import { Avatar } from '../components/Avatar';
import { PictureButtons } from '../components/PictureButtons';
import { TextField } from '../components/TextField';
import { describeError, mapIssuesToFields } from '../lib/errors';
import { toAvatarImage } from '../lib/image';
import { useToast } from '../toast/context';
import { BIO_MAX_LENGTH, DISPLAY_NAME_MAX_LENGTH } from '../types';

type Field = 'display_name' | 'bio';
const FIELDS: Field[] = ['display_name', 'bio'];

/** What other readers see of you: picture, display name and bio. */
export function EditProfilePage() {
  const { user, setUser } = useAuth();
  const toast = useToast();
  const [displayName, setDisplayName] = useState(user?.display_name ?? '');
  const [bio, setBio] = useState(user?.bio ?? '');
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  if (!user) return null;

  const dirty = displayName !== user.display_name || bio !== user.bio;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    const name = displayName.trim();
    const clientErrors: Partial<Record<Field, string>> = {};
    if (!name) clientErrors.display_name = 'Display name can’t be empty.';
    else if (name.length > DISPLAY_NAME_MAX_LENGTH)
      clientErrors.display_name = `At most ${DISPLAY_NAME_MAX_LENGTH} characters.`;
    if (bio.trim().length > BIO_MAX_LENGTH)
      clientErrors.bio = `At most ${BIO_MAX_LENGTH} characters.`;
    setErrors(clientErrors);
    setFormError(null);
    if (Object.keys(clientErrors).length) return;

    setSaving(true);
    try {
      const updated = await updateProfile({ display_name: name, bio: bio.trim() });
      setUser(updated);
      setDisplayName(updated.display_name);
      setBio(updated.bio);
      toast.success('Profile saved.');
    } catch (error) {
      if (error instanceof ValidationError) {
        const mapped = mapIssuesToFields(error.issues, FIELDS);
        setErrors(mapped.fieldErrors);
        if (mapped.formErrors.length) setFormError(mapped.formErrors.join(' '));
      } else {
        setFormError(`${describeError(error).title}. ${describeError(error).message}`);
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="narrow" aria-labelledby="edit-profile-heading">
      <h1 id="edit-profile-heading" className="page-title">
        Edit profile
      </h1>
      <p className="muted settings-intro">
        <Link to={`/u/${user.username}`}>View your profile</Link>
      </p>
      <section className="card picture-editor" aria-label="Your picture">
        <Avatar person={user} size="lg" />
        <div className="picture-editor__side">
          <div className="picture-editor__buttons">
            <PictureButtons
              label="Profile picture"
              pickLabel={user.avatar_url ? 'Change picture' : 'Add picture'}
              prepare={toAvatarImage}
              upload={async (image) => setUser(await uploadPicture(image))}
              savedMessage="Profile picture saved."
              remove={user.avatar_url ? async () => setUser(await removePicture()) : undefined}
            />
          </div>
          <p className="muted small">
            Everyone with an account can see it, even when your profile is private.
          </p>
        </div>
      </section>
      <div className="card">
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
              id="display_name"
              label="Display name"
              value={displayName}
              onChange={setDisplayName}
              error={errors.display_name}
              maxLength={DISPLAY_NAME_MAX_LENGTH}
              autoComplete="nickname"
            />
            <div className={errors.bio ? 'field field--invalid' : 'field'}>
              <label htmlFor="bio">
                Bio <span className="hint">(optional)</span>
              </label>
              <textarea
                id="bio"
                rows={3}
                value={bio}
                onChange={(e) => setBio(e.target.value)}
                maxLength={BIO_MAX_LENGTH}
                aria-invalid={errors.bio ? true : undefined}
                aria-describedby="bio-count"
              />
              <p className="hint small" id="bio-count">
                {bio.length}/{BIO_MAX_LENGTH}
              </p>
              {errors.bio && <p className="field-error">{errors.bio}</p>}
            </div>

            <div className="form-actions">
              <button
                type="submit"
                className="btn btn--primary"
                disabled={!dirty}
                onMouseDown={(e) => e.preventDefault()}
              >
                {saving ? 'Saving…' : 'Save profile'}
              </button>
            </div>
          </fieldset>
        </form>
      </div>
    </section>
  );
}
