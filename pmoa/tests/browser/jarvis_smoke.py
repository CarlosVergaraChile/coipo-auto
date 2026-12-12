"""Local JARVIS browser acceptance check with zero provider requests."""

import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from pmoa.jarvis_server import JarvisApp, make_handler

PASSCODE = "local-browser-test"


def run(chromium_path):
    with TemporaryDirectory() as directory:
        app = JarvisApp(
            env={
                "JARVIS_ACCESS_TOKEN": PASSCODE,
            },
            state_file=Path(directory) / "state.json",
            memory_file=Path(directory) / "memory.json",
            ask_fn=lambda *_args, **_kwargs: "Respuesta local de prueba",
            github_overview_fn=lambda **_kwargs: None,
        )
        with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)) as server:
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                base_url = f"http://127.0.0.1:{server.server_port}"
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=chromium_path)
                    try:
                        for label, options in [
                            ("escritorio", {"viewport": {"width": 1440, "height": 900}}),
                            ("Android emulado", playwright.devices["Pixel 7"]),
                        ]:
                            with browser.new_context(**options) as context:
                                context.route("**/*", lambda route: (
                                    route.continue_() if route.request.url.startswith(base_url + "/")
                                    else route.abort()
                                ))
                                page = context.new_page()
                                page.goto(base_url + "/jarvis/")
                                expect(page.get_by_role("button", name="Enviar", exact=True)).to_be_disabled()
                                assert context.request.get(base_url + "/api/state").status == 401
                                assert context.request.get(base_url + "/api/orchestra").status == 401
                                question = "¿Qué encargos tienes pendientes?"
                                page.locator("#instruction").fill(question)
                                page.get_by_role("button", name="Iniciar sesión para enviar").click()
                                expect(page.locator("#access-passcode")).to_be_focused()
                                page.locator("#access-passcode").fill("incorrecto")
                                page.get_by_role("button", name="Conectar", exact=True).click()
                                expect(page.locator("#auth-status")).to_contain_text("Error de conexión")
                                page.locator("#remember-session").check()
                                page.locator("#access-passcode").fill(PASSCODE)
                                page.get_by_role("button", name="Conectar", exact=True).click()
                                expect(page.locator("#connection-status")).to_contain_text("Conectado")
                                expect(page.locator("#instruction")).to_have_value(question)
                                page.get_by_role("button", name="Enviar", exact=True).click()
                                expect(page.locator("#results-list")).to_contain_text("sin verificación en GitHub")
                                page.reload()
                                expect(page.locator("#connection-status")).to_contain_text("Conectado")
                                page.locator("#orchestra-panel summary").click()
                                expect(page.locator("#orchestra-status")).to_contain_text(
                                    "El almacén de coordinación está sin configurar"
                                )
                                page.locator("#instruction").fill("Prueba funcional sin proveedores")
                                page.get_by_role("button", name="Enviar", exact=True).click()
                                expect(page.locator("#results-list")).to_contain_text("Modo local")
                                page.locator('[data-job="Verificar repositorio"]').click()
                                page.get_by_role("button", name="Enviar", exact=True).click()
                                expect(page.locator("#results-list")).to_contain_text("Buzón COIPO sin configurar")
                                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                                page.locator("#auth-panel summary").click()
                                page.locator("#disconnect-btn").click()
                                expect(page.locator("#auth-status")).to_contain_text("Desconectado")
                                page.reload()
                                expect(page.locator("#connect-btn")).to_be_enabled()
                                expect(page.locator("#connection-status")).to_contain_text("Inicia sesión")
                                print(f"JARVIS navegador OK ({label})")
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium-path")
    run(parser.parse_args().chromium_path)
