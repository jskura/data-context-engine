import { useState } from 'react';
import GlossaryTreeNav from '../components/glossary/GlossaryTreeNav.tsx';
import TermDetail from '../components/glossary/TermDetail.tsx';

export default function Glossary() {
  const [selectedTermId, setSelectedTermId] = useState<string | null>(null);

  return (
    <div className="flex h-full">
      <aside className="w-72 border-r border-[var(--border)] bg-[var(--bg-surface)] shrink-0">
        <GlossaryTreeNav
          onTermSelect={setSelectedTermId}
          selectedTermId={selectedTermId ?? undefined}
        />
      </aside>

      <div className="flex-1 overflow-y-auto">
        {selectedTermId ? (
          <TermDetail termId={selectedTermId} />
        ) : (
          <div className="flex items-center justify-center h-full text-[var(--text-muted)]">
            Select a glossary term to view details
          </div>
        )}
      </div>
    </div>
  );
}
