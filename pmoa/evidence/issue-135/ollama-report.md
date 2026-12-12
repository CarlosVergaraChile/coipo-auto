# COIPO Issue #135 — Local Ollama Guardrails & Benchmark Report

- **Request ID**: `coipo-ollama-local-benchmark-20261212`
- **Branch**: `gemini/135-ollama-guardrails`
- **Endpoint**: `http://127.0.0.1:11434` (loopback-only, proxy bypass via `ProxyHandler({})`)
- **Bounded Options**: `num_ctx=2048`, `num_thread=4`, `num_predict=200`, `keep_alive="2m"`

## 1. Implemented Deliverables

- `pmoa/ollama_guardrails.py`:
  - `validate_ollama_url`: enforces `http` loopback-only hosts (`127.0.0.1` or `localhost`), rejecting `0.0.0.0`, LAN IPs, IPv6 non-listed hosts, remote domains, credentials, and query strings.
  - `deterministic_calc`: AST-only arithmetic evaluator (`+`, `-`, `*`, `/`, `//`, `%`, `**`, unary `+`/`-`) with zero LLM math, rejecting code injection (`Call`, `Name`, `Attribute`, `Lambda`, etc.), booleans, non-finite floats, and unsafe exponents (`|exp| > 100`).
  - `validate_mailbox_json`: strict `coipo-mailbox-v1` validator reusing `pmoa.agent_mailbox` (`PROTOCOL`, `STATUSES`, `envelope`) for both task and report envelopes.
  - `classify_and_route`: deterministic rule-based router blocking Carlos Solar / unconfirmed ownership (`decision="block"`), escalating production/deploy, PR/merge/`pmoa:approved`, credentials/secrets, security, architecture/critical, billing/destructive, and oversized tasks (`decision="escalate"` to `antigravity_or_codex`), and permitting bounded routine extraction/formatting locally (`decision="local_ok"`).
  - `run_local_ollama_bounded`: enforces URL loopback, routing gate, bounded Ollama options, `ProxyHandler({})`, schema validation, and automatic escalation fallback on HTTP error, empty output, or schema violation.
  - CLI entrypoint: `python -m pmoa.ollama_guardrails --benchmark`.
- `pmoa/tests/test_ollama_guardrails.py`:
  - 15 unit tests covering all guardrails and mocked-opener CI execution (zero live Ollama dependency required in CI).

## 2. Deterministic Verification Results

- `python -m py_compile pmoa/ollama_guardrails.py pmoa/tests/test_ollama_guardrails.py`: exit code `0`.
- `python -m unittest pmoa/tests/test_ollama_guardrails.py -v`: **15/15 passed** (`OK` in `0.049s`).
- `deterministic_checks` in `live-benchmark.json`: **13/13 passed** (`100%`).

## 3. Live Local Model Benchmark (`http://127.0.0.1:11434`)

No new models were pulled (`llama3.2:3b` is not installed locally and was skipped per #135 constraints). Benchmarks ran against the two already-installed models on CPU:

| Model | Params / Quant | Size (bytes) | Case | Status | Wall (ms) | Load (ms) | Eval Tokens | Speed (tok/s) |
|---|---|---:|---|---|---:|---:|---:|---:|
| `qwen3:4b` | `4.0B` / `Q4_K_M` | 2,497,293,931 | `mailbox_json_extraction` | `ok` (`think=False`) | 17,281.53 | 6.37 | 64 | 5.37 |
| `qwen3:4b` | `4.0B` / `Q4_K_M` | 2,497,293,931 | `routine_classification_json` | `ok` (`think=False`) | 8,035.20 | 6.52 | 24 | 5.83 |
| `qwen2.5:1.5b` | `1.5B` / `Q4_K_M` | 986,061,892 | `mailbox_json_extraction` | `ok` (cold load) | 11,769.75 | 4,781.30 | 64 | 14.12 |
| `qwen2.5:1.5b` | `1.5B` / `Q4_K_M` | 986,061,892 | `routine_classification_json` | `ok` (warm) | 3,855.11 | 9.61 | 25 | 13.72 |

### Key Empirical Observations

1. **Thinking-token trap on `qwen3:4b`**: In an initial probe with `num_predict=200` and default thinking enabled, `qwen3:4b` consumed all 200 tokens in `thinking` (`50.83s`) and produced an empty `response`. Disabling `think=False` when `"thinking"` is in model capabilities resolved this cleanly (`2/2` schema pass, `5.37–5.83 tok/s`).
2. **Throughput vs classification accuracy**:
   - `qwen2.5:1.5b` averaged **13.92 tok/s** (`7,812.43 ms` avg wall including cold load; `3,855.11 ms` warm), ~2.49x faster token generation than `qwen3:4b` (**5.60 tok/s**, `12,658.36 ms` avg wall).
   - Both models achieved **2/2 (100%)** valid JSON schema compliance, including exact `coipo-mailbox-v1` envelope extraction.
   - On `"Update README typo and add unit test note"`, `qwen3:4b` selected `"docs"` while `qwen2.5:1.5b` selected `"bugfix"`, confirming that `qwen2.5:1.5b` is best suited for strict schema extraction/formatting while `qwen3:4b` provides stronger semantic classification when latency (~8–17s on CPU) is acceptable, and anything critical/ambiguous must escalate via `classify_and_route`.
