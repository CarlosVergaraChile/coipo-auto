"""Reproducir los flujos de IMG-05 y calcular sensibilidades en CLP."""
import csv
from math import ceil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "03_estadisticas"
HORIZONS = (5, 7, 10)
RATE = 0.15
# Acta #13, flujos de año 0 a 5, residual ya incluido en el año 5.
ORIGINAL = {
    "pesimista": ((-785, -146.1, -114.6, -89.4, -76.8, -0.5), 70, 19),
    "central": ((-685, -24, 51.6, 102, 127.2, 244), 100, 16),
    "optimista": ((-590, 109.2, 228, 307.2, 346.8, 496.6), 130, 14),
}
EXPECTED = {
    "pesimista": (-1101.64, -1167.11, -1236.63),
    "central": (-405.75, -301.48, -190.75),
    "optimista": (324.53, 605.08, 903.01),
}


def npv(flows, rate):
    return sum(flow / (1 + rate) ** year for year, flow in enumerate(flows))


def irr(flows):
    """En los flujos originales con una transición de signo, la TIR es única."""
    if max(flows) <= 0:
        return None
    low, high = -0.99, 1.0
    for _ in range(100):
        midpoint = (low + high) / 2
        if npv(flows, midpoint) > 0:
            low = midpoint
        else:
            high = midpoint
    return (low + high) / 2


def write_csv(name, fields, rows):
    with (OUT / (name + ".csv")).open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(fields)
        writer.writerows(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    summaries, annual, sensitivities = [], [], []
    for scenario, (flows, residual, fixed_cost) in ORIGINAL.items():
        operation_y5 = round(flows[-1] - residual, 6)
        for horizon, expected in zip(HORIZONS, EXPECTED[scenario]):
            operating_flows = [*flows[:-1], *([operation_y5] * (horizon - 4))]
            total_flows = operating_flows.copy()
            total_flows[-1] += residual
            value = round(npv(total_flows, RATE), 6)
            if round(value, 2) != expected or (horizon == 5 and tuple(total_flows) != flows):
                raise ValueError(f"No concilia con #13: {scenario}, {horizon} años")
            original_irr = irr(flows)
            summaries.append((scenario, horizon, RATE, -flows[0], fixed_cost,
                              operation_y5, residual, value, expected,
                              round(original_irr, 8) if horizon == 5 and original_irr is not None else None))
            for year, operation in enumerate(operating_flows):
                terminal = residual if year == horizon else 0
                annual.append((scenario, horizon, year, -flows[0] if year == 0 else 0,
                               operation if year else 0, terminal, total_flows[year],
                               round(total_flows[year] / (1 + RATE) ** year, 6)))
            for discount in (0.12, RATE, 0.18):
                for terminal in (0, residual):
                    alternative = operating_flows.copy()
                    alternative[-1] += terminal
                    sensitivities.append((scenario, horizon, discount, terminal,
                                          round(npv(alternative, discount), 6)))
    write_csv("van_5_7_10", ("escenario", "horizonte_anios", "tasa", "inversion_mm_clp",
                             "fijo_mes_mm_clp", "flujo_operativo_anio_5_mm_clp", "residual_mm_clp",
                             "van_mm_clp", "van_publicado_mm_clp", "tir_original_5_anios"), summaries)
    write_csv("flujos_financieros_anuales", ("escenario", "horizonte_anios", "anio",
                                            "inversion_mm_clp", "operacion_mm_clp",
                                            "residual_mm_clp", "flujo_total_mm_clp",
                                            "flujo_descontado_mm_clp"), annual)
    write_csv("sensibilidad_van", ("escenario", "horizonte_anios", "tasa",
                                   "residual_mm_clp", "van_mm_clp"), sensitivities)

    # Sensibilidad ilustrativa independiente del modelo original. CLP constantes.
    investment, fixed, variable, rate = 800_000_000, 180_000_000, 45_000, 0.12
    thresholds, example = [], []
    for horizon in HORIZONS:
        factor = sum(1 / (1 + rate) ** year for year in range(1, horizon + 1))
        for price in (180_000, 215_350):
            contribution = price - variable
            break_even = (fixed + investment / factor) / (12 * contribution)
            thresholds.append((horizon, rate, price, variable, fixed, investment,
                               round(break_even, 6), ceil(break_even)))
        for monthly in (100, 200, 300):
            annual_flow = 12 * monthly * (180_000 - variable) - fixed
            example.append((horizon, monthly, annual_flow, round(annual_flow * factor - investment, 2)))
    write_csv("umbral_volumen_van", ("horizonte_anios", "tasa_real", "ingreso_examen_clp",
                                     "variable_examen_clp", "fijo_anual_clp", "inversion_clp",
                                     "rm_mes_van_cero", "rm_mes_entero_minimo"), thresholds)
    write_csv("van_ilustrativo_volumen", ("horizonte_anios", "rm_mes", "flujo_anual_clp",
                                          "van_clp"), example)


if __name__ == "__main__":
    main()
