import json
import unittest
from unittest.mock import patch

from pmoa import jarvis_console as console


class MailboxTests(unittest.TestCase):
    env = {"JARVIS_GITHUB_TOKEN": "fake"}

    @patch("pmoa.agent_mailbox.Mailbox")
    def test_fixed_commands(self, factory):
        box = factory.return_value
        box.send.return_value = {"number": 120, "user": {"login": "CarlosVergaraChile"}}
        for command, operation in console.COMMANDS.items():
            response = console.dispatch(command, "request-123", self.env)
            self.assertIn("pendiente", response)
            box.send.assert_called_with("jarvis", console.TASKS[operation], "jarvis-ui",
                                        operation=operation, request_id="ui-request-123")
        box.reset_mock()
        self.assertIsNone(console.dispatch("no verificar repositorio", "request-123", self.env))
        self.assertIn("identificador", console.dispatch("ejecutar pruebas", None, self.env))
        box.send.assert_not_called()

    @patch("pmoa.agent_mailbox.Mailbox")
    def test_only_trusted_reports(self, factory):
        box = factory.return_value
        box.request.return_value = self.issue("jarvis")
        box.results.return_value = [
            {"author": "github-actions[bot]", "report": {"agent": "jarvis", "status": "accepted"}},
            {"author": "other", "report": {"agent": "jarvis", "status": "completed"}},
        ]
        self.assertIn("aceptado", console.dispatch("estado #120", None, self.env))
        box.results.return_value[1]["author"] = "github-actions[bot]"
        self.assertIn("sin evidencia verificable", console.dispatch("estado #120", None, self.env))

    @patch("pmoa.agent_mailbox.Mailbox")
    def test_natural_orders_only(self, factory):
        box = factory.return_value
        box.send.return_value = {"number": 121, "user": {"login": "CarlosVergaraChile"}}
        console.dispatch("Jarvis, ejecuta las pruebas, por favor.", "request-123", self.env)
        box.send.assert_called_once_with("jarvis", console.TASKS["verify"], "jarvis-ui",
                                         operation="verify", request_id="ui-request-123")
        for prompt in ("No ejecutes las pruebas", "¿Ejecuta las pruebas?", "¿Verificar repositorio?", "Ejecuta las pruebas y publica"):
            self.assertIsNone(console.dispatch(prompt, "request-123", self.env))
        self.assertEqual(box.send.call_count, 1)

    def issue(self, recipient):
        return {"state": "open", "user": {"login": "CarlosVergaraChile"},
                "title": "[COIPO mailbox] " + recipient,
                "body": json.dumps({"protocol": "coipo-mailbox-v1", "recipient": recipient,
                                    "sender": "chatgpt", "task": "Comprobar"})}

    @patch("pmoa.agent_mailbox.Mailbox")
    def test_status_only_trusts_addressed_agent_and_owner(self, factory):
        box = factory.return_value
        box.request.return_value = self.issue("codex")
        box.results.return_value = [
            {"author": "CarlosVergaraChile", "report": {"agent": "codex", "status": "blocked",
             "evidence": {"resultado": "Revisión pendiente."}}},
            {"author": "CarlosVergaraChile", "report": {"agent": "chatgpt", "status": "completed"}},
            {"author": "other", "report": {"agent": "codex", "status": "completed"}}]
        for question in ("¿Cómo va el encargo #117?", "¿Qué pasó con #117?", "Estado #117"):
            reply = console.dispatch(question, None, self.env)
            self.assertIn("bloqueado según codex", reply)
            self.assertIn("Revisión pendiente", reply)
            self.assertIn("/issues/117", reply)
        box.request.return_value["user"]["login"] = "other"
        self.assertIn("No encontré", console.dispatch("estado #117", None, self.env))
        box.send.assert_not_called()

    @patch("pmoa.agent_mailbox.Mailbox")
    def test_explain_block_without_executing(self, factory):
        box = factory.return_value
        box.request.return_value = self.issue("jarvis")
        box.results.return_value = [{"author": "github-actions[bot]", "report": {
            "agent": "jarvis", "status": "blocked", "evidence": {"reason": "unsupported_operation"}}}]
        reply = console.dispatch("¿Por qué está bloqueado #107?", None, self.env)
        self.assertIn("no reconoció", reply)
        box.send.assert_not_called()

    def test_matching_completed_jobs_are_excluded(self):
        from unittest.mock import Mock
        from pmoa.jarvis_mailbox_worker import fingerprint
        job = {"protocol": "coipo-mailbox-v1", "task": "Pruebas", "recipient": "jarvis"}
        store = Mock()
        record = {"digest": fingerprint(job), "result": {"status": "completed"}}
        store.read.return_value = ({"mailbox": {"issue:7": record}}, "sha")
        work = [{"title": "[COIPO mailbox] jarvis", "id": "ISSUE-7", "body": json.dumps(job)}]
        self.assertNotIn("ISSUE-7", console.pending_answer([], work, store))
        record["result"]["status"] = "blocked"
        self.assertIn("bloqueado", console.pending_answer([], work, store))
        record["digest"] = "old"
        self.assertIn("sin resultado confirmado", console.pending_answer([], work, store))
