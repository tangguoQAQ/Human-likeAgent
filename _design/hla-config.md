# HLA Bun Configuration

`hla.config.json` is an optional Bun-only file at the repository root. It overrides the hardcoded defaults below and contains no Python or model settings. Fields without defaults must be provided.

## Fields and Defaults

- **`pipeName`** — default `hla-local-decision-model`.
  - Named pipe used by `HlaDecisionModelClient`.
  - Full pipe path is `\\.\pipe\<pipeName>`; the prefix is not part of the value.
  - The external Python service must expose the same pipe.
- **`casesPath`** — default `_design/laya/cases.json`.
  - Path to the case set used by the test layer.
  - Not read by `HlaDecisionModelClient`.
  - Relative paths resolve from the repository root.
- **`clientResponseTimeoutMs`** — default `12000`.
  - Timeout in milliseconds for connection setup and each response wait.
  - Must be a positive integer.
- **`logHistoryLimit`** — default `10`.
  - Maximum number of archived logs kept in `logs/`.
  - Must be a positive integer.
  - Oldest archives beyond the limit are deleted.

## Resolution

- **Config values override defaults.**
- **Fields with defaults** are optional: a missing file or missing field uses the hardcoded default.
- **Fields without defaults** are required: a missing file or missing field fails initialization with a readable error and requires `hla.config.json`.
- Current Bun fields all have defaults, so `hla.config.json` is optional today.
- Invalid JSON, wrong types or values, or unknown fields fail initialization.
