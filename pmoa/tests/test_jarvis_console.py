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
        box.receive.side_effect = lambda *a, **kw: iter([(120, {})])
        box.results.return_value = [
            {"author": "github-actions[bot]", "report": {"agent": "jarvis", "status": "accepted"}},
            {"author": "other", "report": {"agent": "jarvis", "status": "completed"}},
        ]
        self.assertIn("aceptado", console.dispatch("estado #120", None, self.env))
        box.results.return_value[1]["author"] = "github-actions[bot]"
        self.assertIn("completado", console.dispatch("estado #120", None, self.env))
