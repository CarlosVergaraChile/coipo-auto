# Perplexity Computer CLI: temporary opt-in pilot

Scope: existing JARVIS worker relay, not the Search API/Sonar backend. No new infrastructure, listener, dependencies or credentials.

- Disabled unless the worker process has `JARVIS_PERPLEXITY_CLI_ENABLED=1`, the documented Windows executable exists under `%LOCALAPPDATA%\perplexity\cli\current`, and UTC time precedes 2027-01-03 07:59 (04:59 Santiago).
- Explicit MCP `agent=perplexity_cli`, never AUTO or Telegram; ordinary business/ops only. One outstanding task at a time, prompt digest dedupe even after completion, no lease requeue. Do not submit an altered prompt to retry an uncertain run without reviewing its session.
- Starts a new Cloud session: no local working directory or attachments, no project/memory, no GPU, no automatic asset download, fail on approvals. A dedicated temporary folder is used for the CLI process. Prompts must use public/synthetic information only. Cloud mode and prompt constraints are not a comprehensive connector or device security boundary; review device switching and private connectors before real use.
- The CLI receives prompt on stdin, not as an executable flag. Internal timeout is shorter than the worker limit and leaves a margin before promo expiration. Current relay ceiling remains 240 seconds; long coding tasks are not yet supported. No local kill is proof of remote cancellation. Review session ID manually if a timeout, interaction or ambiguous failure occurs.
- NDJSON completion and final answer required; usage estimate and session ID captured when supplied. Raw transcript, credentials and diagnostics are not included in the returned result. CLI may fail if flags differ in the installed release.
- The executor does not purchase credits, enable recharge, enable GPU or use API keys. It cannot guarantee the promotional balance or billing settings; verify the eligible balance and disabled automatic recharge on the account before enabling, and check usage after each run. The hard cutoff does not recover an already active session.

Official commands: https://github.com/perplexityai/perplexity/blob/main/docs/automation/headless-exec.md and https://github.com/perplexityai/perplexity/blob/main/docs/reference/cli-commands.md .

## Deployment gate (not part of this branch)

Review/approve the PR and explicitly authorize deployment. Verify gateway and connector schema include the new enum, and restart an isolated worker with opt-in configuration only after checking account billing and device policy. Verify heartbeat advertises `perplexity_cli`. Perform a single explicit short public/synthetic sentinel task, check answer, session and credits, then use only for approved work. On failure disable opt-in; do not rerun ambiguously started tasks. Do not merge or activate this branch without human approval.
