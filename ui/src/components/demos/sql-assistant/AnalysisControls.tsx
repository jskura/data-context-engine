import type { AnalysisComponent } from '../../../api/sqlAssistant.ts';

interface AnalysisControlsProps {
  components: AnalysisComponent[];
  onChange: (components: AnalysisComponent[]) => void;
  onAnalyze: () => void;
  loading: boolean;
  disabled: boolean;
}

const ALL_COMPONENTS: { key: AnalysisComponent; label: string }[] = [
  { key: 'tables', label: 'Tables' },
  { key: 'joins', label: 'Joins' },
  { key: 'security', label: 'Security' },
  { key: 'performance', label: 'Performance' },
  { key: 'disambiguation', label: 'Terms' },
];

export default function AnalysisControls({
  components,
  onChange,
  onAnalyze,
  loading,
  disabled,
}: AnalysisControlsProps) {
  const toggleComponent = (key: AnalysisComponent) => {
    if (components.includes(key)) {
      onChange(components.filter(c => c !== key));
    } else {
      onChange([...components, key]);
    }
  };

  return (
    <div className="flex items-center gap-3 flex-wrap">
      <button
        onClick={onAnalyze}
        disabled={disabled || loading}
        className="px-5 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-2"
      >
        {loading ? (
          <>
            <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24" fill="none">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
            </svg>
            Analyzing...
          </>
        ) : (
          'Analyze'
        )}
      </button>

      <span className="text-xs text-[var(--text-muted)]">Components:</span>
      {ALL_COMPONENTS.map(({ key, label }) => (
        <label key={key} className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)] cursor-pointer">
          <input
            type="checkbox"
            checked={components.includes(key)}
            onChange={() => toggleComponent(key)}
            className="rounded border-[var(--border)] bg-[var(--bg-card)]"
          />
          {label}
        </label>
      ))}
    </div>
  );
}
