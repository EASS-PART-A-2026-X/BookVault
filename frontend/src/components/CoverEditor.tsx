import { useRef, useState } from 'react';
import { removeCover, uploadCover } from '../api/books';
import { describeError } from '../lib/errors';
import { toCoverImage } from '../lib/image';
import { useToast } from '../toast/context';
import type { Book } from '../types';
import { BookCover } from './BookCover';

/** Your book's cover, with buttons to use your own picture instead of the found one. */
export function CoverEditor({ book, onChange }: { book: Book; onChange: (book: Book) => void }) {
  const toast = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [saving, setSaving] = useState(false);

  async function save(action: () => Promise<Book>, done: string) {
    setSaving(true);
    try {
      onChange(await action());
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
      image = await toCoverImage(file);
    } catch {
      toast.error('That file can’t be opened as a picture. Try a JPG or PNG.');
      return;
    }
    await save(() => uploadCover(book.id, image), 'Cover saved.');
  }

  return (
    <div className="cover-editor">
      <BookCover book={book} large />
      <input
        ref={input}
        type="file"
        accept="image/*"
        hidden
        aria-label="Cover picture"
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
        {saving ? 'Saving…' : book.cover_url ? 'Change cover' : 'Add cover'}
      </button>
      {book.cover_is_own && (
        <button
          type="button"
          className="btn btn--link btn--small"
          disabled={saving}
          onClick={() => save(() => removeCover(book.id), 'Your picture was removed.')}
        >
          Remove my picture
        </button>
      )}
    </div>
  );
}
