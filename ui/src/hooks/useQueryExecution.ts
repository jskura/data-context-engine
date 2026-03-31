import { useState, useCallback, useRef } from 'react';
import client from '../api/client.ts';

export interface ColumnInfo {
  name: string;
  type: string;
}

export interface QueryExecutionResult {
  status: 'success' | 'error';
  columns: ColumnInfo[];
  rows: unknown[][];
  total_rows: number;
  truncated: boolean;
  bytes_processed: number;
  estimated_cost_usd: number;
  execution_time_ms: number;
  warnings: string[];
  error?: string;
  error_type?: string;
}

export interface UseQueryExecutionReturn {
  result: QueryExecutionResult | null;
  executing: boolean;
  execute: (sql: string) => Promise<void>;
  clear: () => void;
}

export function useQueryExecution(): UseQueryExecutionReturn {
  const [result, setResult] = useState<QueryExecutionResult | null>(null);
  const [executing, setExecuting] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const execute = useCallback(async (sql: string) => {
    if (!sql.trim()) return;

    // Abort previous request
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setExecuting(true);
    setResult(null);

    try {
      const { data } = await client.post('/nl2sql/execute', {
        sql,
        max_rows: 100,
        timeout_seconds: 30,
      }, {
        signal: controller.signal,
        timeout: 35000,
      });

      setResult(data);
    } catch (err: unknown) {
      if (err instanceof Error && (err.name === 'AbortError' || err.name === 'CanceledError')) return;
      setResult({
        status: 'error',
        columns: [],
        rows: [],
        total_rows: 0,
        truncated: false,
        bytes_processed: 0,
        estimated_cost_usd: 0,
        execution_time_ms: 0,
        warnings: [],
        error: err instanceof Error ? err.message : 'Execution failed',
        error_type: 'NETWORK',
      });
    } finally {
      setExecuting(false);
      if (abortRef.current === controller) abortRef.current = null;
    }
  }, []);

  const clear = useCallback(() => {
    setResult(null);
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
  }, []);

  return { result, executing, execute, clear };
}
