# Issue #139 — Verificación de Heartbeat y Leases Fenced

- **Encargo:** \CarlosVergaraChile/coipo-auto#139\ (\equest_id: coipo-autonomy-p0-2-20261212\)
- **Implementación inicial:** OpenAI Codex CLI (\codex-cli 0.175.0\, \gpt-6-luna\) en \wt-139\
- **Revisión e integración \CoordinationStore.mutate\ + verificación:** Antigravity / Gemini (\python 3.12.10\)
- **Rama:** \codex/139-agent-heartbeat\

## Resultados reales de ejecución
- \python -m py_compile pmoa/agent_heartbeat.py pmoa/tests/test_agent_heartbeat.py\: exit \$cCode\
- \python -m pmoa.agent_heartbeat --self-test\: exit \$sCode\ (\$selfOut\)
- \python -m unittest pmoa/tests/test_agent_heartbeat.py pmoa/tests/test_jarvis_mailbox.py -v\: exit \$uCode\

\\\	ext
test_competing_task_only_one_wins (pmoa.tests.test_agent_heartbeat.HeartbeatTests.test_competing_task_only_one_wins) ... ok
test_invalid_fence_and_recovery (pmoa.tests.test_agent_heartbeat.HeartbeatTests.test_invalid_fence_and_recovery) ... ok
test_request_dedup (pmoa.tests.test_agent_heartbeat.HeartbeatTests.test_request_dedup) ... ok
test_silence_and_ttl_are_unknown (pmoa.tests.test_agent_heartbeat.HeartbeatTests.test_silence_and_ttl_are_unknown) ... ok
test_store_board_dispatcher_shape (pmoa.tests.test_agent_heartbeat.HeartbeatTests.test_store_board_dispatcher_shape) ... ok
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
System.Management.Automation.RemoteException
----------------------------------------------------------------------
Ran 15 tests in 0.009s
System.Management.Automation.RemoteException
OK
\\\

## Resumen técnico
- Estados explícitos: \vailable\, \usy\, \locked\, \quota\, \unknown\.
- El silencio o vencimiento TTL (\expires_at_ts <= clock()\) siempre resuelve a \unknown\ (nunca se infiere disponibilidad).
- Leases atómicos compatibles con \CoordinationStore.mutate\, rechazo de \ence\ inválido/obsoleto, recuperación automática de leases expirados y deduplicación por \equest_id\/\	ask_id\.
- Esquema de heartbeat compatible directamente con \pmoa/coipo_dispatcher.py\.
