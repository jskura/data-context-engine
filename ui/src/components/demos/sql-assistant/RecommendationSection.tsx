import { useState, useEffect, useRef } from 'react';
import { ChevronDown } from 'lucide-react';

/**
 * Static class lookup — avoids Tailwind JIT purging dynamic classes.
 * Tailwind cannot detect `border-l-${var}` at build time.
 * Every class string here is a full literal that Tailwind can see.
 */
const ACCENT_CLASSES = {
  security:    { border: 'border-l-red-500',    text: 'text-red-500',    bg: 'bg-red-500/10' },
  tables:      { border: 'border-l-blue-500',   text: 'text-blue-500',   bg: 'bg-blue-500/10' },
  metrics:     { border: 'border-l-purple-500', text: 'text-purple-500', bg: 'bg-purple-500/10' },
  joins:       { border: 'border-l-indigo-500', text: 'text-indigo-500', bg: 'bg-indigo-500/10' },
  performance: { border: 'border-l-amber-500',  text: 'text-amber-500',  bg: 'bg-amber-500/10' },
  terms:       { border: 'border-l-teal-500',   text: 'text-teal-500',   bg: 'bg-teal-500/10' },
} as const;

export type SectionId = keyof typeof ACCENT_CLASSES;

interface RecommendationSectionProps {
  id: SectionId;
  title: string;
  count: number;
  icon: React.ReactNode;
  children: React.ReactNode;
  defaultExpanded?: boolean;
}

export default function RecommendationSection({
  id,
  title,
  count,
  icon,
  children,
  defaultExpanded = true,
}: RecommendationSectionProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const prevCountRef = useRef(count);
  const accent = ACCENT_CLASSES[id];

  // Auto-expand when new results arrive (0 -> N transition)
  useEffect(() => {
    if (prevCountRef.current === 0 && count > 0) {
      setExpanded(true);
    }
    prevCountRef.current = count;
  }, [count]);

  return (
    <div
      className={`rounded-lg border border-[var(--border)] overflow-hidden transition-all duration-200 ${
        count > 0 ? `border-l-2 ${accent.border}` : ''
      }`}
    >
      {/* Header (always visible) */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center justify-between px-3 py-2 bg-[var(--bg-surface)] hover:bg-[var(--bg-card)] transition-colors"
      >
        <div className="flex items-center gap-2">
          <span className={accent.text}>{icon}</span>
          <span className="text-sm font-medium text-[var(--text-primary)]">{title}</span>
          <span className={`px-1.5 py-0.5 rounded-full ${accent.bg} ${accent.text} text-[10px] font-mono`}>
            {count}
          </span>
        </div>
        <ChevronDown
          size={14}
          className={`text-[var(--text-muted)] transition-transform duration-200 ${expanded ? '' : '-rotate-90'}`}
        />
      </button>

      {/* Content (collapsible) */}
      {expanded && (
        <div className="px-3 pb-3 pt-1 space-y-2">
          {children}
        </div>
      )}
    </div>
  );
}
