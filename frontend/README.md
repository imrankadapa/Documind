# DocuMind React/Vite frontend

This folder contains the Vite + React JSX frontend based on the supplied
Document Q&A design. It uses the real FastAPI endpoints:

- `GET /health`
- `POST /documents/upload`
- `GET /llm`

Upload supports PDF, DOCX, TXT, PNG, JPG, and JPEG files. Scanned PDF pages
and images are processed with local Tesseract OCR by the shared FastAPI
backend.

Run it with:

```powershell
Set-Location .\frontend
npm install
Copy-Item .env.example .env
npm run dev
```

The chat starts empty. Documents and answers come from the running backend;
the example conversation from the visual reference is not hardcoded.
Citations include the returned source filename, page/chunk details when
available, and an expandable source passage.

Set `VITE_API_BASE_URL` in `.env` if FastAPI is not running at
`http://127.0.0.1:8000`. Build a static production bundle with `npm run build`.
