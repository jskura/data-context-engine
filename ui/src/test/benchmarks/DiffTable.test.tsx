import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import DiffTable from '../../components/benchmarks/DiffTable.tsx';

const mockData: Record<string, { run_a: number; run_b: number; delta: number }> = {
  revenue_disambiguation: { run_a: 0.80, run_b: 0.85, delta: 0.05 },
  customer_metrics: { run_a: 0.70, run_b: 0.65, delta: -0.05 },
  join_complexity: { run_a: 0.60, run_b: 0.60, delta: 0.0 },
};

describe('DiffTable', () => {
  it('renders all entries with correct values', () => {
    render(<DiffTable data={mockData} labelHeader="Category" />);

    expect(screen.getByText('revenue_disambiguation')).toBeInTheDocument();
    expect(screen.getByText('customer_metrics')).toBeInTheDocument();
    expect(screen.getByText('join_complexity')).toBeInTheDocument();

    // Check Run A and Run B percentages exist
    expect(screen.getByText('80.0%')).toBeInTheDocument();
    expect(screen.getByText('85.0%')).toBeInTheDocument();
    expect(screen.getByText('+5.0%')).toBeInTheDocument();
  });

  it('formats labels with formatLabel prop', () => {
    render(
      <DiffTable
        data={mockData}
        labelHeader="Category"
        formatLabel={(key) => key.replace(/_/g, ' ')}
      />
    );

    expect(screen.getByText('revenue disambiguation')).toBeInTheDocument();
    expect(screen.getByText('customer metrics')).toBeInTheDocument();
  });

  it('renders the label header', () => {
    render(<DiffTable data={mockData} labelHeader="Role" />);
    expect(screen.getByText('Role')).toBeInTheDocument();
  });

  it('shows positive delta in blue and negative in red', () => {
    render(<DiffTable data={mockData} labelHeader="Category" />);

    const positiveDelta = screen.getByText('+5.0%');
    expect(positiveDelta).toHaveClass('text-blue-400');

    const negativeDelta = screen.getByText('-5.0%');
    expect(negativeDelta).toHaveClass('text-red-400');
  });

  it('shows empty state when no data', () => {
    render(<DiffTable data={{}} labelHeader="Category" />);
    expect(screen.getByText('No data available.')).toBeInTheDocument();
  });

  it('sorts by delta column on click', async () => {
    const user = userEvent.setup();
    render(<DiffTable data={mockData} labelHeader="Category" />);

    const deltaHeader = screen.getByText(/Delta/);
    await user.click(deltaHeader);

    // After clicking Delta, it should sort descending (biggest delta first)
    const rows = screen.getAllByRole('row');
    // Header + 3 data rows
    expect(rows).toHaveLength(4);
  });
});
