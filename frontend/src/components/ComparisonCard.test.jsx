// Task 18.4 — ComparisonCard color indicators for improved/worsened metrics
// Validates: Requirements 7.3, 7.4

import React from 'react';
import { render, screen } from '@testing-library/react';
import ComparisonCard from './ComparisonCard';

const makeDelta = (dirDelta = null, spdDelta = null, eodDelta = null) => ({
  attribute: 'gender',
  disparate_impact_ratio_delta: dirDelta,
  statistical_parity_difference_delta: spdDelta,
  equal_opportunity_difference_delta: eodDelta,
});

describe('ComparisonCard DIR color indicator', () => {
  test('shows green (text-green-600) when corrected DIR moves closer to [0.8, 1.25]', () => {
    // original DIR = 0.5 (outside range), corrected DIR = 0.85 (inside range)
    const original = { disparate_impact_ratio: 0.5, statistical_parity_difference: 0.1, equal_opportunity_difference: 0.1 };
    const corrected = { disparate_impact_ratio: 0.85, statistical_parity_difference: 0.05, equal_opportunity_difference: 0.05 };
    const delta = makeDelta(-10.0, -5.0, -5.0);

    render(<ComparisonCard attribute="gender" original={original} corrected={corrected} delta={delta} />);

    // The DIR delta span should have the green class
    const dirDeltaSpan = screen.getByText('-10.00%');
    expect(dirDeltaSpan).toHaveClass('text-green-600');
  });

  test('shows red (text-red-500) when corrected DIR moves further from [0.8, 1.25]', () => {
    // original DIR = 0.85 (inside range), corrected DIR = 0.5 (outside range — worsened)
    // Use distinct delta values so each metric row has a unique text
    const original = { disparate_impact_ratio: 0.85, statistical_parity_difference: 0.1, equal_opportunity_difference: 0.1 };
    const corrected = { disparate_impact_ratio: 0.5, statistical_parity_difference: 0.15, equal_opportunity_difference: 0.15 };
    const delta = makeDelta(+7.0, +3.0, +2.0);

    render(<ComparisonCard attribute="gender" original={original} corrected={corrected} delta={delta} />);

    const dirDeltaSpan = screen.getByText('+7.00%');
    expect(dirDeltaSpan).toHaveClass('text-red-500');
  });
});

describe('ComparisonCard SPD/EOD color indicator', () => {
  test('shows green (text-green-600) for SPD when corrected value is closer to 0', () => {
    const original = { disparate_impact_ratio: 0.9, statistical_parity_difference: 0.3, equal_opportunity_difference: 0.1 };
    const corrected = { disparate_impact_ratio: 0.95, statistical_parity_difference: 0.05, equal_opportunity_difference: 0.1 };
    const delta = makeDelta(null, -25.0, null);

    render(<ComparisonCard attribute="gender" original={original} corrected={corrected} delta={delta} />);

    const spdDeltaSpan = screen.getByText('-25.00%');
    expect(spdDeltaSpan).toHaveClass('text-green-600');
  });

  test('shows red (text-red-500) for SPD when corrected value moves away from 0', () => {
    const original = { disparate_impact_ratio: 0.9, statistical_parity_difference: 0.1, equal_opportunity_difference: 0.1 };
    const corrected = { disparate_impact_ratio: 0.9, statistical_parity_difference: 0.4, equal_opportunity_difference: 0.1 };
    const delta = makeDelta(null, +30.0, null);

    render(<ComparisonCard attribute="gender" original={original} corrected={corrected} delta={delta} />);

    const spdDeltaSpan = screen.getByText('+30.00%');
    expect(spdDeltaSpan).toHaveClass('text-red-500');
  });
});
