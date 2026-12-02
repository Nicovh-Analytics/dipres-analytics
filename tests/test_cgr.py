"""15c_conciliar_cgr (VAL-2): la descomposición de la diferencia con la CGR.
El caso de RREE fija el error que ya ocurrió una vez: un subtítulo que solo
tiene la CGR no puede desaparecer de las sumas como NaN."""

import pandas as pd
import pytest

from conftest import cargar

m = cargar("pipeline/3_validacion/15c_conciliar_cgr.py")


def cgr(filas, perimetro=False):
    """filas: (subt, bruto, eliminado) de un caso 2017/PESOS/partida 6."""
    return pd.DataFrame([{"anio": 2017, "moneda": "PESOS", "partida": 6, "subt": s,
                          "cgr_bruto": b, "cgr_tr": t, "cgr_neto": b - t,
                          "perimetro": perimetro} for s, b, t in filas])


def dataset(filas):
    """filas: (subt, bruto, neto)."""
    return pd.DataFrame([{"anio": 2017, "moneda": "PESOS", "partida": 6, "subt": s,
                          "ds_bruto": b, "ds_neto": n} for s, b, n in filas])


def fila(c, d):
    t = m.descomponer(c, d)
    assert len(t) == 1
    return t.iloc[0]


def test_subtitulo_30_que_el_dataset_no_tiene():
    r = fila(cgr([(21, 100, 0), (30, 50, 0)]), dataset([(21, 100, 100)]))
    assert r.diferencia == -50 and r.subt30_sin_registro == -50
    assert r.otros_subtitulos == 0


def test_subtitulo_32_con_signo_contrario():
    r = fila(cgr([(32, 70, 0)]), dataset([(32, -60, -60)]))
    assert r.subt32_prestamos == -130 and r.diferencia == -130


def test_dipres_elimina_mas_transferencias():
    r = fila(cgr([(24, 1000, 800)]), dataset([(24, 1000, 150)]))
    assert r.transferencias == -50 and r.diferencia == -50


def test_los_componentes_suman_la_diferencia():
    r = fila(cgr([(21, 100, 0), (24, 1000, 800), (30, 5, 0), (32, 7, 0)]),
             dataset([(21, 90, 90), (24, 1000, 150), (32, -3, -3)]))
    suma = sum(r[c] for c in m.COMPONENTES)
    assert suma == pytest.approx(r.diferencia)
    assert r.otros_subtitulos == -10


def test_reglas_de_dipres_explican_subt_30_y_32(monkeypatch):
    # RREE 2017: compra de divisas en 11.03.002; Poder Judicial: recuperación
    # de anticipos en 32.06.002 (cifras reales, miles)
    t = pd.DataFrame([
        {"anio": 2017, "moneda": "PESOS", "partida": 6, "diferencia": -6410046,
         "subt30_sin_registro": -6410031, "subt32_prestamos": 0},
        {"anio": 2018, "moneda": "PESOS", "partida": 3, "diferencia": -13432722,
         "subt30_sin_registro": 0, "subt32_prestamos": -13432709},
        {"anio": 2019, "moneda": "PESOS", "partida": 3, "diferencia": -10591761,
         "subt30_sin_registro": 0, "subt32_prestamos": -5000000},   # no calza
        {"anio": 2022, "moneda": "PESOS", "partida": 5, "diferencia": -265236490,
         "subt30_sin_registro": 0, "subt32_prestamos": -3364209},   # regla ya no rige
    ])
    cuentas = pd.DataFrame([
        {"anio": 2017, "moneda": "PESOS", "partida": 6, "ds_11_03_002": -6410032, "ds_32_06_002": 0},
        {"anio": 2018, "moneda": "PESOS", "partida": 3, "ds_11_03_002": 0, "ds_32_06_002": -13432709},
        {"anio": 2019, "moneda": "PESOS", "partida": 3, "ds_11_03_002": 0, "ds_32_06_002": -10591778},
    ])
    monkeypatch.setattr(m, "cuentas_reglas", lambda: cuentas)

    class R:
        def __init__(self): self.n = []
        def ok(self, *a, **k): self.n.append(("ok", a[1]))
        def warn(self, *a, **k): self.n.append(("warn", a[1]))
    reg = R()
    r = m.verificar_reglas(reg, t)
    assert bool(r.regla_1_2.iloc[0]) and pd.isna(r.regla_1_2.iloc[1])
    assert bool(r.regla_1_3.iloc[1]) and not bool(r.regla_1_3.iloc[2])
    assert pd.isna(r.regla_1_3.iloc[3])
    assert ("warn", "regla 1.3 (recuperación de anticipos en 32.06.002): explica 1 de 2 casos al peso") in reg.n
