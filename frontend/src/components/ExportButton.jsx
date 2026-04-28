import React, { useState } from 'react';
import { downloadCsv, downloadPdf } from '../services/api';

/**
 * ExportButton triggers a file download (CSV or PDF) for a given dataset.
 *
 * Props:
 *   datasetId  {string}           - The dataset identifier
 *   algorithm  {string}           - Correction algorithm (default: 'reweighing')
 *   type       {'csv' | 'pdf'}    - Which download to trigger
 */
export default function ExportButton({ datasetId, algorithm = 'reweighing', type }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const isCsv = type === 'csv';
  const label = isCsv ? 'Download CSV' : 'Download PDF';
  const filename = isCsv
    ? `corrected_${datasetId}.csv`
    : `report_${datasetId}.pdf`;

  async function handleClick() {
    setLoading(true);
    setError(null);

    try {
      const response = isCsv
        ? await downloadCsv(datasetId, algorithm)
        : await downloadPdf(datasetId);

      const blob = response.data;
      const url = URL.createObjectURL(blob);

      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError('Download failed. Please try again.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="inline-flex flex-col items-start gap-1">
      <button
        onClick={handleClick}
        disabled={loading}
        className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg font-medium text-sm transition-colors
          ${isCsv
            ? 'bg-green-600 hover:bg-green-700 text-white'
            : 'bg-blue-600 hover:bg-blue-700 text-white'}
          disabled:opacity-50 disabled:cursor-not-allowed`}
      >
        {loading ? (
          <>
            <svg
              className="animate-spin h-4 w-4"
              xmlns="http://www.w3.org/2000/svg"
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
                d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z"
              />
            </svg>
            Downloading…
          </>
        ) : (
          <>
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="h-4 w-4"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={2}
              aria-hidden="true"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M4 16v2a2 2 0 002 2h12a2 2 0 002-2v-2M7 10l5 5 5-5M12 15V3"
              />
            </svg>
            {label}
          </>
        )}
      </button>

      {error && (
        <p className="text-red-500 text-xs mt-1" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
