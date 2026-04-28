import React, {
  createContext,
  useContext,
  useState,
  lazy,
  Suspense,
} from "react";
import { BrowserRouter, Routes, Route } from "react-router-dom";

const Navbar = lazy(() => import("./components/Navbar"));
const UploadPage = lazy(() => import("./pages/UploadPage"));
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const ExplanationPage = lazy(() => import("./pages/ExplanationPage"));
const ComparisonPage = lazy(() => import("./pages/ComparisonPage"));

const VivekaContext = createContext(null);

export function useViveka() {
  return useContext(VivekaContext);
}

export default function App() {
  const [datasetId, setDatasetId] = useState(null);
  const [columns, setColumns] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [explanations, setExplanations] = useState(null);
  const [correctedMetrics, setCorrectedMetrics] = useState(null);
  const [algorithm, setAlgorithm] = useState("reweighing");
  const [domain, setDomain] = useState("hiring");
  const [labelColumn, setLabelColumn] = useState(null);

  const value = {
    datasetId,
    setDatasetId,
    columns,
    setColumns,
    metrics,
    setMetrics,
    explanations,
    setExplanations,
    correctedMetrics,
    setCorrectedMetrics,
    algorithm,
    setAlgorithm,
    domain,
    setDomain,
    labelColumn,
    setLabelColumn,
  };

  return (
    <VivekaContext.Provider value={value}>
      <BrowserRouter>
        <Suspense fallback={<div>Loading...</div>}>
          <Navbar />
          <Routes>
            <Route path="/" element={<UploadPage />} />
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/explain" element={<ExplanationPage />} />
            <Route path="/compare" element={<ComparisonPage />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </VivekaContext.Provider>
  );
}
