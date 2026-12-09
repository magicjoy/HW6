# Development rules

- Follow `docs/plan.md`. Keep the first release small and usable.
- For behavior changes, write tests first, run them and verify the intended failure,
  commit `test: ...`, implement, run the suite, then commit `feat: ...` or `fix: ...`.
  Never squash these pairs or manufacture a TDD history afterwards.
- Tests must be offline. Inject network calls, dates and randomness. No real LLM calls in CI.
- Hard exclusions and meal history belong to deterministic Python logic. Validate every LLM result.
- Store no credentials in source, logs, fixtures or Docker images. `.env` is ignored.
- Use Asia/Seoul for meal dates. Recommendations are not records of meals eaten.
- Persist browser-isolated records and exclusions in SQLite on a Docker volume.
- Reject invalid input and enforce ownership on every data operation. Use CSRF protection.
- Before merging, request subagent reviews of correctness, security and deployment.
  Record verified findings in `docs/review.md`, then add a failing test before each accepted fix.
- CI tests gate Docker build and deployment. Health checks must verify the deployed commit.
- Do not claim actual LLM, Docker, GitHub or deployment checks passed unless executed.
