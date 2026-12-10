import unittest
from unittest.mock import patch
from pathlib import Path
import importlib.util
import sys

spec = importlib.util.spec_from_file_location('natural_router_v12', Path(__file__).resolve().parents[1] / 'orchestrator.py')
router = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = router
spec.loader.exec_module(router)

class ChangeRoutingTests(unittest.TestCase):
    def test_change_intent(self):
        for request in ('Construir interfaz', 'Implementar JARVIS', 'Publicar sitio Hostinger', 'Corregir router', 'Crear archivos y verificar'):
            with self.subTest(request=request):
                self.assertEqual(router.classify(request, {}).phase, 'execution_required')

    def test_readonly(self):
        self.assertEqual(router.classify('Revisar repositorio GitHub', {'GITHUB_TOKEN':'test'}).phase, 'execute_readonly')

    def test_all_intents_preserve_request_order(self):
        plan = router.classify(
            'Investiga, diseña, construye, corrige, prueba, publica y monitorea el proyecto.', {}
        )
        self.assertEqual(plan.phase, 'execution_required')
        self.assertEqual(plan.intents, ('research', 'design', 'build', 'fix', 'test', 'publish', 'monitor'))

    def test_executable_scope_is_not_replaced_with_inventory(self):
        plan = router.classify('Investiga el problema en GitHub y revisa el repositorio.', {'GITHUB_TOKEN': 'test'})
        self.assertEqual(plan.phase, 'execution_required')
        self.assertEqual(plan.intents, ('research',))

    def test_negative_instructions_are_not_execution_requests(self):
        plan = router.classify('Lista los sitios de Hostinger sin desplegar ni modificar archivos.',
                               {'HOSTINGER_API_TOKEN': 'test'})
        self.assertEqual(plan.phase, 'execute_readonly')
        self.assertEqual(plan.intents, ('research',))
        plan = router.classify('No solo revisa GitHub, sino construye y verifica el producto sin publicarlo.', {})
        self.assertEqual(plan.intents, ('research', 'build', 'test'))

    def test_execution_authority_is_owner_only_and_binds_current_scope(self):
        issue = {'number': 53, 'title': 'Construir JARVIS', 'body': 'Construye la portada neutra.'}
        carlos = {'login': 'CarlosVergaraChile', 'id': router.CARLOS[1]}
        writer = {'login': 'CarlosVergaraChile', 'id': 17}
        pending = {}

        def save(number, env, comment_id, state, heading, message):
            pending.clear()
            pending.update(state)

        with (patch.object(router, 'load_interview', side_effect=lambda *args: (7, pending.copy())),
              patch.object(router, 'save_interview', side_effect=save) as persist):
            router.execution_intake(issue, {}, writer, explicit=True)
            self.assertEqual(pending['phase'], 'execution_pending')
            self.assertNotIn('execution_authorization', pending)
            router.execution_intake(issue, {}, carlos, confirmation_id=12, explicit=True)
            receipt = pending['execution_authorization']
            self.assertEqual(receipt['issue_sha256'], router.issue_scope_digest(issue))
            self.assertEqual(receipt['actor_id'], router.CARLOS[1])
            self.assertEqual(receipt['intents'], ['build'])
            router.execution_intake(issue, {}, carlos, confirmation_id=12, explicit=True)
            self.assertEqual(persist.call_count, 2)
            revised = {**issue, 'body': 'Construye y publica en producción.'}
            self.assertNotEqual(receipt['issue_sha256'], router.issue_scope_digest(revised))
            router.execution_intake(revised, {}, carlos, confirmation_id=12, explicit=True)
            self.assertEqual(persist.call_count, 2)
            router.execution_intake(revised, {}, writer)
            self.assertNotIn('execution_authorization', pending)

    def test_no_fake_completion(self):
        with patch.object(router, 'publish', side_effect=lambda message, *args: message):
            result = router.orchestrate('Publicar sitio Hostinger', {}, Path('.'))
        self.assertIn('Bloqueado', result)
        self.assertIn('No se ha realizado', result)

if __name__ == '__main__':
    unittest.main()
