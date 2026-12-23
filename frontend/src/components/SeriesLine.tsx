import type { Book } from '../types';

/** "Stand-alone" or "Series: Dune" on a card. Nothing when the owner never said. */
export function SeriesLine({ book }: { book: Book }) {
  if (book.book_type === null) return null;
  return (
    <p className="book-card__series">
      {book.book_type === 'series' ? (
        <>
          Series: <bdi>{book.series_name}</bdi>
        </>
      ) : (
        'Stand-alone'
      )}
    </p>
  );
}
