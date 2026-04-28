# Viveka — AI-Powered Bias Detection and Correction

Viveka is a platform for detecting and correcting bias in structured ML datasets (CSV format). It targets high-stakes domains — hiring, lending, healthcare, and public services — and serves both technical users (data scientists, ML engineers) and non-technical stakeholders (HR teams, compliance officers, NGO decision makers).

## Workflow

1. Upload a CSV dataset
2. Select protected attributes and target label column
3. Choose domain context
4. Run bias analysis (metrics computed via AIF360)
5. View plain-language explanations (generated via Gemini API)
6. Apply bias correction (Reweighing or Disparate Impact Remover)
7. Compare before/after metrics
8. Export corrected dataset and PDF report

## Running the Backend

```bash
cd viveka/backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`. Interactive docs at `http://localhost:8000/docs`.

## Running the Frontend

```bash
cd viveka/frontend
npm install
npm start
```

The React app will be available at `http://localhost:3000`.

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GEMINI_API_KEY` | Yes | — | Google Gemini API key for generating plain-language bias explanations. Read from server environment only — never exposed to the browser or returned in any API response. |
| `TEMP_DIR` | No | `/tmp/viveka_sessions` | Directory for session-scoped temporary files. |

Copy `viveka/backend/.env.example` to `viveka/backend/.env` and fill in your values for local development.

## Temporary File Storage

Session data (uploaded CSVs, corrected CSVs, cached metrics, and explanations) is stored under `{TEMP_DIR}/{dataset_id}/`. These files are **ephemeral** — they are not persisted across server restarts and are automatically cleaned up when the server process exits. Sessions can also be explicitly deleted via `DELETE /session/{dataset_id}`.

## Running Backend Tests

```bash
cd viveka/backend
pytest tests/
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/upload` | Upload a CSV dataset |
| POST | `/analyze` | Compute bias metrics |
| POST | `/explain` | Generate plain-language explanations |
| POST | `/correct` | Apply bias correction algorithm |
| GET | `/report/csv/{id}` | Download corrected CSV |
| GET | `/report/pdf/{id}` | Download PDF bias report |
| DELETE | `/session/{id}` | Delete session data |
