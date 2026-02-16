import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import KPICard from '../../components/benchmarks/KPICard.tsx';

describe('KPICard', () => {
  it('renders label and value', () => {
    render(<KPICard label="Success Rate" value="72.3%" delta={null} />);
    expect(screen.getByText('Success Rate')).toBeInTheDocument();
    expect(screen.getByText('72.3%')).toBeInTheDocument();
  });

  it('shows positive delta in green', () => {
    render(<KPICard label="Success Rate" value="72.3%" delta={0.031} />);
    const delta = screen.getByText(/\+0\.03/);
    expect(delta.closest('div')).toHaveClass('text-emerald-500');
  });

  it('shows negative delta in red', () => {
    render(<KPICard label="Success Rate" value="69.2%" delta={-0.031} />);
    const delta = screen.getByText(/-0\.03/);
    expect(delta.closest('div')).toHaveClass('text-red-500');
  });

  it('inverts delta color for latency', () => {
    render(<KPICard label="Avg Latency" value="2100ms" delta={-300} invertDelta />);
    // Negative latency delta = improvement = green
    const delta = screen.getByText(/300/);
    expect(delta.closest('div')).toHaveClass('text-emerald-500');
  });

  it('renders no delta when null', () => {
    render(<KPICard label="Last Run" value="2h ago" delta={null} />);
    expect(screen.queryByText(/\+/)).not.toBeInTheDocument();
  });
});
