import React from 'react';

/**
 * Returns whether a DIR value is within the fair range [0.8, 1.25].
 */
function dirInFairRange(dir) {
  return dir != null && dir >= 0.8 && dir <= 1.25;
}

/**
 * Determines the color class for a DIR delta.
 * Green if the corrected DIR is closer to [0.8, 1.25] than the original.
 * Red otherwise (moved away or unchanged).
 */
function dirDeltaColor(originalDir, correctedDir) {
  if (originalDir == null || correctedDir == null) return 'text-gray-400';

  const distFromRange = (v) => {
    if (v >= 0.8 && v <= 1.25) return 0;
    if (v < 0.8) return 0.8 - v;
    return v - 1.25;
  };

  const origDist = distFromRange(originalDir);
  const corrDist = distFromRange(correctedDir);

  if (corrDist < origDist) return 'text-green-600';
  return 'text-red-500';
}

/**
 * Determines the color class for SPD or EOD delta.
 * Green if the corrected value is closer to 0 than the original.
 * Red otherwise.
 */
function zeroCenteredDeltaColor(originalVal, correctedVal) {
  if (originalVal == null || correctedVal == null) return 'text-gray-400';
  if (Math.abs(correctedVal) < Math.abs(originalVal)) return 'text-green-600';
  return 'text-red-500';
}

/**
 * Formats a numeric metric value, returning "N/A" for null/undefined.
 */
function fmt(value) {
  if (value == null) return 'N/A';
  return value.toFixed(3);
}

/**
 * Formats a delta value with a leading + or - sign, or "N/A".
 */
function fmtDelta(delta) {
  if (delta == null) return 'N/A';
  const sign = delta > 0 ? '+' : '';
  return `${sign}${delta.toFixed(2)}%`;
}

/**
 * A single metric row showing before, after, and delta values.
 */
function MetricRow({ label, originalVal, correctedVal, deltaVal, deltaColorClass }) {
  return (
    <div className="grid grid-cols-3 gap-2 py-2 border-b border-gray-100 last:border-0 items-center">
      <span className="text-xs text-gray-500 font-medium">{label}</span>
      <div className="text-center">
        <span className="text-sm font-semibold text-gray-700">{fmt(originalVal)}</span>
      </div>
      <div className="text-center">
        <span className="text-sm font-semibold text-gray-700">{fmt(correctedVal)}</span>
        {deltaVal != null && (
          <span className={`block text-xs font-medium mt-0.5 ${deltaColorClass}`}>
            {fmtDelta(deltaVal)}
          </span>
        )}
        {deltaVal == null && (
          <span className="block text-xs text-gray-400 mt-0.5">N/A</span>
        )}
      </div>
    </div>
  );
}

/**
 * ComparisonCard displays a side-by-side before/after comparison of bias metrics
 * for a single protected attribute.
 *
 * @param {string} attribute - The protected attribute name
 * @param {Object} original - AttributeMetrics (before correction)
 * @param {Object} corrected - AttributeMetrics (after correction)
 * @param {Object} delta - MetricDelta:
 *   { attribute, disparate_impact_ratio_delta, statistical_parity_difference_delta,
 *     equal_opportunity_difference_delta }
 */
function ComparisonCard({ attribute, original, corrected, delta }) {
  const origDir = original?.disparate_impact_ratio ?? null;
  const corrDir = corrected?.disparate_impact_ratio ?? null;
  const origSpd = original?.statistical_parity_difference ?? null;
  const corrSpd = corrected?.statistical_parity_difference ?? null;
  const origEod = original?.equal_opportunity_difference ?? null;
  const corrEod = corrected?.equal_opportunity_difference ?? null;

  const dirDelta = delta?.disparate_impact_ratio_delta ?? null;
  const spdDelta = delta?.statistical_parity_difference_delta ?? null;
  const eodDelta = delta?.equal_opportunity_difference_delta ?? null;

  const isFair = dirInFairRange(corrDir);

  return (
    <article
      className="rounded-lg border bg-white shadow-sm overflow-hidden"
      aria-label={`Metric comparison for ${attribute}`}
    >
      {/* Header */}
      <div className="px-5 py-3 bg-gray-50 border-b border-gray-200 flex items-center justify-between">
        <h2 className="text-base font-semibold text-gray-800 capitalize">{attribute}</h2>
        {corrDir != null && (
          <span
            className={`text-xs font-medium px-2 py-0.5 rounded-full ${
              isFair
                ? 'bg-green-100 text-green-700'
                : 'bg-red-100 text-red-600'
            }`}
          >
            {isFair ? 'Fair' : 'Bias Detected'}
          </span>
        )}
      </div>

      {/* Column headers */}
      <div className="grid grid-cols-3 gap-2 px-5 pt-3 pb-1">
        <span className="text-xs text-gray-400 font-medium">Metric</span>
        <span className="text-xs text-gray-500 font-semibold text-center">Before</span>
        <span className="text-xs text-gray-500 font-semibold text-center">After</span>
      </div>

      {/* Metric rows */}
      <div className="px-5 pb-4">
        <MetricRow
          label="DIR"
          originalVal={origDir}
          correctedVal={corrDir}
          deltaVal={dirDelta}
          deltaColorClass={dirDeltaColor(origDir, corrDir)}
        />
        <MetricRow
          label="SPD"
          originalVal={origSpd}
          correctedVal={corrSpd}
          deltaVal={spdDelta}
          deltaColorClass={zeroCenteredDeltaColor(origSpd, corrSpd)}
        />
        <MetricRow
          label="EOD"
          originalVal={origEod}
          correctedVal={corrEod}
          deltaVal={eodDelta}
          deltaColorClass={zeroCenteredDeltaColor(origEod, corrEod)}
        />
      </div>
    </article>
  );
}

export default ComparisonCard;
