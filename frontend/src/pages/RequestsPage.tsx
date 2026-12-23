import { useState } from 'react';
import { Link } from 'react-router';
import { answerFollowRequest, listFollowRequests } from '../api/books';
import { Avatar } from '../components/Avatar';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import { FollowButton } from '../components/FollowButton';
import { Spinner } from '../components/Spinner';
import { usePolling } from '../hooks/usePolling';
import { useResource } from '../hooks/useResource';
import { describeError } from '../lib/errors';
import { formatDate } from '../lib/format';
import { useToast } from '../toast/context';
import type { FollowRequest } from '../types';
import { useRequestCount } from '../social/requestCount';

/** People who asked to follow your private profile. New requests appear by themselves;
 * after accepting someone you don't follow, it offers to follow them back. */
export function RequestsPage() {
  const toast = useToast();
  const { refresh: refreshBadge } = useRequestCount();
  const { data, error, loading, reload, setData } = useResource<FollowRequest[]>(
    'requests',
    (signal) => listFollowRequests(signal),
  );
  const [busy, setBusy] = useState<string | null>(null);
  const [accepted, setAccepted] = useState<FollowRequest[]>([]);
  usePolling(reload, busy === null);

  const dismiss = (username: string) =>
    setAccepted((list) => list.filter((p) => p.username !== username));

  async function answer(request: FollowRequest, choice: 'accept' | 'decline') {
    setBusy(request.username);
    try {
      await answerFollowRequest(request.username, choice);
      setData((list) => (list ?? []).filter((r) => r.username !== request.username));
      if (choice === 'accept' && request.follow_status === 'none') {
        setAccepted((list) => [...list.filter((p) => p.username !== request.username), request]);
      }
      refreshBadge();
      reload(); // also drops an automatic refresh that started before the answer
      toast.success(
        choice === 'accept'
          ? `${request.display_name} can now see your books.`
          : `Declined ${request.display_name}’s request.`,
      );
    } catch (err) {
      toast.error(describeError(err).message);
      reload();
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="narrow" aria-labelledby="requests-heading">
      <h1 id="requests-heading" className="page-title">
        Follow requests
      </h1>
      {error !== undefined && <ErrorBanner error={error} onRetry={reload} retrying={loading} />}
      {accepted.length > 0 && (
        <section className="follow-back" aria-labelledby="follow-back-heading">
          <h2 id="follow-back-heading">Follow back?</h2>
          <ul className="people-list" aria-label="Follow back">
            {accepted.map((person) => (
              <li key={person.username} className="person card">
                <PersonLink person={person} detail="can now see your books" />
                <span className="person__actions">
                  <FollowButton
                    username={person.username}
                    displayName={person.display_name}
                    isPublic={person.is_public}
                    status={person.follow_status}
                    onChange={(follow_status) =>
                      setAccepted((list) =>
                        list.map((p) =>
                          p.username === person.username ? { ...p, follow_status } : p,
                        ),
                      )
                    }
                    size="small"
                    back
                  />
                  {person.follow_status === 'none' && (
                    <button
                      type="button"
                      className="btn btn--ghost btn--small"
                      onClick={() => dismiss(person.username)}
                      aria-label={`Not now: don’t follow ${person.display_name} back`}
                    >
                      Not now
                    </button>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {loading && data === undefined && <Spinner label="Loading requests…" />}
      {data !== undefined && data.length === 0 && (
        <EmptyState title="No requests right now" icon="✉️">
          When someone asks to follow your private profile, they’ll appear here.
        </EmptyState>
      )}
      {data !== undefined && data.length > 0 && (
        <ul className="people-list" aria-label="Follow requests">
          {data.map((request) => (
            <li key={request.username} className="person card">
              <PersonLink person={request} detail={`asked ${formatDate(request.requested_at)}`} />
              <span className="person__actions">
                <button
                  type="button"
                  className="btn btn--primary btn--small"
                  disabled={busy !== null}
                  onClick={() => answer(request, 'accept')}
                  aria-label={`Accept ${request.display_name}`}
                >
                  Accept
                </button>
                <button
                  type="button"
                  className="btn btn--ghost btn--small"
                  disabled={busy !== null}
                  onClick={() => answer(request, 'decline')}
                  aria-label={`Decline ${request.display_name}`}
                >
                  Decline
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function PersonLink({ person, detail }: { person: FollowRequest; detail: string }) {
  return (
    <Link to={`/u/${person.username}`} className="person__link">
      <Avatar name={person.display_name} username={person.username} />
      <span className="person__names">
        <span className="person__name">{person.display_name}</span>
        <span className="person__handle">
          @{person.username} · {detail}
        </span>
      </span>
    </Link>
  );
}
