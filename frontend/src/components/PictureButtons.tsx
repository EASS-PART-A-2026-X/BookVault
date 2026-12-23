import { useRef, useState } from 'react';
import { describeError } from '../lib/errors';
import { useToast } from '../toast/context';

interface Props {
  /** Names the file input, e.g. "Cover picture". */
  label: string;
  /** "Add cover" or "Change cover". */
  pickLabel: string;
  /** Shrink the picked file; rejects when it isn't a picture. */
  prepare: (file: Blob) => Promise<Blob>;
  upload: (image: Blob) => Promise<void>;
  savedMessage: string;
  /** Left out when there is nothing of yours to remove. */
  remove?: () => Promise<void>;
}

/** Pick a picture from the device, or remove the one you picked before. */
export function PictureButtons({ label, pickLabel, prepare, upload, savedMessage, remove }: Props) {
  const toast = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [saving, setSaving] = useState(false);

  async function save(action: () => Promise<void>, done: string) {
    setSaving(true);
    try {
      await action();
      toast.success(done);
    } catch (error) {
      toast.error(describeError(error).message);
    } finally {
      setSaving(false);
    }
  }

  async function handleFile(file: File | undefined) {
    if (!file) return;
    let image: Blob;
    try {
      image = await prepare(file);
    } catch {
      toast.error('That file can’t be opened as a picture. Try a JPG or PNG.');
      return;
    }
    await save(() => upload(image), savedMessage);
  }

  return (
    <>
      <input
        ref={input}
        type="file"
        accept="image/*"
        hidden
        aria-label={label}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = ''; // so the same file can be picked again
          void handleFile(file);
        }}
      />
      <button
        type="button"
        className="btn btn--ghost btn--small"
        disabled={saving}
        onClick={() => input.current?.click()}
      >
        {saving ? 'Saving…' : pickLabel}
      </button>
      {remove && (
        <button
          type="button"
          className="btn btn--link btn--small"
          disabled={saving}
          onClick={() => save(remove, 'Your picture was removed.')}
        >
          Remove my picture
        </button>
      )}
    </>
  );
}
