# Security

TraceForge is a local tracing and eval tool. Do not expose the collector to the public internet without setting `TRACEFORGE_API_KEY`.

## Reporting

Email the repository owner with a description of the issue, the affected version, and a reproduction. Do not open a public issue for an unfixed vulnerability.

## Defaults

- Span inputs and outputs are redacted for common secrets and PII before export.
- The collector rejects payloads larger than 1 MB and traces with more than 500 spans.
- API-key auth is enforced when `TRACEFORGE_API_KEY` is set.
- The container image runs as a non-root user.

## Out of scope

This repository does not ship hosted credentials. Demo runs use a local mock LLM.

## CodeQL

CI runs CodeQL analysis. Uploading alerts to GitHub code scanning is disabled until code scanning is enabled on this private repository.

