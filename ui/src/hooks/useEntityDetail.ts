import { useContext } from 'react';
import { EntityDetailContext, type EntityDetailContextValue } from '../context/EntityDetailContext.tsx';

export function useEntityDetail(): EntityDetailContextValue {
  const ctx = useContext(EntityDetailContext);
  if (!ctx) throw new Error('useEntityDetail must be used within EntityDetailProvider');
  return ctx;
}
