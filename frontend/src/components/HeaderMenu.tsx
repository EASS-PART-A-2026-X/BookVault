import { useEffect, useRef, useState } from 'react';
import { NavLink, useNavigate } from 'react-router';
import { useAuth } from '../auth/context';
import { describeError } from '../lib/errors';
import { useToast } from '../toast/context';

/** The three-line button in the header: Settings and Log out. */
export function HeaderMenu() {
  const { logout } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    function handlePointerDown(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key !== 'Escape') return;
      setOpen(false);
      button.current?.focus();
    }
    document.addEventListener('pointerdown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [open]);

  async function handleLogout() {
    setLeaving(true);
    try {
      await logout();
      toast.success('You’ve been logged out.');
      navigate('/login', { replace: true });
    } catch (error) {
      toast.error(`Couldn’t log out: ${describeError(error).message}`);
      setLeaving(false);
    }
  }

  return (
    <div
      className="header-menu"
      ref={root}
      onBlur={(event) => {
        // Tabbed past the end. (No relatedTarget = a click; Safari doesn't focus buttons.)
        const next = event.relatedTarget;
        if (next && !event.currentTarget.contains(next)) setOpen(false);
      }}
    >
      <button
        ref={button}
        type="button"
        className="header-menu__button"
        aria-label="Menu"
        aria-expanded={open}
        aria-controls="header-menu"
        onClick={() => setOpen((shown) => !shown)}
      >
        <span className="header-menu__lines" aria-hidden="true" />
      </button>
      <ul id="header-menu" className="header-menu__list" hidden={!open}>
        <li>
          <NavLink to="/settings" className="header-menu__item" onClick={() => setOpen(false)}>
            Settings
          </NavLink>
        </li>
        <li>
          <button
            type="button"
            className="header-menu__item"
            onClick={handleLogout}
            disabled={leaving}
          >
            {leaving ? 'Logging out…' : 'Log out'}
          </button>
        </li>
      </ul>
    </div>
  );
}
