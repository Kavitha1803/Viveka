import React from 'react';

/**
 * BiasExplanationCard displays a plain-language explanation for a single protected attribute.
 *
 * @param {Object} explanation - ExplanationResult:
 *   { attribute, explanation, disadvantaged_group, real_world_impact, is_fallback }
 * @param {Object} metrics - AttributeMetrics:
 *   { attribute, disparate_impact_ratio, statistical_parity_difference,
 *     equal_opportunity_difference, flagged, warning }
 */
function BiasExplanationCard({ explanation, metrics }) {
  if (!explanation) return null;

  const {
    attribute,
    explanation: explanationText,
    disadvantaged_group,
    real_world_impact,
    is_fallback,
  } = explanation;

  const dir = metrics?.disparate_impact_ratio;
  const spd = metrics?.statistical_parity_difference;
  const eod = metrics?.equal_opportunity_difference;
  const flagged = metrics?.flagged;
  const warning = metrics?.warning;

  function formatMetric(value) {
    if (value == null) return '—';
    return value.toFixed(3);
  }

  function fairnessScoreColor(dir) {
    if (dir == null) return 'text-gray-500';
    if (dir >= 0.8 && dir <= 1.25) return 'text-green-600';
    if (dir >= 0.6 || dir <= 1.5) return 'text-amber-600';
    return 'text-red-600';
  }

  return (
    <article
      className={`rounded-lg border bg-white shadow-sm overflow-hidden ${
        flagged ? 'border-amber-300' : 'border-gray-200'
      }`}
      aria-label={`Bias explanation for ${attribute}`}
    >
      {/* Card header */}
      <div
        className={`px-5 py-4 flex items-center justify-between ${
          flagged ? 'bg-amber-50' : 'bg-gray-50'
        }`}
      >
        <h2 className="text-base font-semibold text-gray-800 capitalize">
          {attribute}
        </h2>
        {flagged && (
          <span className="text-xs font-medium text-amber-700 bg-amber-100 px-2 py-0.5 rounded-full">
            Bias Detected
          </span>
        )}
      </div>

      <div className="px-5 py-4 space-y-4">
        {/* Metrics row */}
        {warning ? (
          <p className="text-sm text-amber-600 bg-amber-50 rounded px-3 py-2">
            ⚠ {warning}
          </p>
        ) : (
          <div className="grid grid-cols-3 gap-3 text-center">
            <div className="rounded-md bg-gray-50 px-3 py-2">
              <p className="text-xs text-gray-500 mb-0.5">Fairness Score</p>
              <p className={`text-sm font-semibold ${fairnessScoreColor(dir)}`}>
                {formatMetric(dir)}
              </p>
            </div>
            <div className="rounded-md bg-gray-50 px-3 py-2">
              <p className="text-xs text-gray-500 mb-0.5">Outcome Gap</p>
              <p className="text-sm font-semibold text-gray-700">
                {formatMetric(spd)}
              </p>
            </div>
            <div className="rounded-md bg-gray-50 px-3 py-2">
              <p className="text-xs text-gray-500 mb-0.5">Opportunity Gap</p>
              <p className="text-sm font-semibold text-gray-700">
                {formatMetric(eod)}
              </p>
            </div>
          </div>
        )}

        {/* Disadvantaged group */}
        {disadvantaged_group && (
          <div>
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">
              Most Affected Group
            </p>
            <p className="text-sm text-gray-800">{disadvantaged_group}</p>
          </div>
        )}

        {/* Plain-language explanation */}
        {explanationText && (
          <div>
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">
              What This Means
            </p>
            <p className="text-sm text-gray-700 leading-relaxed">
              {explanationText}
            </p>
          </div>
        )}

        {/* Real-world impact */}
        {real_world_impact && (
          <div>
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">
              Real-World Impact
            </p>
            <p className="text-sm text-gray-700 leading-relaxed">
              {real_world_impact}
            </p>
          </div>
        )}

        {/* Fallback note */}
        {is_fallback && (
          <p className="text-xs text-gray-400 italic border-t border-gray-100 pt-3">
            Generated from template (AI service unavailable)
          </p>
        )}
      </div>
    </article>
  );
}

export default BiasExplanationCard;
