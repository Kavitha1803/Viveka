import React, { useState } from 'react';

/**
 * AlertBanner displays a dismissible warning banner for each flagged protected attribute.
 *
 * @param {Object[]} metrics - Array of AttributeMetrics objects:
 *   { attribute, disparate_impact_ratio, flagged, ... }
 */
function AlertBanner({ metrics = [] }) {
  const flagged = metrics.filter((m) => m.flagged);
  const [dismissed, setDismissed] = useState([]);

  if (flagged.length === 0) return null;

  const visible = flagged.filter((m) => !dismissed.includes(m.attribute));

  if (visible.length === 0) return null;

  function getTriggeredMetric(dir) {
    if (dir < 0.8) return `DIR ${dir.toFixed(3)} is below the 0.8 threshold`;
    if (dir > 1.25) return `DIR ${dir.toFixed(3)} exceeds the 1.25 threshold`;
    return `DIR ${dir.toFixed(3)}`;
  }

  return (
    <div className="space-y-2">
      {visible.map((m) => (
        <div
          key={m.attribute}
          className="flex items-start justify-between gap-3 rounded-md border border-amber-200 bg-amber-50 px-4 py-3"
        >
          <div className="text-sm text-amber-600">
            <span className="font-semibold">{m.attribute}</span>
            {' — '}
            {getTriggeredMetric(m.disparate_impact_ratio)}
          </div>
          <button
            type="button"
            aria-label={`Dismiss alert for ${m.attribute}`}
            onClick={() => setDismissed((prev) => [...prev, m.attribute])}
            className="shrink-0 text-amber-600 hover:text-amber-800 focus:outline-none"
          >
            ✕
          </button>
        </div>
      ))}
    </div>
  );
}

export default AlertBanner;
