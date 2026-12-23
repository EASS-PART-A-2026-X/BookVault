import { useState, type ReactNode } from 'react';

interface Props {
  id: string;
  label: ReactNode;
  value: string;
  onChange: (value: string) => void;
  onBlur?: () => void;
  error?: string;
  hint?: ReactNode;
  type?: 'text' | 'password' | 'email';
  autoComplete?: string;
  required?: boolean;
  maxLength?: number;
}

/** A labelled input with its hint and error wired up for screen readers. Passwords get a
 * Show/Hide button. */
export function TextField({
  id,
  label,
  value,
  onChange,
  onBlur,
  error,
  hint,
  type = 'text',
  autoComplete,
  required = false,
  maxLength,
}: Props) {
  const [revealed, setRevealed] = useState(false);
  const isPassword = type === 'password';
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(' ') || undefined;
  const input = (
    <input
      id={id}
      name={id}
      type={isPassword && revealed ? 'text' : type}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      onBlur={onBlur}
      autoComplete={autoComplete}
      aria-required={required || undefined}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy}
      maxLength={maxLength}
      autoCapitalize="off"
      spellCheck={false}
    />
  );
  return (
    <div className={error ? 'field field--invalid' : 'field'}>
      <label htmlFor={id}>{label}</label>
      {isPassword ? (
        <div className="password-input">
          {input}
          <button
            type="button"
            className="password-input__toggle"
            // Keep focus in the field, so its blur check can't move the button mid-click.
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => setRevealed((shown) => !shown)}
          >
            {revealed ? 'Hide' : 'Show'} <span className="visually-hidden">{label}</span>
          </button>
        </div>
      ) : (
        input
      )}
      {hint && (
        <p className="hint small" id={hintId}>
          {hint}
        </p>
      )}
      {error && (
        <p className="field-error" id={errorId}>
          {error}
        </p>
      )}
    </div>
  );
}
