import { createContext, useContext, useEffect, useRef, useState, useCallback } from 'react';
import type { WizardActivity, DraftStatus } from '../api/types.ts';
import { getWizardActivity, getDraftStatusMap } from '../api/wizard.ts';

interface WizardActivityState {
  activity: WizardActivity | null;
  draftStatusMap: Record<string, DraftStatus>;
  loading: boolean;
  error: string | null;
  refreshStatusMap: () => void;
}

const WizardActivityContext = createContext<WizardActivityState>({
  activity: null,
  draftStatusMap: {},
  loading: false,
  error: null,
  refreshStatusMap: () => {},
});

export function WizardActivityProvider({ children }: { children: React.ReactNode }) {
  const [activity, setActivity] = useState<WizardActivity | null>(null);
  const [draftStatusMap, setDraftStatusMap] = useState<Record<string, DraftStatus>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const prevJobCountRef = useRef(0);

  const fetchStatusMap = useCallback(async () => {
    try {
      const result = await getDraftStatusMap();
      setDraftStatusMap(result.statuses);
    } catch {
      // Non-critical — status badges just won't show
    }
  }, []);

  const fetchActivity = useCallback(async () => {
    try {
      const result = await getWizardActivity();
      setActivity(result);
      setError(null);

      const activeCount = result.active_jobs.length;
      if (activeCount < prevJobCountRef.current) {
        fetchStatusMap();
      }
      prevJobCountRef.current = activeCount;
    } catch {
      setError('Wizard activity unavailable');
    }
  }, [fetchStatusMap]);

  useEffect(() => {
    setLoading(true);
    Promise.all([fetchActivity(), fetchStatusMap()]).finally(() => setLoading(false));

    intervalRef.current = setInterval(fetchActivity, 3000);

    const handleVisibility = () => {
      if (document.hidden) {
        if (intervalRef.current) clearInterval(intervalRef.current);
      } else {
        fetchActivity();
        intervalRef.current = setInterval(fetchActivity, 3000);
      }
    };
    document.addEventListener('visibilitychange', handleVisibility);

    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [fetchActivity, fetchStatusMap]);

  return (
    <WizardActivityContext.Provider
      value={{ activity, draftStatusMap, loading, error, refreshStatusMap: fetchStatusMap }}
    >
      {children}
    </WizardActivityContext.Provider>
  );
}

export function useWizardActivity() {
  return useContext(WizardActivityContext);
}
