# API and SQL checks

- Record API requests and SQL queries as terminal clips, one per case, such as with VHS. Without a recorder, keep the sanitized shell transcript.
- Follow [video.md](video.md) for recording, pace, and framing.
- With VHS, pretty-print responses, wait for the shell prompt rather than an output marker, and quote paths that start with `_`.
- Choose the environment, tenant, actor, and target records explicitly; do not default to a personal or production host.
- Load curl credentials from a protected header or config file (`-H @file` or `-K file`). Disable shell tracing and verbose HTTP output.
- Show each full request or query and its full output, with timestamp and status. Do not truncate or summarize them.
  Filter sensitive output before it reaches the recorded terminal.
- Check the expected result and stored state. HTTP 200 or exit 0 alone is not a pass; an expected 4xx denial may pass.
  Neither is a run of 0 tests, or a missing log line when the log window missed the request.
- Use database-enforced read-only access for SQL checks; keep setup writes separate.
  Show before/after values and check data that should stay unchanged.
- After a timeout, read the affected record before retrying a write; the first attempt may have succeeded.
- State whether you checked the schema or ran the application, and whether the database was fresh or upgraded with existing data.
