import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import RoleHeatmap from '../../components/benchmarks/RoleHeatmap.tsx';
import type { EvalRunDetail } from '../../api/types.ts';

describe('RoleHeatmap', () => {
  it('renders empty state when no data', () => {
    render(<RoleHeatmap runDetail={null} />);
    expect(screen.getByText(/No role breakdown data/)).toBeInTheDocument();
  });

  it('renders grid with roles and categories', () => {
    const detail: EvalRunDetail = {
      run_id: 'run1', eval_type: 'nl2sql', timestamp: '', git_commit: '', git_branch: '',
      total_runs: 6, questions: 1, roles: 2,
      success_rate: 0.5, clarification_rate: 0.25, error_rate: 0.25,
      validation_pass_rate: 0.5, table_match_rate: 0.5, avg_confidence: 0.5, avg_latency_ms: 1000,
      deltas: null,
      by_category: {},
      by_role: {},
      results: [
        { question_id: 'Q1', question_text: 'test', category: 'revenue', role: 'FINANCE',
          pipeline_status: 'SUCCESS', confidence: 0.8, total_time_ms: 100,
          concepts_extracted: [], ambiguities_detected: [], clarification_question: null,
          tables_selected: [], join_paths_found: 0, validation_pass: true, validation_errors: [],
          table_match: true, disambiguation_correct: true, error_message: null },
        { question_id: 'Q1', question_text: 'test', category: 'revenue', role: 'SALES',
          pipeline_status: 'ERROR', confidence: null, total_time_ms: 200,
          concepts_extracted: [], ambiguities_detected: [], clarification_question: null,
          tables_selected: [], join_paths_found: 0, validation_pass: false, validation_errors: [],
          table_match: false, disambiguation_correct: null, error_message: 'fail' },
      ],
    };

    render(<RoleHeatmap runDetail={detail} />);
    expect(screen.getByText('finance')).toBeInTheDocument();
    expect(screen.getByText('sales')).toBeInTheDocument();
    // 100% appears in both cell and avg column for FINANCE; 0% appears in both for SALES
    expect(screen.getAllByText('100%').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('0%').length).toBeGreaterThanOrEqual(1);
  });
});
