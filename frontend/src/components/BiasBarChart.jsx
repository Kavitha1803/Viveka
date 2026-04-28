import React from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
} from 'recharts';

/**
 * BiasBarChart displays grouped bars for DIR, SPD, and EOD per protected attribute.
 *
 * @param {Object[]} metrics - Array of AttributeMetrics objects:
 *   { attribute, disparate_impact_ratio, statistical_parity_difference,
 *     equal_opportunity_difference, flagged, warning }
 */
function BiasBarChart({ metrics = [] }) {
  // Filter out attributes with null metrics (those with warnings)
  const data = metrics
    .filter((m) => !m.warning)
    .map((m) => ({
      attribute: m.attribute,
      DIR: m.disparate_impact_ratio,
      SPD: m.statistical_parity_difference,
      EOD: m.equal_opportunity_difference,
    }));

  if (data.length === 0) {
    return (
      <div className="flex items-center justify-center h-48 text-gray-400 text-sm">
        No metric data available to display.
      </div>
    );
  }

  return (
    <div className="w-full h-80">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          margin={{ top: 16, right: 24, left: 0, bottom: 8 }}
        >
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="attribute" tick={{ fontSize: 12 }} />
          <YAxis tick={{ fontSize: 12 }} />
          <Tooltip />
          <Legend />
          <ReferenceLine y={0} stroke="#6b7280" strokeDasharray="4 4" />
          <Bar dataKey="DIR" name="DIR" fill="#3b82f6" />
          <Bar dataKey="SPD" name="SPD" fill="#8b5cf6" />
          <Bar dataKey="EOD" name="EOD" fill="#f97316" />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export default BiasBarChart;
