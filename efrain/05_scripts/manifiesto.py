"""Vincula URL, cobertura y SHA-256 de los originales conservados."""
import csv
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from poblacion_ine import CENSO, PROY, ROOT

RAW = ROOT / '01_fuentes_originales'
EVIDENCE = ROOT / '06_evidencias'
OPENREM = 'https://openrem.lapapista.cl/'
INTEGRA = ('https://www.integramedica.cl/integramedica/site/docs/20180212/'
           '20180212164438/arancel_particular_2026_ira.pdf')


def main():
    entries = {}
    for name, key, prefix, delimiter in [
        ('fuentes_acceso.csv', 'archivo', '', ','),
        ('fuentes_deis_rem.csv', 'archivo', '', ','),
        ('fuentes_remasep.csv', 'ruta', '', ','),
        ('mercado_fuentes.tsv', 'archivo', '01_fuentes_originales/mercado/', '\t'),
    ]:
        with (EVIDENCE / name).open(encoding='utf-8-sig') as stream:
            for item in csv.DictReader(stream, delimiter=delimiter):
                entries[prefix + item[key]] = (
                    item.get('url') or item['url_exacta'],
                    item.get('cobertura') or item.get('cobertura_edicion', ''),
                    item.get('sha256', ''),
                )
    additions = {
        'ine/censo2024_ohiggins.pdf': (CENSO, 'O’Higgins, 2024, población censada por comuna p. 6'),
        'ine/proyecciones_comunales_base2017.xlsx': (PROY, 'Chile, comunas 2002–2035, base 2017'),
        'precios_privados/integramedica_rancagua_2026.pdf': (INTEGRA, 'Arancel particular Rancagua 2026'),
        'openrem/establecimientos_filtrados.json': (OPENREM+'establecimientos_filtrados', 'Filtro SS_15'),
        'openrem/obtener_estructura_jerarquica.json': (OPENREM+'obtener_estructura_jerarquica', 'Diccionario BS 2026'),
        'openrem/contar_exportacion.json': (OPENREM+'contar_exportacion', 'BS B17 I, siete filas, ene–oct 2026'),
        'openrem/bs_b17_i_ohiggins_2026_ene_oct.csv': (OPENREM+'exportar_unificado', 'BS B17 I, ene–oct 2026'),
        'openrem/respuesta_exportacion.json': (OPENREM+'exportar_unificado', 'Respuesta del exportador'),
    }
    entries.update({f'01_fuentes_originales/{path}': (*info, '') for path, info in additions.items()})
    with (EVIDENCE / 'manifiesto_originales.csv').open('w', newline='', encoding='utf-8') as stream:
        out = csv.writer(stream)
        out.writerow(['ubicacion_relativa_a_efrain', 'url_exacta', 'fecha_archivo_utc', 'cobertura', 'bytes', 'sha256'])
        for path in sorted(RAW.rglob('*')):
            if not path.is_file():
                continue
            relative = path.relative_to(ROOT).as_posix()
            url, scope, known_digest = entries.get(relative, ('', '', ''))
            with path.open('rb') as original:
                digest = hashlib.file_digest(original, 'sha256').hexdigest()
            if known_digest:
                assert digest == known_digest, relative
            timestamp = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
            out.writerow([relative, url, timestamp, scope, path.stat().st_size, digest])


if __name__ == '__main__':
    main()
