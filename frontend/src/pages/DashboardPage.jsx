import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useViveka } from "../App";
import GaugeChart from "../components/GaugeChart";
import BiasBarChart from "../components/BiasBarChart";
import AlertBanner from "../components/AlertBanner";
import { correctBias } from "../services/api";

const ALGORITHM_OPTIONS = [
  { value: "reweighing", label: "Reweighing" },
  { value: "disparate_impact_remover", label: "Disparate Impact Remover" },
];

export default function DashboardPage() {
  const navigate = useNavigate();
  const {
    metrics,
    datasetId,
    domain,
    algorithm,
    setAlgorithm,
    setCorrectedMetrics,
    labelColumn,
  } = useViveka();

  const [correcting, setCorrecting] = useState(false);
  const [correctionError, setCorrectionError] = useState(null);

  // Show loading spinner while analysis is in progress (metrics not yet available)
  if (!metrics) {
    return (
      <main className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="flex flex-col items-center gap-4 text-gray-500">
          <svg
            className="animate-spin w-10 h-10 text-blue-500"
            fill="none"
            viewBox="0 0 24 24"
            aria-label="Loading analysis results"
          >
            <circle
              className="opacity-25"
              cx="12"
              cy="12"
              r="10"
              stroke="currentColor"
              strokeWidth="4"
            />
            <path
              className="opacity-75"
              fill="currentColor"
              d="M4 12a8 8 0 018-8v8H4z"
            />
          </svg>
          <p className="text-sm font-medium">Analysis in progress…</p>
        </div>
      </main>
    );
  }

  async function handleApplyCorrection() {
    setCorrecting(true);
    setCorrectionError(null);

    const protectedAttributes = metrics.metrics.map((m) => m.attribute);

    try {
      const res = await correctBias({
        dataset_id: datasetId,
        algorithm,
        protected_attributes: protectedAttributes,
        label_column: labelColumn || "label",
      });
      setCorrectedMetrics(res.data);
      navigate("/compare");
    } catch (err) {
      const msg =
        err?.response?.data?.detail ||
        err?.response?.data?.error ||
        "Correction failed. Please try again.";
      setCorrectionError(msg);
    } finally {
      setCorrecting(false);
    }
  }

  return (
    <main className="min-h-screen bg-gray-50 py-10 px-4">
      <div className="max-w-3xl mx-auto space-y-8">
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Bias Dashboard</h1>
          <p className="text-gray-500 mt-1 text-sm capitalize">
            Domain: {domain?.replace("_", " ")}
          </p>
        </div>

        {/* Overall severity gauge */}
        <section className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 flex flex-col items-center">
          <h2 className="text-lg font-semibold text-gray-800 mb-4">
            Overall Fairness Score
          </h2>
          <GaugeChart score={metrics.overall_severity_score} />
        </section>

        {/* Alert banners for flagged attributes */}
        <AlertBanner metrics={metrics.metrics} />

        {/* Per-attribute bias bar chart */}
        <section className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-800 mb-4">
            Bias Metrics by Attribute
          </h2>
          <BiasBarChart metrics={metrics.metrics} />
        </section>

        {/* Bias correction controls */}
        <section className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 space-y-4">
          <h2 className="text-lg font-semibold text-gray-800">
            Apply Bias Correction
          </h2>

          {/* Algorithm selector */}
          <fieldset>
            <legend className="text-sm font-medium text-gray-700 mb-2">
              Algorithm
            </legend>
            <div className="flex flex-col gap-2 sm:flex-row sm:gap-6">
              {ALGORITHM_OPTIONS.map((opt) => (
                <label
                  key={opt.value}
                  className="flex items-center gap-2 cursor-pointer"
                >
                  <input
                    type="radio"
                    name="algorithm"
                    value={opt.value}
                    checked={algorithm === opt.value}
                    onChange={() => setAlgorithm(opt.value)}
                    className="w-4 h-4 text-blue-600 border-gray-300 focus:ring-blue-500"
                  />
                  <span className="text-sm text-gray-700">{opt.label}</span>
                </label>
              ))}
            </div>
          </fieldset>

          {/* Error message */}
          {correctionError && (
            <p role="alert" className="text-sm text-red-600">
              {correctionError}
            </p>
          )}

          {/* Action buttons */}
          <div className="flex flex-col gap-3 sm:flex-row">
            <button
              type="button"
              onClick={handleApplyCorrection}
              disabled={correcting}
              className="flex-1 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white font-semibold rounded-xl py-3 transition-colors duration-150 flex items-center justify-center gap-2"
            >
              {correcting ? (
                <>
                  <svg
                    className="animate-spin w-4 h-4"
                    fill="none"
                    viewBox="0 0 24 24"
                    aria-hidden="true"
                  >
                    <circle
                      className="opacity-25"
                      cx="12"
                      cy="12"
                      r="10"
                      stroke="currentColor"
                      strokeWidth="4"
                    />
                    <path
                      className="opacity-75"
                      fill="currentColor"
                      d="M4 12a8 8 0 018-8v8H4z"
                    />
                  </svg>
                  Applying Correction…
                </>
              ) : (
                "Apply Correction"
              )}
            </button>

            <button
              type="button"
              onClick={() => navigate("/explain")}
              className="flex-1 bg-white hover:bg-gray-50 border border-gray-300 text-gray-700 font-semibold rounded-xl py-3 transition-colors duration-150"
            >
              View Explanations
            </button>
          </div>
        </section>
      </div>
    </main>
  );
}
