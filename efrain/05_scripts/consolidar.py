"""Genera el libro y los indicadores de producción por lugar de atención."""
from pathlib import Path
import unicodedata

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
STATS = ROOT / '03_estadisticas'
DATA = ROOT / '02_datos_filtrados'
EVIDENCE = ROOT / '06_evidencias'
KEYS = ['sector', 'anio', 'mes', 'comuna', 'zona', 'codigo_establecimiento', 'establecimiento', 'modalidad']


def read(path):
    return pd.read_csv(path, dtype={'codigo_establecimiento': str, 'codigo_prestacion': str})


def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text.lower())
                   if not unicodedata.combining(c)).replace('marchihue', 'marchigue')


def main():
    public = read(STATS / 'rem_publico_establecimiento_mes.csv')
    public = public.loc[public.indicador.eq('produccion_propia')].rename(columns={'valor': 'cantidad'})
    public['sector'] = 'publico'
    private = read(DATA / 'produccion_privada_remasep.csv').rename(columns={'territorio': 'zona'})
    private['modalidad'] = private.modalidad.replace({
        'ecografia': 'Ecografía', 'mamografia': 'Mamografía', 'radiografia': 'Radiografía',
        'resonancia_magnetica': 'Resonancia magnética',
        'tomografia_computarizada': 'Tomografía computarizada',
    })
    population = read(STATS / 'poblacion_ine.csv')
    communes = {normalize(name): name for name in population.comuna.unique()}
    zones = population.drop_duplicates('comuna').set_index('comuna').zona.to_dict()
    production = pd.concat([public[KEYS + ['cantidad']], private[KEYS + ['cantidad']]], ignore_index=True)
    for col in ['anio', 'mes', 'cantidad']:
        production[col] = pd.to_numeric(production[col], errors='raise')
    production['comuna'] = production.comuna.map(lambda name: communes[normalize(name)])
    production['zona'] = production.comuna.map(zones)
    assert production.mes.between(1, 12).all() and production.cantidad.ge(0).all()
    monthly = production.groupby(KEYS, dropna=False, as_index=False).cantidad.sum()
    assert monthly.cantidad.sum() == production.cantidad.sum()
    annual_keys = [key for key in KEYS if key != 'mes']
    annual = monthly.groupby(annual_keys, dropna=False, as_index=False).agg(
        cantidad=('cantidad', 'sum'), meses_con_dato=('mes', 'nunique'))
    denoms = population.loc[
        (population.anio.eq(2024) & population.clase_dato.eq('censo_observado')) |
        (population.anio.ne(2024) & population.clase_dato.eq('proyeccion_base2017'))
    ].copy()
    combined_zones = ['primaria', 'ampliada']
    combined = monthly.loc[monthly.zona.isin(combined_zones)].assign(zona='primaria_y_ampliada')
    combined_denom = denoms.loc[denoms.zona.isin(combined_zones)].assign(zona='primaria_y_ampliada')
    territory = pd.concat([monthly, combined]).groupby(['sector', 'anio', 'zona', 'modalidad'], as_index=False).agg(
        cantidad=('cantidad', 'sum'), meses_con_dato=('mes', 'nunique'),
        mes_primero=('mes', 'min'), mes_ultimo=('mes', 'max'))
    denominator = pd.concat([denoms, combined_denom]).groupby(['anio', 'zona', 'clase_dato'], as_index=False).poblacion.sum()
    territory = territory.merge(denominator, on=['anio', 'zona'], how='left', validate='many_to_one')
    territory['examenes_reportados_por_1000'] = (1000 * territory.cantidad / territory.poblacion).round(3)
    commune = monthly.groupby(['sector', 'anio', 'comuna', 'modalidad'], as_index=False).agg(
        cantidad=('cantidad', 'sum'), meses_con_dato=('mes', 'nunique'))
    commune = commune.merge(denoms[['anio', 'comuna', 'clase_dato', 'poblacion']],
                            on=['anio', 'comuna'], how='left', validate='many_to_one')
    commune['examenes_reportados_por_1000'] = (1000 * commune.cantidad / commune.poblacion).round(3)
    comparisons = []
    for sector, subset in monthly.groupby('sector'):
        years = sorted(subset.anio.unique())
        for previous, current in zip(years, years[1:]):
            if current - previous != 1:
                continue
            current_data = subset.loc[subset.anio.eq(current)]
            previous_data = subset.loc[subset.anio.eq(previous)]
            match_keys = ['comuna', 'codigo_establecimiento', 'modalidad', 'mes']
            paired = current_data.groupby(match_keys).cantidad.sum().rename('cantidad_actual').to_frame().join(
                previous_data.groupby(match_keys).cantidad.sum().rename('cantidad_anterior'), how='inner').reset_index()
            paired['zona'] = paired.comuna.map(zones)
            summary = paired.groupby(['zona', 'modalidad'], as_index=False).agg(
                cantidad_anterior=('cantidad_anterior', 'sum'), cantidad_actual=('cantidad_actual', 'sum'),
                celdas_emparejadas=('mes', 'size'), meses_comunes=('mes', 'nunique'))
            summary['sector'] = sector
            summary['anio_anterior'] = previous
            summary['anio_actual'] = current
            comparisons.append(summary)
    trend = pd.concat(comparisons, ignore_index=True)
    trend['variacion_pct'] = ((trend.cantidad_actual / trend.cantidad_anterior.where(
        trend.cantidad_anterior.ne(0)) - 1) * 100).round(2)
    outputs = {
        'establecimiento_mes': monthly, 'establecimiento_anio': annual,
        'indicadores_territorio': territory, 'indicadores_comuna': commune, 'tendencias_comparables': trend,
    }
    for name, frame in outputs.items():
        frame.to_csv(STATS / f'{name}.csv', index=False)
    guide = pd.DataFrame({'Interpretación': [
        'Producción reportada por comuna del establecimiento. La tasa mide producción por población del área.',
        'REMASEP y REM se conservan por sector. No sumar ambos sectores para estimar demanda.',
        'Una combinación ausente carece de registro verificado. Un cero explícito conserva su significado.',
        'Ampliada representa cuatro comunas adicionales. La fila primaria_y_ampliada agrega ambas áreas.',
        'Denominador 2024 censado. Para otros años se usan las proyecciones comunales INE base 2017.',
        'Tendencias sobre pares establecimiento, modalidad y mes disponibles en ambos años.',
        'Meses con dato confirma al menos un registro territorial mensual. Consultar cobertura por establecimiento.',
        'La radiografía privada separable es parcial. Ver subtotal radiológico inclusivo y notas de fuente.',
    ]})
    with pd.ExcelWriter(STATS / 'consolidado_imagenologia.xlsx', engine='openpyxl') as writer:
        guide.to_excel(writer, sheet_name='Leer primero', index=False)
        for key, frame in outputs.items():
            frame.to_excel(writer, sheet_name=key, index=False)
        seen = set(outputs)
        for folder in (STATS, DATA):
            for path in sorted(folder.glob('*.csv')):
                if path.stem in seen or path.stat().st_size > 12_000_000:
                    continue
                name = path.stem[:31]
                if name in writer.sheets:
                    continue
                frame = read(path)
                if len(frame) <= 100_000:
                    frame.to_excel(writer, sheet_name=name, index=False)
                    seen.add(path.stem)
        for sheet in writer.sheets.values():
            sheet.freeze_panes = 'A2'
            sheet.auto_filter.ref = sheet.dimensions
            for col in sheet.iter_cols(max_row=min(sheet.max_row, 150)):
                width = max(len(str(cell.value or '')) for cell in col)
                sheet.column_dimensions[col[0].column_letter].width = min(max(width + 2, 12), 65)
    print({name: len(frame) for name, frame in outputs.items()})


if __name__ == '__main__':
    main()
