# Vendored Nemotron assistant

Source repository: `NITHISH2988/nemotron-browser-lab`
Source: `main` @ `144eeb86bb44b70ee072833def354a6e2a1f9dab`
Tree identity: identical to `d295f7d1517ec1315e987491e9556273fb7e8ec0` (the PR #4 head that was squash-merged)

This directory is a snapshot of the embeddable assistant, providers, worker,
ORT runtime, storage tiering, and MiniLM RAG modules.

License: MIT, copyright 2026 Nithish Sadineni. See `LICENSE` in this directory.

Integration-only change: `src/rag/ingest.ts` rejects PDF uploads because the
TraceForge dashboard ships markdown runbooks and does not bundle `pdfjs-dist`.
