"""Extrae población censada y proyecciones desde los originales INE."""
import re
import subprocess
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
ORIG = ROOT / '01_fuentes_originales/ine'
OUT = ROOT / '03_estadisticas'
CENSO = 'https://censo2024.ine.gob.cl/wp-content/uploads/2025/03/06_PRESENTACION_REGIONAL-OHIGGINS.pdf'
PROY = ('https://www.ine.gob.cl/docs/default-source/proyecciones-de-poblacion/'
        'cuadros-estadisticos/base-2017/estimaciones-y-proyecciones-2002-2035-comunas.xlsx')
ZONAS = {
    'primaria': ['Santa Cruz', 'Nancagua', 'Chépica', 'Palmilla', 'Peralillo', 'Lolol'],
    'ampliada': ['Pumanque', 'Marchigüe', 'Pichilemu', 'Litueche'],
    'polo': ['San Fernando', 'Rancagua'],
}


def main():
    census = subprocess.check_output(
        ['pdftotext', '-f', '6', '-l', '6', '-layout', str(ORIG / 'censo2024_ohiggins.pdf'), '-'],
        text=True,
    )
    book = load_workbook(ORIG / 'proyecciones_comunales_base2017.xlsx', read_only=True, data_only=True)
    rows = book.active.values
    header = next(rows)
    years = range(2017, 2027)
    positions = {year: header.index(f'Poblacion {year}') for year in years}
    values = {}
    for row in rows:
        if row[0] != 6:
            continue
        code, name = row[4:6]
        if name == 'Marchihue':
            name = 'Marchigüe'
        local = values.setdefault(name, (code, dict.fromkeys(years, 0)))[1]
        for year, pos in positions.items():
            local[year] += row[pos]
    book.close()
    output = []
    for area, names in ZONAS.items():
        for name in names:
            code, projected = values[name]
            source_name = 'Marchihue' if name == 'Marchigüe' else name
            counts = re.findall(rf'\b{source_name}\s+(\d+[.]\d{{3}})\b', census)
            assert len(counts) == 1, (name, counts)
            observed = int(counts[0].replace('.', ''))
            output.append([code, name, area, 2024, 'censo_observado', observed, CENSO + '#page=6'])
            for year, total in projected.items():
                output.append([code, name, area, year, 'proyeccion_base2017', total, PROY])
    data = pd.DataFrame(output, columns=['codigo_comuna','comuna','zona','anio','clase_dato','poblacion','fuente'])
    assert len(data) == 132 and data.poblacion.gt(0).all()
    data.to_csv(OUT / 'poblacion_ine.csv', index=False)
    print(data[data.clase_dato.eq('censo_observado')].groupby('zona').poblacion.sum())


if __name__ == '__main__':
    main()
