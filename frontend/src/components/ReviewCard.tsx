import { useState } from 'react';
import { formatDate } from '../lib/format';
import type { Book } from '../types';
import { BookCover } from './BookCover';
import { SeriesLine } from './SeriesLine';
import { Stars } from './StarRating';

/** A book on a profile: read-only. The review stays folded until you press the arrow. */
export function ReviewCard({ book }: { book: Book }) {
  const [open, setOpen] = useState(false);
  const reviewId = `review-${book.id}-text`;
  return (
    <article className="card review-card" aria-labelledby={`review-${book.id}`}>
      <div className="review-card__main">
        <BookCover book={book} />
        <div className="book-card__body">
          <div className="book-card__top">
            <span className="badge">{book.genre}</span>
            <span className={book.is_read ? 'status status--read' : 'status'}>
              {book.is_read ? 'Read' : 'Unread'}
            </span>
          </div>
          <h3 className="book-card__title" id={`review-${book.id}`} dir="auto">
            {book.title}
          </h3>
          <p className="book-card__author" dir="auto">
            {book.author}
          </p>
          <SeriesLine book={book} />
          {book.tropes.length > 0 && (
            <ul className="chips chips--small" aria-label="Tropes">
              {book.tropes.map((t) => (
                <li key={t} className="chip">
                  {t}
                </li>
              ))}
            </ul>
          )}
          <Stars value={book.rating} />
        </div>
      </div>
      {book.review && (
        <>
          <button
            type="button"
            className="review-card__toggle"
            aria-expanded={open}
            aria-controls={reviewId}
            onClick={() => setOpen((shown) => !shown)}
          >
            {open ? 'Hide review' : 'Show review'}{' '}
            <span className="visually-hidden">of {book.title}</span>
            <span className="review-card__arrow" aria-hidden="true">
              ▾
            </span>
          </button>
          <div id={reviewId} hidden={!open}>
            <blockquote className="review-card__text" dir="auto">
              {book.review}
            </blockquote>
            <p className="muted small">Updated {formatDate(book.updated_at)}</p>
          </div>
        </>
      )}
    </article>
  );
}
