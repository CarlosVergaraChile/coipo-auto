# Issue 237 — deterministic verification

Base: `744631175c3dcbb903b8062887f75aa220bd3ecd` (main). Tested on Python 3.12 with pinned files retrieved from that commit, including offline opportunity fixtures. No live provider call or production change.

Command:

```sh
python -m unittest pmoa.tests.test_agent_catalog pmoa.tests.test_jarvis_local_worker pmoa.tests.test_jarvis_mcp pmoa.tests.test_jarvis_server pmoa.tests.test_perplexity_cli
```

Result: **45 tests run; OK** (38 existing and 7 new). The initial subset without the offline opportunity fixtures had one unrelated failure; after retrieving fixtures, the complete run passed. The new suite mocks subprocess and validates explicit dispatch, opt-in, expiry, stdin and flags, no API keys, successful answer/usage parsing, failure/timeout behavior, no automatic lease retry, deduplication and single outstanding task.

Audit: candidate passes local deterministic tests. Production gateway and worker have not changed; the installed Windows CLI, actual billing eligibility, device policy, schema refresh and live result transport through the new route remain unverified. Review and explicit deployment approval are required. Hashes cover proposed source, test and documentation files.
