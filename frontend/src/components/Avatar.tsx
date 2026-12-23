import { useState } from 'react';
import { pictureSrc } from '../api/books';

interface Props {
  person: { username: string; display_name: string; avatar_url: string | null };
  size?: 'sm' | 'md' | 'lg';
}

/**
 * The profile picture, or initials in a steel ring (the colour is stable per username).
 * Decorative: the name is always next to it.
 */
export function Avatar({ person, size = 'md' }: Props) {
  const { username, display_name: name, avatar_url: url } = person;
  const [brokenUrl, setBrokenUrl] = useState<string | null>(null);
  if (url && url !== brokenUrl) {
    return (
      <img
        className={`avatar avatar--${size}`}
        src={pictureSrc(url)}
        alt=""
        onError={() => setBrokenUrl(url)}
      />
    );
  }
  const initials =
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join('') || username.slice(0, 1).toUpperCase();
  const hue = [...username].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % 360;
  return (
    <span
      className={`avatar avatar--${size}`}
      style={{ '--avatar-hue': hue } as React.CSSProperties}
      aria-hidden="true"
    >
      {initials}
    </span>
  );
}
