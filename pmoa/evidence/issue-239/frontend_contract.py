"""Deterministic JARVIS frontend contract check. No dependencies or network.
Usage: python pmoa/evidence/issue-239/frontend_contract.py --base-html PATH
Optionally pass --base-js PATH to prove only status-label writes changed.
"""
import argparse
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
HTML = ROOT / 'jarvis/index.html'
CSS = ROOT / 'jarvis/styles.css'
JS = ROOT / 'jarvis/app.js'


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.nodes = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.nodes.append((tag, dict(attrs)))


def protected(page, key):
    return Counter((tag, attrs.get('id'), attrs.get(key)) for tag, attrs in page.nodes if key in attrs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-html', required=True, type=Path)
    parser.add_argument('--base-js', type=Path)
    args = parser.parse_args()
    base = Page(args.base_html.read_text(encoding='utf8'))
    current = Page(HTML.read_text(encoding='utf8'))
    for key in ('id', 'data-job', 'hidden', 'role', 'aria-labelledby', 'aria-describedby', 'for', 'disabled'):
        assert protected(base, key) == protected(current, key), key
    policy = lambda page: [attrs['content'] for tag, attrs in page.nodes if tag == 'meta' and attrs.get('http-equiv') == 'Content-Security-Policy']
    assert policy(base) == policy(current)
    assert len(policy(current)) == 1
    assert not any('style' in attrs or any(name.startswith('on') for name in attrs) for _, attrs in current.nodes)
    assert [attrs['src'].split('?')[0] for tag, attrs in current.nodes if tag == 'script'] == ['./app.js']
    assert [attrs['href'].split('?')[0] for tag, attrs in current.nodes if tag == 'link'] == ['./styles.css']
    svg = [attrs for tag, attrs in current.nodes if tag == 'svg']
    assert svg and all(attrs.get('width') == '16' and attrs.get('height') == '16' and attrs.get('stroke') == 'currentColor' and attrs.get('aria-hidden') == 'true' for attrs in svg)
    css = CSS.read_text(encoding='utf8')
    js = JS.read_text(encoding='utf8')
    assert not re.search(r'@import|url\s*\(', css)
    assert not re.search(r'\bstyle\s*=|\.style\b|setAttribute\(\s*[\"\']style[\"\']', js)
    classes = set()
    for value in re.findall(r'\.className\s*=\s*[\"\']([^\"\']+)[\"\']', js):
        classes.update(value.split())
    classes.update(('status-error', 'ok', 'warn', 'muted'))
    for name in classes:
        if name == 'availability':  # ID-based badge and its connected class.
            assert '#connection-status' in css
        else:
            assert re.search(r'\.' + re.escape(name) + r'(?![\w-])', css), name
    assert css.count(':root {') == 1
    assert re.search(r'@media\s*\(min-width:\s*1080px\)', css)
    assert re.search(r'grid-template-areas:\s*"instructions decisions"\s*"results work"\s*"mission mission"', css)
    assert re.search(r'\.mission-panel\s*\{\s*grid-area:\s*mission;\s*order:\s*0;', css)
    assert re.search(r'\.hud-col-left\s*\{\s*position:\s*sticky;\s*top:\s*1rem;', css)
    assert re.search(r'\.item-card textarea\s*\{\s*min-height:\s*68px;', css)
    assert '[hidden] { display: none !important; }' in css
    assert '#connection-status::before' in css and '#connection-status.connected::before' in css
    assert 'button[data-job]' in css and '--radius-pill: 9999px' in css
    if args.base_js:
        original = args.base_js.read_text(encoding='utf8')
        expected = original.replace('const connectionStatus = document.getElementById("connection-status");',
            'const connectionStatus = document.getElementById("connection-status");\nconst connectionStatusCopy = connectionStatus.querySelector(".availability-copy") || connectionStatus;', 1).replace('connectionStatus.textContent =', 'connectionStatusCopy.textContent =')
        assert expected == js, 'unexpected app.js changes'
    print(f'Contract OK: {len(protected(base, "id"))} IDs, {len(protected(base, "data-job"))} quick actions, {len(svg)} SVG icons, {len(classes)} dynamic classes; exact CSP, hidden/role/ARIA/label/disabled attributes, native assets and desktop placement preserved.')


if __name__ == '__main__':
    main()
