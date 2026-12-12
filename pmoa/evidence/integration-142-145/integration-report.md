# Integración local y pruebas conjuntas PR #142–#145

- **Rama integrada:** `codex/integrate-142-145` (merge limpio sin conflictos de #142, #143, #144 y #145 sobre `main`)
- **Autoría:** suite inicial generada por OpenAI Codex CLI (`codex-cli 0.175.0`, `gpt-6-luna`), adaptada a `unittest.TestCase` y verificada por Antigravity en Python `3.12.10`.

## Comandos ejecutados y resultados reales
- `python -m py_compile ...`: exit `0`
- `python -m unittest ... -v`: exit `0`

```text
test_dispatch_priorities_exclusions_quotas_and_freeze (pmoa.tests.test_autonomy_integration.AutonomyIntegrationTests.test_dispatch_priorities_exclusions_quotas_and_freeze) ... ok
test_heartbeat_lifecycle_feeds_dispatch_guards (pmoa.tests.test_autonomy_integration.AutonomyIntegrationTests.test_heartbeat_lifecycle_feeds_dispatch_guards) ... ok
test_live_playbook_catalog_and_three_recipes_exist (pmoa.tests.test_autonomy_integration.AutonomyIntegrationTests.test_live_playbook_catalog_and_three_recipes_exist) ... ok
test_mailbox_accepts_agent_title_suffixes (pmoa.tests.test_autonomy_integration.AutonomyIntegrationTests.test_mailbox_accepts_agent_title_suffixes) ... ok
test_ollama_guardrails_with_loopback_http_mock (pmoa.tests.test_autonomy_integration.AutonomyIntegrationTests.test_ollama_guardrails_with_loopback_http_mock) ... ok
test_heartbeat_silence_expired_or_busy_never_available (pmoa.tests.test_autonomy_p0.CoipoDispatcherTests.test_heartbeat_silence_expired_or_busy_never_available) ... ok
test_live_demo_dispatches_two_independent_tasks (pmoa.tests.test_autonomy_p0.CoipoDispatcherTests.test_live_demo_dispatches_two_independent_tasks) ... ok
test_mutual_exclusion_and_revenue_priority_and_dependencies (pmoa.tests.test_autonomy_p0.CoipoDispatcherTests.test_mutual_exclusion_and_revenue_priority_and_dependencies) ... ok
test_perplexity_frozen_until_reevaluation_date (pmoa.tests.test_autonomy_p0.CoipoDispatcherTests.test_perplexity_frozen_until_reevaluation_date) ... ok
test_unknown_quota_and_nonzero_cost_blocked (pmoa.tests.test_autonomy_p0.CoipoDispatcherTests.test_unknown_quota_and_nonzero_cost_blocked) ... ok
test_accepts_exact_and_delimited_suffixed_titles (pmoa.tests.test_autonomy_p0.MailboxSuffixedTitleTests.test_accepts_exact_and_delimited_suffixed_titles) ... ok
test_rejects_partial_prefix_and_security_violations (pmoa.tests.test_autonomy_p0.MailboxSuffixedTitleTests.test_rejects_partial_prefix_and_security_violations) ... ok
test_sha256_manifest_and_evidence_file_parser (pmoa.tests.test_autonomy_p0.MailboxSuffixedTitleTests.test_sha256_manifest_and_evidence_file_parser) ... ok
test_competing_task_only_one_wins (pmoa.tests.test_agent_heartbeat.HeartbeatTests.test_competing_task_only_one_wins) ... ok
test_invalid_fence_and_recovery (pmoa.tests.test_agent_heartbeat.HeartbeatTests.test_invalid_fence_and_recovery) ... ok
test_request_dedup (pmoa.tests.test_agent_heartbeat.HeartbeatTests.test_request_dedup) ... ok
test_silence_and_ttl_are_unknown (pmoa.tests.test_agent_heartbeat.HeartbeatTests.test_silence_and_ttl_are_unknown) ... ok
test_store_board_dispatcher_shape (pmoa.tests.test_agent_heartbeat.HeartbeatTests.test_store_board_dispatcher_shape) ... ok
test_benchmark_runner_with_mocked_ollama (pmoa.tests.test_ollama_guardrails.BoundedOllamaRunnerTests.test_benchmark_runner_with_mocked_ollama) ... ok
test_blocks_or_escalates_before_http_call (pmoa.tests.test_ollama_guardrails.BoundedOllamaRunnerTests.test_blocks_or_escalates_before_http_call) ... ok
test_bounded_execution_and_payload_options (pmoa.tests.test_ollama_guardrails.BoundedOllamaRunnerTests.test_bounded_execution_and_payload_options) ... ok
test_escalates_on_schema_violation_or_network_failure (pmoa.tests.test_ollama_guardrails.BoundedOllamaRunnerTests.test_escalates_on_schema_violation_or_network_failure) ... ok
test_rejects_code_injection_and_non_numeric_literals (pmoa.tests.test_ollama_guardrails.DeterministicCalcTests.test_rejects_code_injection_and_non_numeric_literals) ... ok
test_rejects_huge_exponents_and_overflow_risks (pmoa.tests.test_ollama_guardrails.DeterministicCalcTests.test_rejects_huge_exponents_and_overflow_risks) ... ok
test_valid_arithmetic_expressions (pmoa.tests.test_ollama_guardrails.DeterministicCalcTests.test_valid_arithmetic_expressions) ... ok
test_accepts_loopback_hosts (pmoa.tests.test_ollama_guardrails.LoopbackSecurityTests.test_accepts_loopback_hosts) ... ok
test_direct_opener_bypasses_proxies (pmoa.tests.test_ollama_guardrails.LoopbackSecurityTests.test_direct_opener_bypasses_proxies) ... ok
test_rejects_exposed_lan_and_remote_urls (pmoa.tests.test_ollama_guardrails.LoopbackSecurityTests.test_rejects_exposed_lan_and_remote_urls) ... ok
test_rejects_invalid_envelopes (pmoa.tests.test_ollama_guardrails.MailboxValidationTests.test_rejects_invalid_envelopes) ... ok
test_valid_task_and_report_envelopes (pmoa.tests.test_ollama_guardrails.MailboxValidationTests.test_valid_task_and_report_envelopes) ... ok
test_allows_routine_bounded_local_tasks (pmoa.tests.test_ollama_guardrails.RoutingTests.test_allows_routine_bounded_local_tasks) ... ok
test_blocks_carlos_solar_and_unconfirmed_repos (pmoa.tests.test_ollama_guardrails.RoutingTests.test_blocks_carlos_solar_and_unconfirmed_repos) ... ok
test_escalates_critical_security_pr_prod_billing_and_oversized (pmoa.tests.test_ollama_guardrails.RoutingTests.test_escalates_critical_security_pr_prod_billing_and_oversized) ... ok
test_browser_dependencies_only_for_eligible_outstanding_work (pmoa.tests.test_jarvis_mailbox.MailboxE2E.test_browser_dependencies_only_for_eligible_outstanding_work) ... ok
test_expiry_and_fencing (pmoa.tests.test_jarvis_mailbox.MailboxE2E.test_expiry_and_fencing) ... ok
test_lost_receipt_does_not_starve_later_requests (pmoa.tests.test_jarvis_mailbox.MailboxE2E.test_lost_receipt_does_not_starve_later_requests) ... ok
test_off_and_lost_ack_recover_without_duplicate (pmoa.tests.test_jarvis_mailbox.MailboxE2E.test_off_and_lost_ack_recover_without_duplicate) ... ok
test_operations_from_issues_107_and_108_use_existing_handlers (pmoa.tests.test_jarvis_mailbox.MailboxE2E.test_operations_from_issues_107_and_108_use_existing_handlers) ... ok
test_periodic_review_uses_same_store_and_deduplicates_evidence (pmoa.tests.test_jarvis_mailbox.MailboxE2E.test_periodic_review_uses_same_store_and_deduplicates_evidence) ... ok
test_receive_dispatch_and_return_with_idempotency (pmoa.tests.test_jarvis_mailbox.MailboxE2E.test_receive_dispatch_and_return_with_idempotency) ... ok
test_reservation_blocks_duplicate_but_allows_independent_task (pmoa.tests.test_jarvis_mailbox.MailboxE2E.test_reservation_blocks_duplicate_but_allows_independent_task) ... ok
test_snapshot_checks_each_reservation_and_fence (pmoa.tests.test_jarvis_mailbox.MailboxE2E.test_snapshot_checks_each_reservation_and_fence) ... ok
test_untrusted_sender_and_request_id_collision (pmoa.tests.test_jarvis_mailbox.MailboxE2E.test_untrusted_sender_and_request_id_collision) ... ok

----------------------------------------------------------------------
Ran 43 tests in 0.636s

OK
```
