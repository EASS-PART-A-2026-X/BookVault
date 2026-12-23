/** Form state for the add/edit book form, and conversion to API payloads. */
import {
  normalizeTrope,
  type Book,
  type BookCreate,
  type BookType,
  type BookUpdate,
  type Genre,
} from '../types';

export interface BookFormValues {
  title: string;
  author: string;
  genre: Genre | '';
  rating: number | null;
  is_read: boolean;
  review: string;
  tropes: string[];
  book_type: BookType | null;
  /** Kept while "Stand-alone" is chosen, but only sent for a series. */
  series_name: string;
}

export const EMPTY_FORM: BookFormValues = {
  title: '',
  author: '',
  genre: '',
  rating: null,
  is_read: false,
  review: '',
  tropes: [],
  book_type: null,
  series_name: '',
};

export function valuesFromBook(book: Book): BookFormValues {
  return {
    title: book.title,
    author: book.author,
    genre: book.genre,
    rating: book.rating,
    is_read: book.is_read,
    review: book.review ?? '',
    tropes: book.tropes,
    book_type: book.book_type,
    series_name: book.series_name ?? '',
  };
}

/**
 * Trim like the backend does; an empty review becomes null. Genre is passed through
 * as-is: if it's still empty the server's 422 says so.
 */
export function toCreatePayload(values: BookFormValues): BookCreate {
  const review = values.review.trim();
  return {
    title: values.title.trim(),
    author: values.author.trim(),
    genre: values.genre as Genre,
    rating: values.rating,
    is_read: values.is_read,
    review: review === '' ? null : review,
    tropes: [...new Set(values.tropes.map(normalizeTrope).filter(Boolean))],
    book_type: values.book_type,
    series_name:
      values.book_type === 'series' ? values.series_name.trim().replace(/\s+/g, ' ') : null,
  };
}

export function toUpdatePayload(values: BookFormValues): BookUpdate {
  return toCreatePayload(values);
}

/** Add a typed trope to the list: normalised, ignored if blank or already there. */
export function addTrope(tropes: string[], draft: string): string[] {
  const trope = normalizeTrope(draft);
  if (!trope || tropes.includes(trope)) return tropes;
  return [...tropes, trope];
}
