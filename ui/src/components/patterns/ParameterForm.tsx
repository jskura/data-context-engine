import { useState, useRef, useEffect } from 'react';
import { ChevronDown, X } from 'lucide-react';
import type { PatternParameter, PatternSuggestions } from '../../api/types.ts';

interface ParameterFormProps {
  parameters: PatternParameter[];
  suggestions?: PatternSuggestions;
  onSubmit: (values: Record<string, unknown>) => void;
  loading?: boolean;
}

/* ------------------------------------------------------------------ */
/*  Inline suggestion dropdown – matches EntityPicker styling         */
/* ------------------------------------------------------------------ */

function SuggestionInput({
  value,
  onChange,
  options,
  placeholder,
  required,
}: {
  value: string;
  onChange: (v: string) => void;
  options: string[];
  placeholder?: string;
  required?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  // close on outside click
  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  const filtered = value
    ? options.filter(o => o.toLowerCase().includes(value.toLowerCase()))
    : options;

  const handleSelect = (opt: string) => {
    onChange(opt);
    setOpen(false);
  };

  return (
    <div ref={containerRef} className="relative">
      <div className="relative">
        <input
          type="text"
          value={value}
          onChange={e => { onChange(e.target.value); setOpen(true); }}
          onFocus={() => setOpen(true)}
          required={required}
          placeholder={placeholder}
          className="w-full pl-3 pr-8 py-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] outline-none focus:ring-1 focus:ring-blue-500/40"
        />
        {value ? (
          <button
            type="button"
            onClick={() => { onChange(''); setOpen(true); }}
            className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <X size={14} />
          </button>
        ) : (
          <ChevronDown
            size={14}
            className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--text-muted)] pointer-events-none"
          />
        )}
      </div>

      {open && filtered.length > 0 && (
        <div className="absolute z-50 w-full mt-1 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] shadow-lg max-h-48 overflow-y-auto">
          {filtered.map(opt => (
            <button
              key={opt}
              type="button"
              onClick={() => handleSelect(opt)}
              className="w-full px-3 py-1.5 text-left text-sm font-mono text-[var(--text-primary)] hover:bg-[var(--bg-card)] truncate"
            >
              {value ? highlightMatch(opt, value) : opt}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Bold the substring that matches the user's query. */
function highlightMatch(text: string, query: string) {
  const idx = text.toLowerCase().indexOf(query.toLowerCase());
  if (idx === -1) return text;
  return (
    <>
      {text.slice(0, idx)}
      <span className="text-blue-400 font-semibold">{text.slice(idx, idx + query.length)}</span>
      {text.slice(idx + query.length)}
    </>
  );
}

/* ------------------------------------------------------------------ */
/*  Main form                                                         */
/* ------------------------------------------------------------------ */

export default function ParameterForm({ parameters, suggestions, onSubmit, loading }: ParameterFormProps) {
  const [values, setValues] = useState<Record<string, string>>(() => {
    const init: Record<string, string> = {};
    for (const p of parameters) {
      init[p.name] = p.default != null ? String(p.default) : '';
    }
    return init;
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const parsed: Record<string, unknown> = {};
    for (const p of parameters) {
      const v = values[p.name];
      if (p.type === 'int' || p.type === 'integer') parsed[p.name] = parseInt(v) || 0;
      else if (p.type === 'float' || p.type === 'number') parsed[p.name] = parseFloat(v) || 0;
      else if (p.type === 'boolean' || p.type === 'bool') parsed[p.name] = v === 'true';
      else parsed[p.name] = v;
    }
    onSubmit(parsed);
  };

  const getSuggestionList = (p: PatternParameter): string[] => {
    if (!suggestions || !p.suggestions_key) return [];
    return (suggestions as unknown as Record<string, string[]>)[p.suggestions_key] ?? [];
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      {parameters.map(p => {
        const options = getSuggestionList(p);

        return (
          <div key={p.name}>
            <label className="block text-xs text-[var(--text-muted)] mb-1">
              {p.name}
              {p.required && <span className="text-red-400 ml-0.5">*</span>}
              {p.description && (
                <span className="ml-1 text-[var(--text-muted)]">— {p.description}</span>
              )}
            </label>
            {p.type === 'boolean' || p.type === 'bool' ? (
              <select
                value={values[p.name]}
                onChange={e => setValues(prev => ({ ...prev, [p.name]: e.target.value }))}
                className="w-full px-3 py-1.5 rounded border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] outline-none"
              >
                <option value="true">True</option>
                <option value="false">False</option>
              </select>
            ) : options.length > 0 ? (
              <SuggestionInput
                value={values[p.name]}
                onChange={v => setValues(prev => ({ ...prev, [p.name]: v }))}
                options={options}
                placeholder={`Select or type (${options.length} available)...`}
                required={p.required}
              />
            ) : (
              <input
                type={p.type === 'int' || p.type === 'integer' || p.type === 'float' || p.type === 'number' ? 'number' : 'text'}
                value={values[p.name]}
                onChange={e => setValues(prev => ({ ...prev, [p.name]: e.target.value }))}
                required={p.required}
                className="w-full px-3 py-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] outline-none focus:ring-1 focus:ring-blue-500/40"
                step={p.type === 'float' || p.type === 'number' ? '0.01' : undefined}
              />
            )}
          </div>
        );
      })}
      <button
        type="submit"
        disabled={loading}
        className="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 disabled:opacity-40"
      >
        {loading ? 'Running...' : 'Run Pattern'}
      </button>
    </form>
  );
}
