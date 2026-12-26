# Audit corrective sprint — 2026-12-26 (isolated)

Base: `729312f7e77490d41fd09adfa3661d64fa0a05e4` (PR #234 head). Local Linux workspace populated from pinned GitHub blobs; original file hashes matched. No use of production services, external models, new infrastructure, or paid API. No CI dispatch, merge, or deployment.

## Reproduction and verification

Before correction: four new regression tests executed; 28 failure assertions/subtests reproduced missing or invalid quota, masked unknown worker quota, relay without eligible live Ollama, and missing seed-time gate. Direct reproductions selected Codex with no quota and enqueued a child with no workers. Baseline suite: 42/43 initial run with a missing fixture in the partial file materialization; the failed mission opportunity test passed after fetching its exact pinned fixtures. The complete corrected suite passed 47/47 in 14.740s.

Commands:

```sh
python -m py_compile pmoa/jarvis_mcp.py pmoa/jarvis_context_routing.py pmoa/jarvis_relay_pilot.py pmoa/jarvis_local_worker.py
python -m unittest -v pmoa.test_jarvis_relay_pilot pmoa.tests.test_jarvis_mcp pmoa.tests.test_jarvis_local_worker
```

New regression tests:
- test_no_successor_without_current_eligible_telemetry
- test_unknown_or_invalid_metered_quota_fails_closed
- test_unknown_quota_on_other_worker_cannot_be_masked
- test_seed_and_claim_revalidate_provider

Also expanded stale heartbeat tests and made synthetic workers explicit in existing pure relay tests. The pilot remains local: repo_readonly -> Ollama or Ollama -> Ollama. No remote agent or incompatible command executor is substituted into the isolated pilot's second prompt. General routing requires valid measured quota unless the executor is explicitly known to be local and unmetered. Raw caller or worker telemetry is not independent proof of billing safety.

## Limitations / holds

The tests exercise loopback HTTP with fake executors (not a new live Lenovo or actual multi-provider run). Quota telemetry acquisition/age per provider, cross-provider CLI tool sandbox enforcement, checkpoint authentication and complete secret detection, real multi-instance GCS persistence and rollback remain separate review items; character savings are not measured token savings. The pilot must not be activated in production or merged by implication. No production approval.

## Tested file SHA-256

- routing: c0a1a36f651b604567f5eb2c86e9bd57d40965694169116583d2804d42e0a3c8
- relay: ee87d7e0bfa7e122d3e9f1122b14ad248ad94e825bd87ee880eb424945a39c08
- MCP: d525771ac09753bc8261a119ce3b7725893c754346fb467bce40c3f2fa4e7373
- tests: 8d80c549796d6535b6e1a8fcd6e8a42f662a99b4b592f24dd96ec8626bce48d4
