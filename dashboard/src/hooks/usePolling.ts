import { useEffect, useRef, useState } from "react";

const POLL_INTERVAL_MS = 4000;

interface PollState<T> {
  data: T | null;
  error: Error | null;
  loading: boolean;
}

export function usePolling<T>(
  fetcher: () => Promise<T>,
  deps: React.DependencyList,
  intervalMs = POLL_INTERVAL_MS,
) {
  const [state, setState] = useState<PollState<T>>({ data: null, error: null, loading: true });
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;

    async function tick() {
      // Skip the network call while the tab is hidden; still reschedule so
      // polling resumes on its own once the tab is visible again.
      if (document.visibilityState !== "hidden") {
        try {
          const data = await fetcherRef.current();
          if (!cancelled) setState({ data, error: null, loading: false });
        } catch (err) {
          if (!cancelled) setState((s) => ({ ...s, error: err as Error, loading: false }));
        }
      }
      if (!cancelled) timer = setTimeout(tick, intervalMs);
    }

    setState((s) => ({ ...s, loading: true }));
    tick();

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return state;
}
