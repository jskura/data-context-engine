import type { PatternTemplate } from '../../api/types.ts';

interface TemplateGalleryProps {
  templates: PatternTemplate[];
  onSelect: (id: string) => void;
}

const CATEGORY_COLORS: Record<string, string> = {
  discovery: '#10B981',
  governance: '#8B5CF6',
  quality: '#F59E0B',
};

export default function TemplateGallery({ templates, onSelect }: TemplateGalleryProps) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
      {templates.map(t => {
        const catColor = CATEGORY_COLORS[t.category.toLowerCase()] || '#64748B';
        return (
          <button
            key={t.id}
            onClick={() => onSelect(t.id)}
            className="text-left rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4 hover:bg-[var(--bg-card)] transition-colors"
          >
            <div className="flex items-center gap-2 mb-2">
              <span
                className="px-2 py-0.5 rounded-full text-[10px] font-medium text-white"
                style={{ backgroundColor: catColor }}
              >
                {t.category}
              </span>
            </div>
            <h3 className="text-sm font-medium text-[var(--text-primary)] mb-1">{t.name}</h3>
            <p className="text-xs text-[var(--text-muted)] line-clamp-2">{t.description}</p>
            <div className="mt-2 text-[10px] text-[var(--text-muted)]">
              {t.parameters.length} parameter{t.parameters.length !== 1 ? 's' : ''}
            </div>
          </button>
        );
      })}
    </div>
  );
}
