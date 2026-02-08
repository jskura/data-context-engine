import { useState } from 'react';
import type { PatternParameter } from '../../api/types.ts';

interface ParameterFormProps {
  parameters: PatternParameter[];
  onSubmit: (values: Record<string, unknown>) => void;
  loading?: boolean;
}

export default function ParameterForm({ parameters, onSubmit, loading }: ParameterFormProps) {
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

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      {parameters.map(p => (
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
          ) : (
            <input
              type={p.type === 'int' || p.type === 'integer' || p.type === 'float' || p.type === 'number' ? 'number' : 'text'}
              value={values[p.name]}
              onChange={e => setValues(prev => ({ ...prev, [p.name]: e.target.value }))}
              required={p.required}
              className="w-full px-3 py-1.5 rounded border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] outline-none focus:ring-1 focus:ring-blue-500/40"
              step={p.type === 'float' || p.type === 'number' ? '0.01' : undefined}
            />
          )}
        </div>
      ))}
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
