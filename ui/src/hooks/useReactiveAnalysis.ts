import { useState, useRef, useCallback, useEffect } from 'react';
import { analyzeSql } from '../api/sqlAssistant.ts';
import type { AnalysisComponent } from '../api/sqlAssistant.ts';
import type { SqlAnalysisResponse } from '../api/types.ts';

/** Fast tier: tables + joins only. Fires quickly for most actionable suggestions. */
const FAST_DEBOUNCE_MS = 300;
const FAST_COMPONENTS: AnalysisComponent[] = ['tables', 'joins'];

/** Full tier: all 5 components. Fires after a longer pause. */
const FULL_DEBOUNCE_MS = 800;
const FULL_COMPONENTS: AnalysisComponent[] = ['tables', 'joins', 'security', 'performance', 'disambiguation', 'metrics'];

/** Hard timeout: abort requests that take longer than this. */
const TIMEOUT_MS = 3000;

/** Minimum SQL length before triggering analysis (avoid noise). */
const MIN_SQL_LENGTH = 8;

export interface ReactiveAnalysisState {
  /** Most recent successful analysis result. Persists across loading states. */
  result: SqlAnalysisResponse | null;
  /** True while a request is in-flight. */
  analyzing: boolean;
  /** Error message from most recent failed request. Clears on next success. */
  error: string | null;
  /** Number of analyses completed this session (for tracking). */
  analysisCount: number;
}

export interface UseReactiveAnalysisReturn extends ReactiveAnalysisState {
  /** Force an immediate full analysis (bypasses debounce). */
  analyzeNow: () => void;
}

export function useReactiveAnalysis(
  sql: string,
  role: string | undefined,
): UseReactiveAnalysisReturn {
  const [state, setState] = useState<ReactiveAnalysisState>({
    result: null,
    analyzing: false,
    error: null,
    analysisCount: 0,
  });

  const abortRef = useRef<AbortController | null>(null);
  const fastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const fullTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const sqlRef = useRef(sql);
  sqlRef.current = sql;

  const fireAnalysis = useCallback(async (components: AnalysisComponent[]) => {
    const currentSql = sqlRef.current;

    // Don't analyze trivially short SQL
    if (currentSql.trim().length < MIN_SQL_LENGTH) {
      return;
    }

    // Abort any in-flight request
    if (abortRef.current) {
      abortRef.current.abort();
    }

    const controller = new AbortController();
    abortRef.current = controller;

    // Hard timeout safety
    const timeout = setTimeout(() => controller.abort(), TIMEOUT_MS);

    setState(prev => ({ ...prev, analyzing: true }));

    try {
      const data = await analyzeSql(currentSql, role, components, 'bigquery', controller.signal);

      // Only apply if this is still the latest request (sql hasn't changed)
      if (sqlRef.current === currentSql) {
        setState(prev => ({
          // Merge: fast-tier result keeps previous security/perf/terms,
          // full-tier result overwrites everything
          result: components.length < FULL_COMPONENTS.length
            ? { ...prev.result, ...data }   // Fast tier: merge into existing
            : data,                          // Full tier: replace all
          analyzing: false,
          error: null,
          analysisCount: prev.analysisCount + 1,
        }));
      }
    } catch (err: unknown) {
      // Ignore abort errors (expected when cancelled)
      if (err instanceof Error && err.name === 'AbortError') return;
      if (err instanceof Error && err.name === 'CanceledError') return;

      setState(prev => ({
        ...prev,
        analyzing: false,
        error: err instanceof Error ? err.message : 'Analysis failed',
        // Keep previous result visible on error
      }));
    } finally {
      clearTimeout(timeout);
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
    }
  }, [role]);

  // Tiered debounce: reset both timers on every sql change
  useEffect(() => {
    // Clear existing timers
    if (fastTimerRef.current) clearTimeout(fastTimerRef.current);
    if (fullTimerRef.current) clearTimeout(fullTimerRef.current);

    // Fast tier (tables + joins) — fires after 300ms
    fastTimerRef.current = setTimeout(() => fireAnalysis(FAST_COMPONENTS), FAST_DEBOUNCE_MS);

    // Full tier (all components) — fires after 800ms
    fullTimerRef.current = setTimeout(() => fireAnalysis(FULL_COMPONENTS), FULL_DEBOUNCE_MS);

    return () => {
      if (fastTimerRef.current) clearTimeout(fastTimerRef.current);
      if (fullTimerRef.current) clearTimeout(fullTimerRef.current);
    };
  }, [sql, fireAnalysis]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (abortRef.current) abortRef.current.abort();
      if (fastTimerRef.current) clearTimeout(fastTimerRef.current);
      if (fullTimerRef.current) clearTimeout(fullTimerRef.current);
    };
  }, []);

  const analyzeNow = useCallback(() => {
    if (fastTimerRef.current) clearTimeout(fastTimerRef.current);
    if (fullTimerRef.current) clearTimeout(fullTimerRef.current);
    fireAnalysis(FULL_COMPONENTS);
  }, [fireAnalysis]);

  return { ...state, analyzeNow };
}
