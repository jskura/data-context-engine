import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import QuestionsTable from '../../components/benchmarks/QuestionsTable.tsx';
import type { EvalResultItem } from '../../api/types.ts';

const mockResults: EvalResultItem[] = [
  {
    question_id: 'Q1.1',
    question_text: 'What was our revenue last quarter?',
    category: 'revenue_disambiguation',
    role: 'FINANCE',
    pipeline_status: 'SUCCESS',
    confidence: 0.85,
    total_time_ms: 1200,
    concepts_extracted: ['revenue', 'last quarter'],
    ambiguities_detected: ['revenue'],
    clarification_question: null,
    tables_selected: ['fct_revenue_recognition'],
    join_paths_found: 2,
    validation_pass: true,
    validation_errors: [],
    table_match: true,
    disambiguation_correct: true,
    error_message: null,
  },
  {
    question_id: 'Q1.1',
    question_text: 'What was our revenue last quarter?',
    category: 'revenue_disambiguation',
    role: 'EXECUTIVE',
    pipeline_status: 'ERROR',
    confidence: null,
    total_time_ms: 3500,
    concepts_extracted: ['revenue'],
    ambiguities_detected: ['revenue'],
    clarification_question: null,
    tables_selected: [],
    join_paths_found: 0,
    validation_pass: null,
    validation_errors: [],
    table_match: false,
    disambiguation_correct: null,
    error_message: 'No tables found for traverse',
  },
  {
    question_id: 'Q2.1',
    question_text: 'How many active customers do we have?',
    category: 'customer_metrics',
    role: 'SALES',
    pipeline_status: 'CLARIFICATION_NEEDED',
    confidence: 0.42,
    total_time_ms: 800,
    concepts_extracted: ['active customers', 'count'],
    ambiguities_detected: ['active'],
    clarification_question: 'What does "active" mean?',
    tables_selected: ['dim_customers'],
    join_paths_found: 1,
    validation_pass: null,
    validation_errors: [],
    table_match: true,
    disambiguation_correct: null,
    error_message: null,
  },
];

describe('QuestionsTable', () => {
  it('renders loading skeleton when loading=true', () => {
    render(
      <QuestionsTable
        results={[]}
        evalType="nl2sql"
        loading={true}
        onQuestionClick={vi.fn()}
      />
    );
    // Should show pulse skeletons
    const skeletons = document.querySelectorAll('.animate-pulse');
    expect(skeletons.length).toBeGreaterThan(0);
  });

  it('renders empty state when results=[]', () => {
    render(
      <QuestionsTable
        results={[]}
        evalType="nl2sql"
        loading={false}
        onQuestionClick={vi.fn()}
      />
    );
    expect(screen.getByText('No results found. Run an evaluation first.')).toBeInTheDocument();
  });

  it('groups results by question_id correctly', () => {
    render(
      <QuestionsTable
        results={mockResults}
        evalType="nl2sql"
        loading={false}
        onQuestionClick={vi.fn()}
      />
    );
    // Should show 2 question groups (Q1.1 and Q2.1)
    expect(screen.getByText('Q1.1')).toBeInTheDocument();
    expect(screen.getByText('Q2.1')).toBeInTheDocument();
    expect(screen.getByText('2 of 2 questions')).toBeInTheDocument();
  });

  it('shows correct aggregate status (ERROR for Q1.1)', () => {
    render(
      <QuestionsTable
        results={mockResults}
        evalType="nl2sql"
        loading={false}
        onQuestionClick={vi.fn()}
      />
    );
    // Q1.1 has one SUCCESS and one ERROR - aggregate should be ERROR
    expect(screen.getByText('Error')).toBeInTheDocument();
    // Q2.1 has CLARIFICATION_NEEDED
    expect(screen.getByText('Clarification')).toBeInTheDocument();
  });

  it('shows question text', () => {
    render(
      <QuestionsTable
        results={mockResults}
        evalType="nl2sql"
        loading={false}
        onQuestionClick={vi.fn()}
      />
    );
    expect(screen.getByText('What was our revenue last quarter?')).toBeInTheDocument();
    expect(screen.getByText('How many active customers do we have?')).toBeInTheDocument();
  });

  it('calls onQuestionClick when question text is clicked', async () => {
    const user = userEvent.setup();
    const handleClick = vi.fn();
    render(
      <QuestionsTable
        results={mockResults}
        evalType="nl2sql"
        loading={false}
        onQuestionClick={handleClick}
      />
    );
    await user.click(screen.getByText('What was our revenue last quarter?'));
    expect(handleClick).toHaveBeenCalledWith('Q1.1');
  });

  it('expands/collapses row on click', async () => {
    const user = userEvent.setup();
    render(
      <QuestionsTable
        results={mockResults}
        evalType="nl2sql"
        loading={false}
        onQuestionClick={vi.fn()}
      />
    );

    // Click the Q1.1 row to expand
    const row = screen.getByText('Q1.1').closest('tr');
    expect(row).not.toBeNull();
    await user.click(row!);

    // Should show the RoleResultGrid with "Results by Role" text
    expect(screen.getByText('Results by Role')).toBeInTheDocument();
  });

  it('shows pass/total count', () => {
    render(
      <QuestionsTable
        results={mockResults}
        evalType="nl2sql"
        loading={false}
        onQuestionClick={vi.fn()}
      />
    );
    // Q1.1: 1 success out of 2
    // Q2.1: 0 success out of 1
    // The success counts should be rendered
    const successCounts = document.querySelectorAll('.text-emerald-400');
    expect(successCounts.length).toBeGreaterThan(0);
  });
});
