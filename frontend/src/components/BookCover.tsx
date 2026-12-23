import { useState } from 'react';
import { pictureSrc } from '../api/books';
import type { Book } from '../types';

/**
 * The cover picture, or a plain cover with the title when there is none (yet). Decorative:
 * the title is always next to it.
 */
export function BookCover({ book, large = false }: { book: Book; large?: boolean }) {
  const [brokenUrl, setBrokenUrl] = useState<string | null>(null);
  const url = book.cover_url;
  const className = large ? 'cover cover--large' : 'cover';
  if (!url || url === brokenUrl) {
    return (
      <div className={`${className} cover--plain`} aria-hidden="true" dir="auto">
        {book.title}
      </div>
    );
  }
  return (
    <img
      className={className}
      src={pictureSrc(url)}
      alt=""
      loading="lazy"
      onError={() => setBrokenUrl(url)}
    />
  );
}
