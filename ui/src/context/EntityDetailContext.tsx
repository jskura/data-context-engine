import { createContext, useState, useCallback, type ReactNode } from 'react';

export interface EntityDetailContextValue {
  entityId: string | null;
  isOpen: boolean;
  open: (id: string) => void;
  close: () => void;
}

export const EntityDetailContext = createContext<EntityDetailContextValue | null>(null);

export function EntityDetailProvider({ children }: { children: ReactNode }) {
  const [entityId, setEntityId] = useState<string | null>(null);
  const [isOpen, setIsOpen] = useState(false);

  const open = useCallback((id: string) => {
    setEntityId(id);
    setIsOpen(true);
  }, []);

  const close = useCallback(() => {
    setIsOpen(false);
    setTimeout(() => setEntityId(null), 300); // allow slide-out animation
  }, []);

  return (
    <EntityDetailContext.Provider value={{ entityId, isOpen, open, close }}>
      {children}
    </EntityDetailContext.Provider>
  );
}
