import { useState, useEffect, useCallback, useRef } from 'react';

export function useApi<T>(fetcher: () => Promise<T>, deps: unknown[] = []): {
  data: T | null;
  loading: boolean;
  error: string | null;
  refetch: () => void;
} {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const counterRef = useRef(0);

  const fetchData = useCallback(() => {
    const id = ++counterRef.current;
    setLoading(true);
    setError(null);
    fetcher()
      .then((result) => {
        if (id === counterRef.current) {
          setData(result);
          setLoading(false);
        }
      })
      .catch((err: Error) => {
        if (id === counterRef.current) {
          setError(err.message);
          setLoading(false);
        }
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  return { data, loading, error, refetch: fetchData };
}
