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

    def test_no_fake_completion(self):
        with patch.object(router, 'publish', side_effect=lambda message, *args: message):
            result = router.orchestrate('Publicar sitio Hostinger', {}, Path('.'))
        self.assertIn('Bloqueado', result)
        self.assertIn('No se ha realizado', result)

if __name__ == '__main__':
    unittest.main()
