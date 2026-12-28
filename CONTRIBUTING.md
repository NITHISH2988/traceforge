# Contributing

1. Create a branch from `main`.
2. Install with `make install`.
3. Run `make lint`, `make typecheck`, and `make test` before opening a pull request.
4. Keep changes focused. Phase 2 features such as model comparison and cost estimation belong in later work.

## Local checks

```bash
make lint
make typecheck
make test
make demo
```

Commit messages should describe the change in plain language.

## Releases

Tags follow semver: `vMAJOR.MINOR.PATCH`. `0.x` releases may still change APIs. The first stable collector contract is planned as `v1.0.0` after the `/v1` ingest and query shapes have been used without breaking changes.

