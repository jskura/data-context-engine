import { useState, useEffect } from 'react';
import { useEntityDetail } from '../hooks/useEntityDetail.ts';
import TemplateGallery from '../components/patterns/TemplateGallery.tsx';
import ParameterForm from '../components/patterns/ParameterForm.tsx';
import PatternResults from '../components/patterns/PatternResults.tsx';
import { getPatternTemplates, getPatternSuggestions, executePattern } from '../api/patterns.ts';
import type { PatternTemplate, PatternExecutionResponse, PatternSuggestions } from '../api/types.ts';
import { ArrowLeft } from 'lucide-react';

export default function Patterns() {
  const { open: openEntity } = useEntityDetail();
  const [templates, setTemplates] = useState<PatternTemplate[]>([]);
  const [suggestions, setSuggestions] = useState<PatternSuggestions>({ entity_type: [], source_system: [], tag_category: [] });
  const [selectedTemplate, setSelectedTemplate] = useState<PatternTemplate | null>(null);
  const [results, setResults] = useState<PatternExecutionResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [executing, setExecuting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      getPatternTemplates(),
      getPatternSuggestions().catch(() => ({ entity_type: [], source_system: [], tag_category: [] })),
    ])
      .then(([t, s]) => { setTemplates(t); setSuggestions(s); })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const handleSelect = (id: string) => {
    const t = templates.find(t => t.id === id);
    if (t) {
      setSelectedTemplate(t);
      setResults(null);
    }
  };

  const handleRun = async (values: Record<string, unknown>) => {
    if (!selectedTemplate) return;
    setExecuting(true);
    setError(null);
    try {
      const data = await executePattern(selectedTemplate.id, values);
      setResults(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to execute pattern');
    } finally {
      setExecuting(false);
    }
  };

  const handleBack = () => {
    setSelectedTemplate(null);
    setResults(null);
    setError(null);
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">Pattern Templates</h1>

      {loading && (
        <div className="animate-pulse space-y-4">
          <div className="h-24 bg-[var(--bg-card)] rounded-xl" />
          <div className="h-24 bg-[var(--bg-card)] rounded-xl" />
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{error}</div>
      )}

      {!loading && !selectedTemplate && (
        <TemplateGallery templates={templates} onSelect={handleSelect} />
      )}

      {selectedTemplate && (
        <div className="space-y-4">
          <button
            onClick={handleBack}
            className="flex items-center gap-1 text-sm text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <ArrowLeft size={14} />
            Back to templates
          </button>

          <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
            <h2 className="text-lg font-bold text-[var(--text-primary)]">{selectedTemplate.name}</h2>
            <p className="text-sm text-[var(--text-muted)] mt-1">{selectedTemplate.description}</p>
          </div>

          <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
            <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">Parameters</h3>
            <ParameterForm
              parameters={selectedTemplate.parameters}
              suggestions={suggestions}
              onSubmit={handleRun}
              loading={executing}
            />
          </div>

          {results && (
            <div className="space-y-2">
              <div className="text-sm text-[var(--text-muted)]">
                {results.total} matches ({results.took_ms}ms)
              </div>
              <PatternResults matches={results.matches} onEntityClick={openEntity} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
