import { useState, useCallback } from 'react';
import type { ContextBreakdown } from '../api/types.ts';
import { getContextBreakdown } from '../api/wizard.ts';

interface ContextOverlayState {
  isActive: boolean;
  breakdown: ContextBreakdown | null;
  overlayEntityIds: string[];
  loading: boolean;
  error: string | null;
  activateOverlay: (entityId: string) => Promise<void>;
  deactivateOverlay: () => void;
}

export function useContextOverlay(): ContextOverlayState {
  const [isActive, setIsActive] = useState(false);
  const [breakdown, setBreakdown] = useState<ContextBreakdown | null>(null);
  const [overlayEntityIds, setOverlayEntityIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const activateOverlay = useCallback(async (entityId: string) => {
    setLoading(true);
    setError(null);
    try {
      const result = await getContextBreakdown(entityId);
      setBreakdown(result);
      setOverlayEntityIds(result.all_entity_ids);
      setIsActive(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load context');
    } finally {
      setLoading(false);
    }
  }, []);

  const deactivateOverlay = useCallback(() => {
    setIsActive(false);
    setBreakdown(null);
    setOverlayEntityIds([]);
    setError(null);
  }, []);

  return {
    isActive,
    breakdown,
    overlayEntityIds,
    loading,
    error,
    activateOverlay,
    deactivateOverlay,
  };
}
