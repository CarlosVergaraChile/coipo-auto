"""Optional browser acceptance for the JARVIS cockpit. Synthetic data only.
Run with an existing Chromium binary: python pmoa/evidence/issue-239/frontend_browser.py --chromium-path PATH
Playwright is a test dependency only, not a deployed asset.
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
LONG = 'Prueba-sin-datos-privados-' * 12
STATE = {
    'github_connected': False,
    'decisions': [{'title': 'Revisión de prueba', 'project': 'Proyecto ' + LONG}],
    'work_items': [{'title': 'Encargo ficticio', 'project': 'Proyecto de prueba'}],
    'results': [{'answer': 'Respuesta sintética. ¿Continuamos? ' + LONG}],
    'memory_rules': ['Regla sintética ' + LONG], 'memory_facts': [],
}
MISSION = {
    'workers_online': 1, 'workers': [
        {'worker_id': LONG, 'online': True, 'effective_status': 'online', 'executors': ['test']},
        {'worker_id': 'worker sintético', 'online': False}],
    'opportunities': [
        {'entity': LONG, 'opportunity_id': 'fixture1', 'priority_tier': 'priority_1', 'score': {'total': 80}},
        {'entity': 'Oportunidad sintética', 'opportunity_id': 'fixture2', 'priority_tier': 'priority_2'}],
    'mission': {'kaizen': {'idle_eligibility': {'eligible': False}}, 'deliverables': {'items': [
        {'opportunity_id': LONG, 'p3_verified': True}]}},
}


def run(executable):
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, sync_playwright() as p:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f'http://127.0.0.1:{server.server_port}'
        browser = p.chromium.launch(executable_path=executable, args=['--no-sandbox'])
        try:
            for width in (320, 375, 768, 1080, 1440):
                with browser.new_context(viewport={'width': width, 'height': 900}) as context:
                    def route(request_route):
                        url = request_route.request.url
                        if not url.startswith(origin + '/'):
                            return request_route.abort()
                        path = urlsplit(url).path
                        payloads = {'/api/login': {'token': 'test-only'}, '/api/state': STATE,
                                    '/api/orchestra': {'orchestra': {'agents': [], 'queue': []}}, '/api/mission': MISSION,
                                    '/api/ask': {'result': {'answer': 'Respuesta de prueba'}}}
                        if path in payloads:
                            return request_route.fulfill(json=payloads[path])
                        if path.startswith('/api/'):
                            return request_route.fulfill(status=404, json={'error': 'fixture'})
                        request_route.continue_()
                    context.route('**/*', route)
                    page = context.new_page()
                    errors = []
                    page.on('pageerror', lambda exc: errors.append(str(exc)))
                    page.goto(origin + '/jarvis/')
                    expect(page.locator('#mission-panel')).to_be_hidden()
                    expect(page.locator('#send-instruction')).to_be_disabled()
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    page.locator('#access-passcode').fill('synthetic')
                    page.locator('#connect-btn').click()
                    expect(page.locator('#connection-status')).to_have_class('availability connected')
                    expect(page.locator('#connection-status svg')).to_have_count(1)
                    expect(page.locator('.mission-badge.ok').first).to_be_visible()
                    expect(page.locator('.mission-badge.warn').first).to_be_visible()
                    expect(page.locator('.mission-badge.muted').first).to_be_visible()
                    expect(page.locator('#mission-panel')).to_be_visible()
                    page.locator('#decisions-list .project-group summary').first.click()
                    expect(page.locator('#decisions-list .item-card').first).to_be_visible()
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
                    assert page.locator('.item-card textarea').first.evaluate('(el) => getComputedStyle(el).minHeight') == '68px'
                    if width >= 1080:
                        assert page.locator('#mission-panel').evaluate('(el) => getComputedStyle(el).gridArea') == 'mission'
                        assert page.locator('.hud-col-left').evaluate('(el) => getComputedStyle(el).position') == 'sticky'
                        mission_box = page.locator('#mission-panel').bounding_box()
                        main_box = page.locator('main.hud-col-center').bounding_box()
                        assert abs(mission_box['width'] - main_box['width']) < 2
                    page.locator('[data-job="Verificar repositorio"]').click()
                    expect(page.locator('#instruction')).to_have_value('Verificar repositorio')
                    page.locator('#send-instruction').click()
                    expect(page.locator('#results-list')).to_contain_text('Respuesta de prueba')
                    page.locator('#auth-panel summary').click()
                    page.locator('#disconnect-btn').click()
                    expect(page.locator('#connection-status')).to_have_class('availability')
                    expect(page.locator('#connection-status svg')).to_have_count(1)
                    expect(page.locator('#mission-panel')).to_be_hidden()
                    assert not errors, errors
                    print(f'Browser contract OK at {width}px')
        finally:
            browser.close()
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--chromium-path', required=True)
    run(parser.parse_args().chromium_path)
