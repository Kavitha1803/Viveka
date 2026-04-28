import React from "react";
import { useNavigate } from "react-router-dom";
import { useViveka } from "../App";
import ComparisonCard from "../components/ComparisonCard";
import ExportButton from "../components/ExportButton";

export default function ComparisonPage() {
  const navigate = useNavigate();
  const { correctedMetrics, datasetId, algorithm } = useViveka();

  if (!correctedMetrics) {
    return (
      <main className="min-h-screen bg-gray-50 flex items-center justify-center px-4">
        <div className="text-center space-y-4">
          <p className="text-gray-600 text-base">
            No correction data available. Please run bias correction first.
          </p>
          <button
            type="button"
            onClick={() => navigate("/dashboard")}
            className="bg-blue-600 hover:bg-blue-700 text-white font-semibold rounded-xl px-6 py-2.5 transition-colors duration-150"
          >
            Back to Dashboard
          </button>
        </div>
      </main>
    );
  }

  const { original_metrics, corrected_metrics, metric_deltas, algorithm_applied } =
    correctedMetrics;

  // Build lookup maps keyed by attribute name
  const originalByAttr = Object.fromEntries(
    (original_metrics ?? []).map((m) => [m.attribute, m])
  );
  const correctedByAttr = Object.fromEntries(
    (corrected_metrics ?? []).map((m) => [m.attribute, m])
  );
  const deltaByAttr = Object.fromEntries(
    (metric_deltas ?? []).map((d) => [d.attribute, d])
  );

  // Derive the full attribute list from original_metrics
  const attributes = (original_metrics ?? []).map((m) => m.attribute);

  return (
    <main className="min-h-screen bg-gray-50 py-10 px-4">
      <div className="max-w-3xl mx-auto space-y-8">
        {/* Page header */}
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Bias Correction Results</h1>
          {algorithm_applied && (
            <p className="text-gray-500 mt-1 text-sm">
              Algorithm applied:{" "}
              <span className="font-medium text-gray-700 capitalize">
                {algorithm_applied.replace(/_/g, " ")}
              </span>
            </p>
          )}
        </div>

        {/* Comparison cards */}
        <section className="space-y-4" aria-label="Metric comparisons by attribute">
          {attributes.map((attr) => (
            <ComparisonCard
              key={attr}
              attribute={attr}
              original={originalByAttr[attr]}
              corrected={correctedByAttr[attr]}
              delta={deltaByAttr[attr]}
            />
          ))}
        </section>

        {/* Export buttons */}
        <section className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-800 mb-4">Export Results</h2>
          <div className="flex flex-wrap gap-3">
            <ExportButton type="csv" datasetId={datasetId} algorithm={algorithm} />
            <ExportButton type="pdf" datasetId={datasetId} />
          </div>
        </section>

        {/* Back to Dashboard */}
        <div>
          <button
            type="button"
            onClick={() => navigate("/dashboard")}
            className="bg-white hover:bg-gray-50 border border-gray-300 text-gray-700 font-semibold rounded-xl px-6 py-2.5 transition-colors duration-150"
          >
            Back to Dashboard
          </button>
        </div>
      </div>
    </main>
  );
}
