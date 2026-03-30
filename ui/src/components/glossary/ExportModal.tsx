import { useState, useEffect } from 'react';
import { X, Download } from 'lucide-react';
import { listExporters, exportGlossary } from '../../api/ontology.ts';

interface ExportModalProps {
  open: boolean;
  glossaryId: string;
  onClose: () => void;
}

export default function ExportModal({ open, glossaryId, onClose }: ExportModalProps) {
  const [formats, setFormats] = useState<Array<{ name: string; format: string; description: string }>>([]);
  const [selectedFormat, setSelectedFormat] = useState('yaml');
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      listExporters()
        .then(res => setFormats(res.exporters))
        .catch(() => setFormats([
          { name: 'YAML', format: 'yaml', description: 'YAML format' },
          { name: 'SKOS', format: 'skos', description: 'SKOS RDF/XML' },
          { name: 'Dataplex', format: 'dataplex', description: 'Dataplex NDJSON' },
        ]));
      setError(null);
    }
  }, [open]);

  const handleExport = async () => {
    setExporting(true);
    setError(null);
    try {
      const blob = await exportGlossary(glossaryId, selectedFormat);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${glossaryId}.${selectedFormat === 'skos' ? 'rdf' : selectedFormat === 'dataplex' ? 'ndjson' : 'yaml'}`;
      a.click();
      URL.revokeObjectURL(url);
      onClose();
    } catch {
      setError('Export failed');
    } finally {
      setExporting(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm" onClick={onClose}>
      <div className="bg-[var(--bg-surface)] rounded-lg shadow-xl border border-[var(--border)] w-full max-w-sm mx-4" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--border)]">
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">Export Glossary</h3>
          <button onClick={onClose} className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]"><X size={14} /></button>
        </div>
        <div className="p-4 space-y-3">
          <div>
            <label className="block text-xs font-medium text-[var(--text-muted)] mb-1">Format</label>
            <select
              value={selectedFormat} onChange={e => setSelectedFormat(e.target.value)}
              className="w-full px-3 py-1.5 rounded border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] outline-none"
            >
              {formats.map(f => (
                <option key={f.format} value={f.format}>{f.name} — {f.description}</option>
              ))}
            </select>
          </div>
          {error && <div className="text-xs text-red-400">{error}</div>}
        </div>
        <div className="flex justify-end gap-2 px-4 py-3 border-t border-[var(--border)]">
          <button onClick={onClose} className="px-3 py-1.5 rounded text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-card)]">Cancel</button>
          <button onClick={handleExport} disabled={exporting}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded text-sm bg-blue-600 hover:bg-blue-700 text-white disabled:opacity-50">
            <Download size={14} />
            {exporting ? 'Exporting...' : 'Export'}
          </button>
        </div>
      </div>
    </div>
  );
}
