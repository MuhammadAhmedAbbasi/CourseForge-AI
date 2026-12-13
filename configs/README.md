# Configuration boundary

Runtime configuration is environment-based; see root `.env.example`.
Backend settings live in `backend/app/core/config.py`. Vite reads root `.env` and
exposes only `VITE_` variables to the browser. Never prefix a secret with `VITE_`.

Future versioned policy and model-provider profiles belong here, without credentials.
No model provider or orchestration profile is active in CF-001.
