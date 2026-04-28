// Task 18.2 — BiasBarChart bar count and warning filtering
// Validates: Requirements 4.2

import React from 'react';
import { render, screen } from '@testing-library/react';

// Mock recharts — jsdom cannot render SVG
jest.mock('recharts', () => ({
  BarChart: ({ children, data }) => (
    <div data-testid="bar-chart" data-count={data ? data.length : 0}>
      {children}
    </div>
  ),
  Bar: ({ dataKey }) => <div data-testid={`bar-${dataKey}`} />,
  XAxis: () => null,
  YAxis: () => null,
  CartesianGrid: () => null,
  Tooltip: () => null,
  Legend: () => null,
  ReferenceLine: () => null,
  ResponsiveContainer: ({ children }) => <div>{children}</div>,
}));

import BiasBarChart from './BiasBarChart';

const makeMetric = (attribute, overrides = {}) => ({
  attribute,
  disparate_impact_ratio: 0.9,
  statistical_parity_difference: 0.05,
  equal_opportunity_difference: 0.03,
  flagged: false,
  warning: null,
  ...overrides,
});

describe('BiasBarChart', () => {
  test('renders 3 bars (DIR, SPD, EOD) for a single attribute', () => {
    render(<BiasBarChart metrics={[makeMetric('gender')]} />);
    expect(screen.getByTestId('bar-DIR')).toBeInTheDocument();
    expect(screen.getByTestId('bar-SPD')).toBeInTheDocument();
    expect(screen.getByTestId('bar-EOD')).toBeInTheDocument();
  });

  test('passes correct data count for N attributes without warnings', () => {
    const metrics = [makeMetric('gender'), makeMetric('age'), makeMetric('race')];
    render(<BiasBarChart metrics={metrics} />);
    expect(screen.getByTestId('bar-chart')).toHaveAttribute('data-count', '3');
  });

  test('filters out attributes with a warning field set', () => {
    const metrics = [
      makeMetric('gender'),
      makeMetric('age', { warning: 'Insufficient sample size' }),
    ];
    render(<BiasBarChart metrics={metrics} />);
    // Only 1 attribute passes the filter
    expect(screen.getByTestId('bar-chart')).toHaveAttribute('data-count', '1');
  });

  test('shows empty state when all attributes have warnings', () => {
    const metrics = [
      makeMetric('gender', { warning: 'Insufficient sample size' }),
    ];
    render(<BiasBarChart metrics={metrics} />);
    expect(screen.getByText(/no metric data available/i)).toBeInTheDocument();
  });

  test('shows empty state for empty metrics array', () => {
    render(<BiasBarChart metrics={[]} />);
    expect(screen.getByText(/no metric data available/i)).toBeInTheDocument();
  });
});
