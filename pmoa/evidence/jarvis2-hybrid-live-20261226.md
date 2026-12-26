# Hybrid live-worker validation — 2026-12-26

Tested source commit: `2f380a3ffb4cb0bdc58de9bd7d2bfe61a3f629ad`.

The corrected relay was run in a local isolated Linux workspace using its actual gateway handlers and durable JSON store. A temporary connector bridge forwarded each claimed task to COIPO's existing Lenovo worker channel, returned actual task results and checked the remote result SHA-256 against the worker's canonical hash. The relay issued a single seed and automatically enqueued the successor. A fresh local gateway process loaded the durable state before the successor was claimed. No production code, deployment, new service, paid API, or external model quota was used. The real worker dispatch transport already existed.

| Step | Executor | Remote elapsed | Result SHA-256 |
|---|---|---:|---|
| 1 | repo_readonly | 0.692 s | `ac8b7655ac10858d27fbe8b2d9f6597983946fd4821313af678adf343183fc8f` |
| 2 | ollama:qwen2.5:1.5b | 10.387 s | `aa12fee39e4cfcb3ca8f923ab3e6c48f9476afb11a54e01d7fbd34258092128d` |

Steps executed on separate slots of the same Lenovo. Remote task IDs retained in the user's COIPO task ledger, not necessary to expose publicly.

Checks (9/9):
- exactly_two: PASS
- parent_completed: PASS
- child_completed: PASS
- exact_child_response: PASS
- checkpoint_link: PASS
- no_third: PASS
- minimal_tools: PASS
- rollover: PASS
- saved_chars: PASS

Both duplicate result submissions were rejected. Child session mode reported `manual_handoff`: live telemetry does not declare fresh-session capability. Compact prompt saved 197 characters; no claim of measured token savings.

**Scope**: The connector bridge ran inside this validation turn; it was not installed as a persistent service on the Lenovo. The relay used actual workers, but not a direct Lenovo checkout of the patched gateway. This is not evidence of independent AI-provider failover, multi-instance GCS persistence, or fully autonomous production operation. Production remains gated; no merge or deployment.
