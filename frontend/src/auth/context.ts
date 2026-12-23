import { createContext, useContext } from 'react';
import type { User } from '../types';

export type AuthState =
  | { status: 'loading' }
  /** `switched`: someone else was logged in here when their session ended. */
  | { status: 'authenticated'; user: User; switched?: boolean }
  /**
   * `loggedOut`: they chose to leave, so the next login starts on the home page.
   * `endedUserId`: whose session ended by itself; only they go back to where they were.
   */
  | { status: 'anonymous'; loggedOut?: boolean; endedUserId?: number }
  /** Couldn't even ask the server who we are (e.g. backend down). */
  | { status: 'error'; error: unknown };

export interface AuthApi {
  state: AuthState;
  /** The logged-in user, or null. */
  user: User | null;
  /** After a successful login/register/profile update. */
  setUser: (user: User) => void;
  logout: () => Promise<void>;
  /** The server already ended it (account deleted): just forget the user here. */
  endSession: () => void;
  /** Ask the server again (after an error). */
  retry: () => void;
}

export const AuthContext = createContext<AuthApi | null>(null);

export function useAuth(): AuthApi {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error('useAuth must be used inside <AuthProvider>');
  return auth;
}
