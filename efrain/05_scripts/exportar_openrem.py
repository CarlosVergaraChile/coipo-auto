"""Reproduce una exportación regional selectiva usando las rutas públicas de OpenREM."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

BASE = 'https://openrem.lapapista.cl'
OUT = Path(__file__).resolve().parents[1] / '01_fuentes_originales/openrem'
CODES = {'17019999', '17011001', '17011002', '17011003', '17011004', '17011005', '17181000'}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    temporary = TemporaryDirectory()
    cookie = str(Path(temporary.name) / 'cookies')
    headers = Path(temporary.name) / 'headers'
    subprocess.run(['curl', '-fLsS', '--max-time', '30', '-c', cookie,
                    f'{BASE}/descargas_masivas', '-o', '/dev/null'], check=True)

    def post(endpoint, payload):
        content = subprocess.check_output([
            'curl', '-LsS', '--max-time', '100', '-b', cookie, '-D', str(headers),
            '-H', 'Content-Type: application/json', '-d', json.dumps(payload),
            BASE + '/' + endpoint,
        ])
        response_headers = headers.read_text()
        print(endpoint, len(content), flush=True)
        return content, response_headers

    filt = {'servicio_salud': 'SS_15'}
    args = {'establecimientos_filtrados': {'filtros': filt},
            'obtener_estructura_jerarquica': {'series': ['BS'], 'anos': [2026]}}
    records = {}
    for endpoint, payload in args.items():
        raw, _ = post(endpoint, payload)
        records[endpoint] = json.loads(raw)
        (OUT / f'{endpoint}.json').write_bytes(raw)
    establishments = [str(e['codigo']) for e in records['establecimientos_filtrados']['establecimientos']
                      if e.get('servicio_codigo') == 'SS_15']
    assert '115110' in establishments
    node = records['obtener_estructura_jerarquica']['estructura']['BS']['2026']['B17']['secciones']['SECCION_I']
    identifiers = [row for row in node['id_concatenados'] if row.split('_', 1)[0] in CODES]
    assert identifiers and any('RESONANCIA' in row for row in identifiers)
    section = {'serie':'BS', 'ano':2026, 'hoja':'B17', 'seccion':'SECCION_I',
               'meses':list(range(1, 11)), 'id_concatenados':identifiers, 'columnas':node['columnas']}
    params = {'secciones':[section], 'establecimientos':establishments, 'filtros_establecimiento':filt}
    raw, _ = post('contar_exportacion', params)
    (OUT / 'contar_exportacion.json').write_bytes(raw)
    payload = {'formato':'csv', 'tipo_formato':'sabana', 'segmentacion':None,
               'acumulado':False, 'contexto':'masivas', 'diferir':False,
               'metadata':{'series':'BS','ano':2026}, 'parametros_consulta':params}
    raw, headers = post('exportar_unificado', payload)
    if 'csv' not in headers.lower():
        (OUT / 'respuesta_exportacion.json').write_bytes(raw)
        raise RuntimeError('OpenREM devolvió una respuesta distinta de CSV')
    assert len(raw.splitlines()) > 1
    (OUT / 'bs_b17_i_ohiggins_2026_ene_oct.csv').write_bytes(raw)


if __name__ == '__main__':
    main()
