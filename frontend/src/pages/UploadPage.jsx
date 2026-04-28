import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import FileUpload from "../components/FileUpload";
import { uploadDataset, analyzeDataset } from "../services/api";
import { useViveka } from "../App";

const DOMAIN_OPTIONS = [
  { label: "Hiring", value: "hiring" },
  { label: "Lending", value: "lending" },
  { label: "Healthcare", value: "healthcare" },
  { label: "Public Services", value: "public_services" },
];

export default function UploadPage() {
  const navigate = useNavigate();
  const { setDatasetId, setMetrics, setDomain, setColumns, setLabelColumn: setLabelColumnCtx } = useViveka();

  // Upload state
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState(null);

  // Post-upload state
  const [uploadResult, setUploadResult] = useState(null); // { dataset_id, columns: [{name, dtype}] }

  // Form state
  const [protectedAttributes, setProtectedAttributes] = useState([]);
  const [labelColumn, setLabelColumn] = useState("");
  const [domain, setDomainLocal] = useState("hiring");

  // Analyze state
  const [analyzing, setAnalyzing] = useState(false);
  const [analyzeError, setAnalyzeError] = useState(null);
  const [validationError, setValidationError] = useState(null);

  async function handleFileSelect(file) {
    setUploading(true);
    setUploadError(null);
    setUploadResult(null);
    setProtectedAttributes([]);
    setLabelColumn("");
    setUploadProgress(0);

    try {
      const res = await uploadDataset(file);
      const data = res.data;
      setUploadResult(data);
      setColumns(data.columns || []);
      // Default label column to first column
      if (data.columns && data.columns.length > 0) {
        setLabelColumn(data.columns[0].name);
      }
    } catch (err) {
      const msg =
        err?.response?.data?.detail ||
        err?.response?.data?.error ||
        "Upload failed. Please try again.";
      setUploadError(msg);
    } finally {
      setUploading(false);
      setUploadProgress(100);
    }
  }

  function toggleProtectedAttribute(colName) {
    setProtectedAttributes((prev) =>
      prev.includes(colName)
        ? prev.filter((c) => c !== colName)
        : [...prev, colName]
    );
    setValidationError(null);
  }

  async function handleSubmit(e) {
    e.preventDefault();

    if (protectedAttributes.length === 0) {
      setValidationError("Please select at least one protected attribute.");
      return;
    }

    setAnalyzing(true);
    setAnalyzeError(null);

    try {
      const res = await analyzeDataset({
        dataset_id: uploadResult.dataset_id,
        protected_attributes: protectedAttributes,
        label_column: labelColumn,
        domain,
      });

      setMetrics(res.data);
      setDatasetId(uploadResult.dataset_id);
      setDomain(domain);
      setLabelColumnCtx(labelColumn);
      navigate("/dashboard");
    } catch (err) {
      console.error("Analyze error:", err?.response?.status, err?.response?.data);
      const msg =
        err?.response?.data?.detail ||
        err?.response?.data?.error ||
        (err?.response?.status ? `Server error ${err.response.status}: ${JSON.stringify(err.response.data)}` : null) ||
        err?.message ||
        "Analysis failed. Please try again.";
      setAnalyzeError(msg);
    } finally {
      setAnalyzing(false);
    }
  }

  const columns = uploadResult?.columns || [];

  return (
    <main className="min-h-screen bg-gray-50 flex flex-col items-center py-12 px-4">
      <div className="w-full max-w-2xl">
        <h1 className="text-3xl font-bold text-gray-900 mb-2">Upload Dataset</h1>
        <p className="text-gray-500 mb-8">
          Upload a CSV file to begin bias analysis.
        </p>

        {/* File upload */}
        <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 mb-6">
          <FileUpload
            onFileSelect={handleFileSelect}
            uploading={uploading}
            progress={uploadProgress}
            error={uploadError}
          />
        </div>

        {/* Column configuration — shown after successful upload */}
        {uploadResult && (
          <form onSubmit={handleSubmit}>
            {/* Column list with dtypes */}
            <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 mb-6">
              <h2 className="text-lg font-semibold text-gray-800 mb-4">
                Detected Columns
              </h2>
              <div className="divide-y divide-gray-100">
                {columns.map((col) => (
                  <div
                    key={col.name}
                    className="flex items-center justify-between py-2"
                  >
                    <span className="text-sm font-medium text-gray-700">
                      {col.name}
                    </span>
                    <span className="text-xs text-gray-400 bg-gray-100 rounded px-2 py-0.5">
                      {col.dtype}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Protected attributes */}
            <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 mb-6">
              <h2 className="text-lg font-semibold text-gray-800 mb-1">
                Protected Attributes
              </h2>
              <p className="text-sm text-gray-500 mb-4">
                Select all columns that represent protected characteristics.
              </p>
              <div className="space-y-2">
                {columns.map((col) => (
                  <label
                    key={col.name}
                    className="flex items-center gap-3 cursor-pointer"
                  >
                    <input
                      type="checkbox"
                      className="w-4 h-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
                      checked={protectedAttributes.includes(col.name)}
                      onChange={() => toggleProtectedAttribute(col.name)}
                    />
                    <span className="text-sm text-gray-700">{col.name}</span>
                  </label>
                ))}
              </div>
              {validationError && (
                <p role="alert" className="mt-3 text-sm text-red-600">
                  {validationError}
                </p>
              )}
            </div>

            {/* Target label column */}
            <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 mb-6">
              <h2 className="text-lg font-semibold text-gray-800 mb-1">
                Target Label Column
              </h2>
              <p className="text-sm text-gray-500 mb-4">
                Select the outcome or decision column. It must have exactly 2 unique values (e.g. 0/1, Yes/No, hired/rejected).
              </p>
              <select
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-blue-500"
                value={labelColumn}
                onChange={(e) => setLabelColumn(e.target.value)}
              >
                {columns.map((col) => (
                  <option key={col.name} value={col.name}>
                    {col.name}
                  </option>
                ))}
              </select>
              <p className="mt-2 text-xs text-amber-600">
                ⚠ Do not select ID columns or columns with many unique values — only binary outcome columns are valid.
              </p>
            </div>

            {/* Domain context */}
            <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 mb-6">
              <h2 className="text-lg font-semibold text-gray-800 mb-1">
                Domain Context
              </h2>
              <p className="text-sm text-gray-500 mb-4">
                Select the domain to tailor bias explanations.
              </p>
              <select
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-blue-500"
                value={domain}
                onChange={(e) => setDomainLocal(e.target.value)}
              >
                {DOMAIN_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            {/* Analyze error */}
            {analyzeError && (
              <div role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                <span className="font-semibold">Error: </span>{analyzeError}
              </div>
            )}

            {/* Submit */}
            <button
              type="submit"
              disabled={analyzing}
              className="w-full bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white font-semibold rounded-xl py-3 transition-colors duration-150 flex items-center justify-center gap-2"
            >
              {analyzing ? (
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
                  Analyzing…
                </>
              ) : (
                "Analyze for Bias"
              )}
            </button>
          </form>
        )}
      </div>
    </main>
  );
}
