import axios from 'axios';

const api = axios.create({
  baseURL: process.env.REACT_APP_API_URL || 'http://localhost:8000',
});

/**
 * Upload a CSV dataset file.
 * @param {File} file
 */
export function uploadDataset(file) {
  const formData = new FormData();
  formData.append('file', file);
  return api.post('/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
}

/**
 * Analyze a dataset for bias.
 * @param {{ dataset_id: string, protected_attributes: string[], label_column: string, domain: string }} req
 */
export function analyzeDataset(req) {
  return api.post('/analyze', req);
}

/**
 * Generate plain-language bias explanations.
 * @param {{ dataset_id: string, metrics: object[], domain: string }} req
 */
export function explainBias(req) {
  return api.post('/explain', req);
}

/**
 * Apply bias correction algorithm.
 * @param {{ dataset_id: string, algorithm: string, protected_attributes: string[], label_column: string }} req
 */
export function correctBias(req) {
  return api.post('/correct', req);
}

/**
 * Download the corrected dataset as a CSV blob.
 * @param {string} datasetId
 * @param {string} [algorithm='reweighing']
 */
export function downloadCsv(datasetId, algorithm = 'reweighing') {
  return api.get(`/report/csv/${datasetId}`, {
    params: { algorithm },
    responseType: 'blob',
  });
}

/**
 * Download the bias report as a PDF blob.
 * @param {string} datasetId
 */
export function downloadPdf(datasetId) {
  return api.get(`/report/pdf/${datasetId}`, {
    responseType: 'blob',
  });
}

/**
 * Delete a session and all associated data.
 * @param {string} datasetId
 */
export function deleteSession(datasetId) {
  return api.delete(`/session/${datasetId}`);
}

export default api;
