// Task 18.6 — API service URL and payload verification
// Validates: Requirements 1.1, 3.1, 5.1, 6.2, 8.1, 8.3

import axios from 'axios';
import {
  uploadDataset,
  analyzeDataset,
  explainBias,
  correctBias,
  downloadCsv,
  downloadPdf,
  deleteSession,
} from './api';

// jest.mock is hoisted, so we cannot reference variables declared above it.
// Instead we store the mock instance on the axios.create mock itself.
jest.mock('axios', () => {
  const instance = {
    post: jest.fn(),
    get: jest.fn(),
    delete: jest.fn(),
  };
  return { create: jest.fn(() => instance) };
});

// Retrieve the shared instance that api.js received at import time
const axiosInstance = axios.create();

beforeEach(() => {
  axiosInstance.post.mockResolvedValue({ data: {} });
  axiosInstance.get.mockResolvedValue({ data: {} });
  axiosInstance.delete.mockResolvedValue({ data: {} });
  jest.clearAllMocks();
  // Restore resolved values after clearAllMocks
  axiosInstance.post.mockResolvedValue({ data: {} });
  axiosInstance.get.mockResolvedValue({ data: {} });
  axiosInstance.delete.mockResolvedValue({ data: {} });
});

describe('uploadDataset', () => {
  test('POSTs to /upload with multipart/form-data', async () => {
    const file = new File(['a,b\n1,2'], 'data.csv', { type: 'text/csv' });
    await uploadDataset(file);

    expect(axiosInstance.post).toHaveBeenCalledWith(
      '/upload',
      expect.any(FormData),
      expect.objectContaining({
        headers: { 'Content-Type': 'multipart/form-data' },
      })
    );
  });
});

describe('analyzeDataset', () => {
  test('POSTs to /analyze with the request payload', async () => {
    const req = {
      dataset_id: 'abc123',
      protected_attributes: ['gender'],
      label_column: 'outcome',
      domain: 'hiring',
    };
    await analyzeDataset(req);

    expect(axiosInstance.post).toHaveBeenCalledWith('/analyze', req);
  });
});

describe('explainBias', () => {
  test('POSTs to /explain with the request payload', async () => {
    const req = { dataset_id: 'abc123', metrics: [], domain: 'hiring' };
    await explainBias(req);

    expect(axiosInstance.post).toHaveBeenCalledWith('/explain', req);
  });
});

describe('correctBias', () => {
  test('POSTs to /correct with the request payload', async () => {
    const req = {
      dataset_id: 'abc123',
      algorithm: 'reweighing',
      protected_attributes: ['gender'],
      label_column: 'outcome',
    };
    await correctBias(req);

    expect(axiosInstance.post).toHaveBeenCalledWith('/correct', req);
  });
});

describe('downloadCsv', () => {
  test('GETs /report/csv/:datasetId with algorithm param and blob responseType', async () => {
    await downloadCsv('abc123', 'reweighing');

    expect(axiosInstance.get).toHaveBeenCalledWith('/report/csv/abc123', {
      params: { algorithm: 'reweighing' },
      responseType: 'blob',
    });
  });

  test('uses default algorithm "reweighing" when not specified', async () => {
    await downloadCsv('abc123');

    expect(axiosInstance.get).toHaveBeenCalledWith('/report/csv/abc123', {
      params: { algorithm: 'reweighing' },
      responseType: 'blob',
    });
  });
});

describe('downloadPdf', () => {
  test('GETs /report/pdf/:datasetId with blob responseType', async () => {
    await downloadPdf('abc123');

    expect(axiosInstance.get).toHaveBeenCalledWith('/report/pdf/abc123', {
      responseType: 'blob',
    });
  });
});

describe('deleteSession', () => {
  test('DELETEs /session/:datasetId', async () => {
    await deleteSession('abc123');

    expect(axiosInstance.delete).toHaveBeenCalledWith('/session/abc123');
  });
});
