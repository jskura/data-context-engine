import { Lightbulb } from 'lucide-react';

const STARTER_QUESTIONS = [
  'What tables contain customer data across Stripe and Salesforce?',
  'Show lineage for fct_mrr',
  'What is the difference between revenue, MRR, and ARR?',
  'What joins dim_customers to dim_accounts?',
  'What breaks if I change the plan_id column?',
  'How is customer health score calculated?',
];

interface OnboardingCardProps {
  onSelect: (question: string) => void;
}

export default function OnboardingCard({ onSelect }: OnboardingCardProps) {
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-card)] p-6">
      <div className="flex items-center gap-2 mb-4">
        <Lightbulb size={18} className="text-amber-400" />
        <h3 className="text-base font-semibold text-[var(--text-primary)]">
          Explore your data model
        </h3>
      </div>
      <p className="text-sm text-[var(--text-muted)] mb-4">
        Ask questions about schemas, lineage, relationships, definitions, and more.
      </p>
      <div className="flex flex-wrap gap-2">
        {STARTER_QUESTIONS.map(q => (
          <button
            key={q}
            onClick={() => onSelect(q)}
            className="px-3 py-1.5 rounded-full bg-[var(--bg-surface)] border border-[var(--border)] text-sm text-[var(--text-secondary)] hover:border-blue-500/50 hover:text-blue-400 transition-colors"
          >
            {q}
          </button>
        ))}
      </div>
    </div>
  );
}
