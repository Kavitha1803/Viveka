import React, { useRef, useState } from "react";

export default function FileUpload({ onFileSelect, uploading, progress, error }) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [validationError, setValidationError] = useState(null);
  const [selectedFilename, setSelectedFilename] = useState(null);

  function validateAndSelect(file) {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".csv")) {
      setValidationError("Only CSV files are supported.");
      setSelectedFilename(null);
      return;
    }
    setValidationError(null);
    setSelectedFilename(file.name);
    onFileSelect(file);
  }

  function handleDragOver(e) {
    e.preventDefault();
    setDragging(true);
  }

  function handleDragLeave(e) {
    e.preventDefault();
    setDragging(false);
  }

  function handleDrop(e) {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files[0];
    validateAndSelect(file);
  }

  function handleClick() {
    if (!uploading) inputRef.current.click();
  }

  function handleChange(e) {
    validateAndSelect(e.target.files[0]);
    // reset so same file can be re-selected
    e.target.value = "";
  }

  const borderClass = dragging
    ? "border-blue-500 bg-blue-50"
    : "border-gray-300 bg-white hover:border-blue-400";

  return (
    <div className="w-full">
      {/* Drop zone */}
      <div
        role="button"
        tabIndex={0}
        aria-label="Upload CSV file"
        onClick={handleClick}
        onKeyDown={(e) => e.key === "Enter" && handleClick()}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`flex flex-col items-center justify-center border-2 border-dashed rounded-xl p-10 cursor-pointer transition-colors duration-150 ${borderClass}`}
      >
        <svg
          className="w-10 h-10 text-gray-400 mb-3"
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
          aria-hidden="true"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={1.5}
            d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"
          />
        </svg>
        <p className="text-sm text-gray-600">
          <span className="font-medium text-blue-600">Click to browse</span> or drag and drop
        </p>
        <p className="text-xs text-gray-400 mt-1">CSV files only</p>
        {selectedFilename && !uploading && (
          <p className="mt-3 text-sm text-gray-700 font-medium truncate max-w-xs">
            {selectedFilename}
          </p>
        )}
      </div>

      {/* Hidden file input */}
      <input
        ref={inputRef}
        type="file"
        accept=".csv"
        className="hidden"
        onChange={handleChange}
        aria-hidden="true"
      />

      {/* Validation error */}
      {validationError && (
        <p role="alert" className="mt-2 text-sm text-red-600">
          {validationError}
        </p>
      )}

      {/* External error from parent */}
      {error && !validationError && (
        <p role="alert" className="mt-2 text-sm text-red-600">
          {error}
        </p>
      )}

      {/* Progress bar */}
      {uploading && (
        <div className="mt-4">
          <div className="flex justify-between text-xs text-gray-500 mb-1">
            <span>Uploading {selectedFilename}…</span>
            <span>{progress ?? 0}%</span>
          </div>
          <div className="w-full bg-gray-200 rounded-full h-2">
            <div
              className="bg-blue-500 h-2 rounded-full transition-all duration-200"
              style={{ width: `${progress ?? 0}%` }}
              role="progressbar"
              aria-valuenow={progress ?? 0}
              aria-valuemin={0}
              aria-valuemax={100}
            />
          </div>
        </div>
      )}
    </div>
  );
}
