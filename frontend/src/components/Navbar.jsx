import React from "react";
import { useLocation } from "react-router-dom";

const STEPS = [
  { label: "Upload", path: "/" },
  { label: "Analyze", path: "/dashboard" },
  { label: "Explain", path: "/explain" },
  { label: "Compare", path: "/compare" },
];

const PATH_TO_STEP = {
  "/": 1,
  "/dashboard": 2,
  "/explain": 3,
  "/compare": 4,
};

export default function Navbar() {
  const { pathname } = useLocation();
  const currentStep = PATH_TO_STEP[pathname] ?? 1;

  return (
    <nav className="flex items-center justify-between px-6 py-3 bg-white border-b border-gray-200 shadow-sm">
      {/* Branding */}
      <span className="text-xl font-bold text-indigo-600 tracking-tight">
        Viveka
      </span>

      {/* Step indicator */}
      <ol className="flex items-center gap-2">
        {STEPS.map((step, idx) => {
          const stepNum = idx + 1;
          const isCurrent = stepNum === currentStep;
          const isCompleted = stepNum < currentStep;
          const isFuture = stepNum > currentStep;

          return (
            <React.Fragment key={step.label}>
              {idx > 0 && (
                <li
                  className={`w-8 h-px ${
                    isCompleted ? "bg-indigo-400" : "bg-gray-300"
                  }`}
                  aria-hidden="true"
                />
              )}
              <li className="flex items-center gap-1.5">
                {/* Circle / checkmark */}
                <span
                  className={`flex items-center justify-center w-6 h-6 rounded-full text-xs font-semibold
                    ${isCurrent ? "bg-indigo-600 text-white" : ""}
                    ${isCompleted ? "bg-indigo-100 text-indigo-600" : ""}
                    ${isFuture ? "bg-gray-100 text-gray-400" : ""}
                  `}
                >
                  {isCompleted ? "✓" : stepNum}
                </span>

                {/* Label */}
                <span
                  className={`text-sm
                    ${isCurrent ? "font-bold text-indigo-600" : ""}
                    ${isCompleted ? "text-indigo-500" : ""}
                    ${isFuture ? "text-gray-400" : ""}
                  `}
                >
                  {step.label}
                </span>
              </li>
            </React.Fragment>
          );
        })}
      </ol>
    </nav>
  );
}
