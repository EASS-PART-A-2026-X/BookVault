import { listTropes } from '../api/books';
import { useCounts } from './useCounts';

/** Tropes in use. */
export function useTropes(refreshKey: unknown = null) {
  return useCounts('tropes', listTropes, refreshKey);
}
