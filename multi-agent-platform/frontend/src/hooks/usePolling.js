import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Calls `fetcher` immediately and then every `intervalMs` while `enabled` is true.
 * Keeps the last good data when a poll fails (error is exposed separately).
 */
export function usePolling(fetcher, intervalMs, deps = [], { enabled = true } = {}) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  const refresh = useCallback(async () => {
    try {
      const result = await fetcherRef.current();
      setData(result);
      setError(null);
      return result;
    } catch (err) {
      setError(err);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    let timer;
    const tick = async () => {
      await refresh();
      if (!cancelled && enabled && intervalMs) timer = setTimeout(tick, intervalMs);
    };
    setLoading(true);
    tick();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, enabled, intervalMs]);

  return { data, error, loading, refresh };
}
