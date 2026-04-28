// Task 18.5 — FileUpload client-side CSV validation
// Validates: Requirements 1.2

import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import FileUpload from './FileUpload';

function makeFile(name, type = 'text/plain') {
  return new File(['data'], name, { type });
}

describe('FileUpload client-side validation', () => {
  test('shows error message for a non-CSV file', () => {
    render(<FileUpload onFileSelect={() => {}} />);

    const input = document.querySelector('input[type="file"]');
    fireEvent.change(input, {
      target: { files: [makeFile('report.pdf', 'application/pdf')] },
    });

    expect(screen.getByRole('alert')).toHaveTextContent(/only csv files are supported/i);
  });

  test('shows error for .txt file', () => {
    render(<FileUpload onFileSelect={() => {}} />);

    const input = document.querySelector('input[type="file"]');
    fireEvent.change(input, {
      target: { files: [makeFile('data.txt', 'text/plain')] },
    });

    expect(screen.getByRole('alert')).toHaveTextContent(/only csv files are supported/i);
  });

  test('does not show validation error for a valid .csv file', () => {
    render(<FileUpload onFileSelect={() => {}} />);

    const input = document.querySelector('input[type="file"]');
    fireEvent.change(input, {
      target: { files: [makeFile('dataset.csv', 'text/csv')] },
    });

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  test('calls onFileSelect with the file when CSV is selected', () => {
    const onFileSelect = jest.fn();
    render(<FileUpload onFileSelect={onFileSelect} />);

    const file = makeFile('dataset.csv', 'text/csv');
    const input = document.querySelector('input[type="file"]');
    fireEvent.change(input, { target: { files: [file] } });

    expect(onFileSelect).toHaveBeenCalledWith(file);
  });

  test('does not call onFileSelect for non-CSV files', () => {
    const onFileSelect = jest.fn();
    render(<FileUpload onFileSelect={onFileSelect} />);

    const input = document.querySelector('input[type="file"]');
    fireEvent.change(input, {
      target: { files: [makeFile('report.pdf', 'application/pdf')] },
    });

    expect(onFileSelect).not.toHaveBeenCalled();
  });
});
