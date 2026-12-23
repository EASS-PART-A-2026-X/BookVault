import { useEffect, useState } from 'react';
import { SEARCH_MAX_LENGTH } from '../types';

const DEBOUNCE_MS = 300;

/** Title/author search: updates the filter shortly after typing stops. */
export function SearchBox({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  const [text, setText] = useState(value);
  const [lastValue, setLastValue] = useState(value);
  // Changed from outside ("Clear filters", Back): show that. Our own update arrives
  // trimmed, so keep what was typed or a space between two words would disappear.
  if (value !== lastValue) {
    setLastValue(value);
    if (value !== text.trim()) setText(value);
  }

  useEffect(() => {
    if (text.trim() === value) return;
    const timer = window.setTimeout(() => onChange(text.trim()), DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [text, value, onChange]);

  return (
    <div className="field filters__search">
      <label htmlFor="filter-q">Search</label>
      <input
        id="filter-q"
        type="search"
        placeholder="Title or author"
        value={text}
        onChange={(e) => setText(e.target.value)}
        maxLength={SEARCH_MAX_LENGTH}
        autoComplete="off"
      />
    </div>
  );
}
