/** API contract types, mirroring book-vault/app/schemas.py. */

export const GENRES = [
  'Fantasy',
  'Romance',
  'Sci-Fi',
  'Thriller',
  'Non-Fiction',
  'Mystery',
  'Historical',
] as const;

export type Genre = (typeof GENRES)[number];

export const MIN_RATING = 1;
export const MAX_RATING = 5;

/** Backend limits for tropes (TROPE_MAX_LENGTH, MAX_TROPES_PER_BOOK). */
export const TROPE_MAX_LENGTH = 50;
export const MAX_TROPES_PER_BOOK = 20;

/** Stand-alone, or part of a series (BookType, SERIES_MAX_LENGTH in the backend). */
export type BookType = 'standalone' | 'series';
export const SERIES_MAX_LENGTH = 100;

/** A stored book (BookRead). Timestamps are UTC but sent without a timezone suffix. */
export interface Book {
  id: number;
  title: string;
  author: string;
  genre: Genre;
  rating: number | null;
  is_read: boolean;
  review: string | null;
  /** Normalised by the server: trimmed, single spaces, lower case, sorted. */
  tropes: string[];
  /** Null when the owner never said (books from before this existed). */
  book_type: BookType | null;
  /** Set exactly when book_type is "series". */
  series_name: string | null;
  /** API path of the cover picture (use coverSrc), or null when there is none. */
  cover_url: string | null;
  /** The server is still looking for one. */
  cover_pending: boolean;
  /** The owner uploaded this picture. */
  cover_is_own: boolean;
  created_at: string;
  updated_at: string;
}

/** POST /books body (BookCreate). */
export interface BookCreate {
  title: string;
  author: string;
  genre: Genre;
  rating?: number | null;
  is_read?: boolean;
  review?: string | null;
  tropes?: string[];
  book_type?: BookType | null;
  /** Required for a series, null otherwise. */
  series_name?: string | null;
}

/**
 * PUT /books/{id} body (BookUpdate): partial. rating/review may be null to clear
 * them; title, author, genre and is_read may be omitted but never null.
 */
export interface BookUpdate {
  title?: string;
  author?: string;
  genre?: Genre;
  rating?: number | null;
  is_read?: boolean;
  review?: string | null;
  /** Replaces the whole list; [] removes all tropes. Never null. */
  tropes?: string[];
  /** Send both together. */
  book_type?: BookType | null;
  series_name?: string | null;
}

/** Query filters for GET /books. */
export interface BookFilters {
  genre?: Genre;
  is_read?: boolean;
  min_rating?: number;
  trope?: string;
  book_type?: BookType;
  series?: string;
  /** Words to find in the title or author. */
  q?: string;
  /** Left out = "oldest" (first added first). */
  sort?: BookSort;
}

/** GET /books?sort= values (BookSort in the backend). */
export const BOOK_SORTS = ['oldest', 'newest', 'title', 'rating'] as const;
export type BookSort = (typeof BOOK_SORTS)[number];
export const SEARCH_MAX_LENGTH = 100;

/** GET /books/stats: your vault in numbers. */
export interface ReadingStats {
  books: number;
  read: number;
  average_rating: number | null;
  favorite_genre: Genre | null;
  /** Most books first; only genres you have. */
  genres: { genre: Genre; books: number; read: number }[];
  /** Always 5 down to 1. */
  ratings: { rating: number; books: number }[];
}

/** GET /tropes and GET /series entry. */
export interface NameCount {
  name: string;
  book_count: number;
}

/** Same normalisation as the backend: trim, collapse spaces, lower case. */
export function normalizeTrope(name: string): string {
  return name.trim().split(/\s+/).join(' ').toLowerCase();
}

export function isGenre(value: unknown): value is Genre {
  return typeof value === 'string' && (GENRES as readonly string[]).includes(value);
}

// ------------------------------------------------------------------ Accounts

/** Backend rules (book-vault/app/schemas.py). */
export const USERNAME_PATTERN = /^[a-z0-9_.]{3,30}$/;
export const PASSWORD_MIN_LENGTH = 8;
export const PASSWORD_MAX_LENGTH = 128;
export const DISPLAY_NAME_MAX_LENGTH = 50;
export const BIO_MAX_LENGTH = 280;
/** Mirrors EMAIL_PATTERN / EMAIL_MAX_LENGTH in the backend schemas. */
export const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
export const EMAIL_MAX_LENGTH = 254;

/** Like the backend: trimmed and lower case. */
export function normalizeEmail(email: string): string {
  return email.trim().toLowerCase();
}

/** The logged-in account (GET /auth/me). */
export interface User {
  id: number;
  username: string;
  display_name: string;
  bio: string;
  is_public: boolean;
  /** Private: only for confirmation and password reset links. null for accounts made before emails. */
  email: string | null;
  /** They opened the link we emailed to that address. */
  email_verified: boolean;
  /** API path of the profile picture (use pictureSrc), or null for initials. */
  avatar_url: string | null;
  created_at: string;
}

export interface RegisterRequest {
  username: string;
  email: string;
  password: string;
  display_name?: string;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface ProfileUpdate {
  display_name?: string;
  bio?: string;
  is_public?: boolean;
}

/** Same normalisation as the backend: trimmed, lower case. */
export function normalizeUsername(name: string): string {
  return name.trim().toLowerCase();
}

// -------------------------------------------------------------------- Social

/** How you relate to another user. */
export type FollowStatus = 'self' | 'none' | 'requested' | 'following';

/** Search results and follower lists. */
export interface UserSummary {
  username: string;
  display_name: string;
  is_public: boolean;
  avatar_url: string | null;
  follow_status: FollowStatus;
}

/** GET /users/{username}. Books are only readable when can_view_books. */
export interface Profile extends UserSummary {
  bio: string;
  created_at: string;
  book_count: number;
  follower_count: number;
  following_count: number;
  can_view_books: boolean;
  follows_you: boolean;
}

/** follow_status: whether you follow the person asking (for "Follow back"). */
export interface FollowRequest extends UserSummary {
  requested_at: string;
}

// ---- AI search (book-vault/app/schemas.py) ----------------------------------

/** Longest question the backend accepts (QUESTION_MAX_LENGTH). */
export const QUESTION_MAX_LENGTH = 300;

/** The filters the AI read from a question (SearchPlan). Null = not asked for. */
export interface SearchPlan {
  genre: Genre | null;
  read_status: 'read' | 'unread' | null;
  min_rating: number | null;
  trope: string | null;
  /** Stand-alone books or books in any series; null when `series` names one. */
  book_type: BookType | null;
  series: string | null;
  /** Author or title words, matched by the AI service (not a list filter). */
  text: string | null;
  explanation: string;
}

/** POST /api/ai/search response. */
export interface AiSearchResult {
  plan: SearchPlan;
  books: Book[];
}
