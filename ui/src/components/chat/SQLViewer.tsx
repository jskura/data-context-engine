import { useState } from 'react';
import { Copy, Check } from 'lucide-react';

interface Props {
  sql: string;
}

export default function SQLViewer({ sql }: Props) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(sql);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="relative group rounded-lg border border-[var(--border)] bg-gray-950 overflow-hidden">
      <div className="flex items-center justify-between px-3 py-1.5 bg-gray-900 border-b border-gray-800">
        <span className="text-[10px] uppercase tracking-wider text-gray-500 font-medium">SQL</span>
        <button
          onClick={handleCopy}
          className="flex items-center gap-1 text-xs text-gray-400 hover:text-white transition-colors"
        >
          {copied ? <Check size={12} /> : <Copy size={12} />}
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre className="p-3 text-sm text-green-400 overflow-x-auto font-mono leading-relaxed">
        <code>{sql}</code>
      </pre>
    </div>
  );
}
