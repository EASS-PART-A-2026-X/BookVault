import { listSeries } from '../api/books';
import { useCounts } from './useCounts';

/** Series in use. */
export function useSeries(refreshKey: unknown = null) {
  return useCounts('series', listSeries, refreshKey);
}
