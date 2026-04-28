import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useViveka } from "../App";
import BiasExplanationCard from "../components/BiasExplanationCard";
import { explainBias } from "../services/api";

export default function ExplanationPage() {
  const navigate = useNavigate();
  const { metrics, explanations, setExplanations, datasetId, domain } =
    useViveka();

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (explanations !== null) return;
    if (!metrics || !datasetId) return;

    async function fetchExplanations() {
      setLoading(true);
      setError(null);
      try {
        const res = await explainBias({
          dataset_id: datasetId,
          metrics: metrics.metrics,
          domain,
        });
        setExplanations(res.data);
      } catch (err) {
        const msg =
          err?.response?.data?.detail ||
          err?.response?.data?.error ||
          "Failed to load explanations. Please try again.";
        setError(msg);
      } finally {
        setLoading(false);
      }
    }

    fetchExplanations();
  }, [explanations, metrics, datasetId, domain, setExplanations]);

  if (loading) {
    return (
      <main className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="flex flex-col items-center gap-4 text-gray-500">
          <svg
            className="animate-spin w-10 h-10 text-blue-500"
            fill="none"
            viewBox="0 0 24 24"
            aria-label="Loading explanations"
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
          <p className="text-sm font-medium">Generating explanations…</p>
        </div>
      </main>
    );
  }

  if (error) {
    return (
      <main className="min-h-screen bg-gray-50 flex items-center justify-center px-4">
        <div className="max-w-md w-full bg-white rounded-2xl shadow-sm border border-red-200 p-8 text-center space-y-4">
          <p className="text-red-600 font-medium">{error}</p>
          <button
            type="button"
            onClick={() => navigate("/dashboard")}
            className="text-sm text-blue-600 hover:underline"
          >
            Back to Dashboard
          </button>
        </div>
      </main>
    );
  }

  // Build a lookup map from attribute name → metrics entry
  const metricsMap = {};
  if (metrics?.metrics) {
    for (const m of metrics.metrics) {
      metricsMap[m.attribute] = m;
    }
  }

  // Only render cards for attributes with non-null metrics (no warning)
  const cards =
    explanations?.explanations?.filter((exp) => {
      const m = metricsMap[exp.attribute];
      return m && !m.warning;
    }) ?? [];

  return (
    <main className="min-h-screen bg-gray-50 py-10 px-4">
      <div className="max-w-3xl mx-auto space-y-8">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-gray-900">
              Bias Explanations
            </h1>
            <p className="text-gray-500 mt-1 text-sm capitalize">
              Domain: {domain?.replace("_", " ")}
            </p>
          </div>
          <button
            type="button"
            onClick={() => navigate("/dashboard")}
            className="text-sm font-medium text-gray-600 hover:text-gray-900 bg-white border border-gray-300 rounded-xl px-4 py-2 transition-colors duration-150 hover:bg-gray-50"
          >
            ← Back to Dashboard
          </button>
        </div>

        {cards.length === 0 ? (
          <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-8 text-center text-gray-500 text-sm">
            No explanations available.
          </div>
        ) : (
          <div className="space-y-6">
            {cards.map((exp) => (
              <BiasExplanationCard
                key={exp.attribute}
                explanation={exp}
                metrics={metricsMap[exp.attribute]}
              />
            ))}
          </div>
        )}
      </div>
    </main>
  );
}
