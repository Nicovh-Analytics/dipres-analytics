"""
15d_extracciones_dipres.py — ¿Cuándo se extrae, y se vuelve a extraer, el cierre anual?
=======================================================================================
DIPRES informó por Ley 20.285 (Ord. N° 3093, 27-11-2026) la fecha en que
extrajo de SIGFE la ejecución de diciembre de cada año, por partida y
capítulo, incluidas las re-extracciones posteriores. El control del proceso
existe desde 2018 (para 2018 el registro está incompleto; 2017 no existe).
También informó que no hay un procedimiento formal que regule el cambio de
cifras en datos.gob.cl por re-extracciones.

Mide, por año:
  - cuántos capítulos tienen más de una extracción;
  - cuántas re-extracciones ocurren después del cierre (31 de enero del año
    siguiente, según la respuesta) y con qué demora;
  - cuántas ocurren después de que este proyecto bajó el archivo de
    diciembre (fecha del manifiesto): esas cifras podrían no ser las que hoy
    tiene DIPRES.

Entrada: raw/externo/dipres/OF3093-2026_extracciones_diciembre.xlsx
Salida (reports/): extracciones_dipres.csv (por año) y
                   extracciones_dipres_detalle.csv (re-extracciones)

Uso:
    python pipeline/3_validacion/15d_extracciones_dipres.py
"""

import csv
from pathlib import Path

import pandas as pd

from dipres.config import DIRS
from dipres.hallazgos import Registro

RAIZ = Path(__file__).resolve().parents[2]
ARCHIVO = (DIRS.get("externo", DIRS["raw"] / "externo") / "dipres"
           / "OF3093-2026_extracciones_diciembre.xlsx")
MANIFIESTO = RAIZ / "docs" / "manifiesto_datos.csv"
REP = DIRS["reportes"]


def extracciones() -> pd.DataFrame:
    hojas = pd.read_excel(ARCHIVO, sheet_name=None, dtype=str)
    e = pd.concat(hojas.values(), ignore_index=True)
    e["anio"] = e.EJERCICIO.astype(int)
    e["fecha"] = pd.to_datetime(e.FECHA, dayfirst=True)
    return e.drop_duplicates(["anio", "PARTIDA", "CAPITULO", "fecha"])


def descargas_propias() -> dict[int, pd.Timestamp]:
    """Fecha en que este proyecto tiene el archivo de diciembre de cada año."""
    if not MANIFIESTO.exists():
        return {}
    out = {}
    with open(MANIFIESTO, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            p = r["ruta"].split("/")
            if len(p) == 4 and p[0] == "ejecucion" and p[2] == "12" \
                    and p[3] == "capitulo.csv":
                out[int(p[1])] = pd.Timestamp(r["modificado"])
    return out


def main() -> None:
    reg = Registro("extracciones_dipres", salida_dir=REP)
    if not ARCHIVO.exists():
        reg.info("extracciones", f"sin {ARCHIVO.name}: sin respuesta de DIPRES")
        reg.emitir()
        return
    e = extracciones()
    propias = descargas_propias()
    g = e.groupby(["anio", "PARTIDA", "CAPITULO"]).fecha.agg(["count", "min", "max"])
    g = g.reset_index()
    re = g[g["count"] > 1].copy()
    re["cierre"] = pd.to_datetime((re.anio + 1).astype(str) + "-01-31")
    re["dias_despues_cierre"] = (re["max"] - re.cierre).dt.days
    re["descarga_propia"] = re.anio.map(propias)
    re["despues_de_descarga"] = re["max"] > re.descarga_propia
    re.to_csv(REP / "extracciones_dipres_detalle.csv", index=False, encoding="utf-8-sig")

    filas = []
    for a, x in g.groupby("anio"):
        r = re[re.anio == a]
        tarde = r[r.dias_despues_cierre > 0]
        filas.append({
            "anio": a, "capitulos": len(x), "reextraidos": len(r),
            "reextraidos_despues_cierre": len(tarde),
            "max_dias_despues_cierre": int(tarde.dias_despues_cierre.max()) if len(tarde) else 0,
            "ultima_extraccion": x["max"].max().date(),
            "descarga_propia": propias.get(a),
            "reextraidos_despues_descarga": int(r.despues_de_descarga.sum()),
            "registro_completo": a >= 2019,
        })
    t = pd.DataFrame(filas)
    t.to_csv(REP / "extracciones_dipres.csv", index=False, encoding="utf-8-sig")
    print(t.to_string(index=False))

    tarde = re[re.dias_despues_cierre > 0]
    if len(tarde):
        peor = tarde.loc[tarde.dias_despues_cierre.idxmax()]
        reg.warn("reextraccion",
                 f"{len(tarde)} capítulos·año se re-extrajeron después del cierre "
                 f"(el mayor: {peor.anio} partida {peor.PARTIDA} capítulo "
                 f"{peor.CAPITULO}, {peor.dias_despues_cierre} días después)",
                 patron="re-extracción posterior al cierre")
    desp = re[re.despues_de_descarga]
    if len(desp):
        reg.warn("reextraccion",
                 f"{len(desp)} capítulos·año se re-extrajeron después de que este "
                 f"proyecto bajó el archivo de diciembre: volver a bajarlos con "
                 f"02_descargar.py --revisar-contenido",
                 patron="re-extracción posterior a la descarga")
    else:
        reg.ok("reextraccion", "ninguna re-extracción es posterior a las "
                               "descargas de este proyecto")
    reg.emitir()


if __name__ == "__main__":
    main()
