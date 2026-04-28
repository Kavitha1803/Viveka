// Task 18.1 — GaugeChart color rendering
// Validates: Requirements 4.1

import React from 'react';
import { render, screen } from '@testing-library/react';

// Mock recharts so RadialBarChart renders nothing in jsdom
jest.mock('recharts', () => ({
  RadialBarChart: ({ children }) => <div>{children}</div>,
  RadialBar: () => null,
  PolarAngleAxis: () => null,
}));

import GaugeChart from './GaugeChart';

describe('GaugeChart color by severity score', () => {
  test('score >= 0.8 renders green (#22c55e)', () => {
    render(<GaugeChart score={0.85} />);
    const span = screen.getByText('85%');
    expect(span).toHaveStyle({ color: '#22c55e' });
  });

  test('score exactly 0.8 renders green (#22c55e)', () => {
    render(<GaugeChart score={0.8} />);
    const span = screen.getByText('80%');
    expect(span).toHaveStyle({ color: '#22c55e' });
  });

  test('score 0.6–0.8 (exclusive) renders yellow (#eab308)', () => {
    render(<GaugeChart score={0.7} />);
    const span = screen.getByText('70%');
    expect(span).toHaveStyle({ color: '#eab308' });
  });

  test('score exactly 0.6 renders yellow (#eab308)', () => {
    render(<GaugeChart score={0.6} />);
    const span = screen.getByText('60%');
    expect(span).toHaveStyle({ color: '#eab308' });
  });

  test('score < 0.6 renders red (#ef4444)', () => {
    render(<GaugeChart score={0.4} />);
    const span = screen.getByText('40%');
    expect(span).toHaveStyle({ color: '#ef4444' });
  });

  test('score 0 renders red (#ef4444)', () => {
    render(<GaugeChart score={0} />);
    const span = screen.getByText('0%');
    expect(span).toHaveStyle({ color: '#ef4444' });
  });
});
