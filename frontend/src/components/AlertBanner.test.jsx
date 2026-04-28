// Task 18.3 — AlertBanner visibility and dismiss
// Validates: Requirements 4.3

import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import AlertBanner from './AlertBanner';

const flaggedMetric = {
  attribute: 'gender',
  disparate_impact_ratio: 0.6,
  flagged: true,
};

const unflaggedMetric = {
  attribute: 'age',
  disparate_impact_ratio: 1.0,
  flagged: false,
};

describe('AlertBanner', () => {
  test('renders banner for a flagged attribute', () => {
    render(<AlertBanner metrics={[flaggedMetric]} />);
    expect(screen.getByText(/gender/i)).toBeInTheDocument();
  });

  test('does not render banner when no attributes are flagged', () => {
    const { container } = render(<AlertBanner metrics={[unflaggedMetric]} />);
    expect(container.firstChild).toBeNull();
  });

  test('does not render banner for empty metrics', () => {
    const { container } = render(<AlertBanner metrics={[]} />);
    expect(container.firstChild).toBeNull();
  });

  test('dismiss button removes the banner for that attribute', () => {
    render(<AlertBanner metrics={[flaggedMetric]} />);
    expect(screen.getByText(/gender/i)).toBeInTheDocument();

    const dismissBtn = screen.getByRole('button', { name: /dismiss alert for gender/i });
    fireEvent.click(dismissBtn);

    expect(screen.queryByText(/gender/i)).not.toBeInTheDocument();
  });

  test('dismissing one banner does not affect others', () => {
    const secondFlagged = {
      attribute: 'race',
      disparate_impact_ratio: 0.5,
      flagged: true,
    };
    render(<AlertBanner metrics={[flaggedMetric, secondFlagged]} />);

    const dismissBtn = screen.getByRole('button', { name: /dismiss alert for gender/i });
    fireEvent.click(dismissBtn);

    expect(screen.queryByText(/gender/i)).not.toBeInTheDocument();
    expect(screen.getByText(/race/i)).toBeInTheDocument();
  });
});
