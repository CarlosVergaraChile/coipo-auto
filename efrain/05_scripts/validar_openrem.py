"""Concilia el agregado RM de OpenREM con el ZIP original DEIS."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / '01_fuentes_originales/openrem'
export = pd.read_csv(RAW / 'bs_b17_i_ohiggins_2026_ene_oct.csv', sep=';')
assert len(export) == json.loads((RAW / 'contar_exportacion.json').read_text())['total_filas']
assert set(export.ID_SERVICIO) == {'SS_15'} and set(export.MES) == set(range(1, 11))
rm = export[export.ID_PRESTACION.eq(17019999)].copy()
rm['columna_rem'] = rm.CARACTERISTICAS_COLUMNA.str.split('_').str[0]
columns = {'COL01': 'control_resumen_B17', 'COL14': 'compra_extrasistema'}
rm = rm[rm.columna_rem.isin(columns)].rename(
    columns={'ID_ESTABLECIMIENTO': 'codigo_establecimiento', 'MES': 'mes', 'VALOR': 'openrem'})
deis = pd.read_csv(ROOT / '02_datos_filtrados/rem_publico_rm.csv')
deis = deis.loc[deis.anio.eq(2026) &
                deis.codigo_establecimiento.isin([115100, 115110, 115107])]
totals = deis.loc[deis.hoja.eq('B17') & deis.indicador.eq('control_resumen_B17')]
purchases = deis.loc[deis.hoja.eq('B') & deis.indicador.eq('compra_extrasistema')].copy()
purchases['columna_rem'] = 'COL14'
keys = ['codigo_establecimiento', 'mes', 'columna_rem']
source = pd.concat([totals, purchases]).groupby(keys, as_index=False).valor.sum().rename(columns={'valor':'deis'})
matched = source.merge(rm[keys + ['openrem']], on=keys, how='left', validate='one_to_one')
matched['indicador_b17'] = matched.columna_rem.map(columns)
matched['diferencia'] = matched.openrem - matched.deis
assert len(matched) and matched.diferencia.dropna().eq(0).all()
assert matched.openrem.notna().all()
matched.to_csv(ROOT / '06_evidencias/conciliacion_openrem_deis_rm.csv', index=False)
print(f'{len(matched)} celdas conciliadas entre OpenREM y DEIS')
