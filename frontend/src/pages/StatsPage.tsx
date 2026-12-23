import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { getStats } from '../api/books';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import { Spinner } from '../components/Spinner';
import { useResource } from '../hooks/useResource';

/** Your vault in numbers. */
export function StatsPage() {
  const { data: stats, error, loading, reload } = useResource('stats', getStats);
  return (
    <section aria-labelledby="stats-heading">
      <div className="page-head">
        <h1 id="stats-heading">Your reading</h1>
        <Link to="/" className="btn btn--ghost">
          Back to your books
        </Link>
      </div>
      {error !== undefined && <ErrorBanner error={error} onRetry={reload} retrying={loading} />}
      {!stats && error === undefined && <Spinner label="Counting your books…" />}
      {stats && stats.books === 0 && (
        <EmptyState
          title="Nothing to count yet"
          action={
            <Link to="/books/new" className="btn btn--primary">
              Add your first book
            </Link>
          }
        >
          Add some books, and mark the ones you’ve read, to see your statistics.
        </EmptyState>
      )}
      {stats && stats.books > 0 && (
        <>
          <dl className="stat-tiles">
            <Tile label="Books" value={stats.books} />
            <Tile
              label="Read"
              value={stats.read}
              note={`${Math.round((stats.read / stats.books) * 100)}% of your books`}
            />
            <Tile
              label="Average rating"
              value={stats.average_rating?.toFixed(1) ?? '–'}
              note={stats.average_rating === null ? 'No ratings yet' : 'out of 5'}
            />
            <Tile
              label="Favorite genre"
              value={stats.favorite_genre ?? '–'}
              note={stats.favorite_genre ? 'your most read' : 'No books read yet'}
            />
          </dl>
          <div className="stat-charts">
            <BarTable
              title="Books by genre"
              head={['Genre', 'Books', 'Read']}
              rows={stats.genres.map(({ genre, books, read }) => ({
                key: genre,
                label: <Link to={`/?${new URLSearchParams({ genre })}`}>{genre}</Link>,
                value: books,
                extra: read,
              }))}
            />
            <BarTable
              title="Books by rating"
              head={['Rating', 'Books']}
              rows={stats.ratings.map(({ rating, books }) => ({
                key: String(rating),
                label: `${rating} ${rating === 1 ? 'star' : 'stars'}`,
                value: books,
              }))}
            />
          </div>
        </>
      )}
    </section>
  );
}

function Tile({ label, value, note }: { label: string; value: ReactNode; note?: string }) {
  return (
    <div className="card stat-tile">
      <dt>{label}</dt>
      <dd className="stat-tile__value">{value}</dd>
      {note && <dd className="muted small">{note}</dd>}
    </div>
  );
}

interface Row {
  key: string;
  label: ReactNode;
  value: number;
  extra?: number;
}

/** A bar chart that is a real table, so every number is readable without seeing the bars. */
function BarTable({ title, head, rows }: { title: string; head: string[]; rows: Row[] }) {
  const max = Math.max(1, ...rows.map((row) => row.value));
  return (
    <div className="card">
      <table className="bar-table">
        <caption>{title}</caption>
        <thead>
          <tr>
            {head.map((name) => (
              <th key={name} scope="col">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}>
              <th scope="row">{row.label}</th>
              <td className="bar-table__bar">
                {row.value > 0 && (
                  <span className="bar" style={{ width: `${(row.value / max) * 80}%` }} />
                )}
                <span>{row.value}</span>
              </td>
              {row.extra !== undefined && <td>{row.extra}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
