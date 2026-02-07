import { UserCircle, ChevronDown } from 'lucide-react';
import { useState, useRef, useEffect } from 'react';
import { useRole } from '../../hooks/useRole.ts';
import { ROLES } from '../../lib/constants.ts';
import type { UserRole } from '../../api/types.ts';

export default function RoleSelector({ expanded }: { expanded: boolean }) {
  const { role, setRole } = useRole();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  const currentLabel = ROLES.find(r => r.value === role)?.label ?? role;

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-2 w-full px-3 py-2 rounded-lg hover:bg-[var(--bg-card)] transition-colors text-[var(--text-secondary)]"
        title={`Role: ${currentLabel}`}
      >
        <UserCircle size={20} />
        {expanded && (
          <>
            <span className="text-sm truncate flex-1 text-left">{currentLabel}</span>
            <ChevronDown size={14} />
          </>
        )}
      </button>
      {open && (
        <div className="absolute bottom-full left-0 mb-1 w-48 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] shadow-lg py-1 z-50">
          {ROLES.map(r => (
            <button
              key={r.value}
              onClick={() => { setRole(r.value as UserRole); setOpen(false); }}
              className={`w-full text-left px-3 py-1.5 text-sm hover:bg-[var(--bg-card)] transition-colors ${
                role === r.value ? 'text-blue-500 font-medium' : 'text-[var(--text-primary)]'
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
