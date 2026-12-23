import { removeCover, uploadCover } from '../api/books';
import { toCoverImage } from '../lib/image';
import type { Book } from '../types';
import { BookCover } from './BookCover';
import { PictureButtons } from './PictureButtons';

/** Your book's cover, with buttons to use your own picture instead of the found one. */
export function CoverEditor({ book, onChange }: { book: Book; onChange: (book: Book) => void }) {
  return (
    <div className="cover-editor">
      <BookCover book={book} large />
      <PictureButtons
        label="Cover picture"
        pickLabel={book.cover_url ? 'Change cover' : 'Add cover'}
        prepare={toCoverImage}
        upload={async (image) => onChange(await uploadCover(book.id, image))}
        savedMessage="Cover saved."
        remove={book.cover_is_own ? async () => onChange(await removeCover(book.id)) : undefined}
      />
    </div>
  );
}
