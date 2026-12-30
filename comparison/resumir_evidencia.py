"""Genera resumen.csv e INDICE.md desde la evidencia publicada. Ejecutar desde la raíz del repositorio."""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

RAIZ = Path("comparison/evidence")
FORMAL = RAIZ / "formal"
PAUSA_MINIMA_S = 300  # un silencio mayor a cinco minutos se cuenta como pausa


def leer(ruta: Path) -> list[dict]:
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def minutos(corrida: Path) -> tuple[float, float]:
    eventos = json.loads((corrida / "traza-resumida.json").read_text(encoding="utf-8"))["events"]
    horas = sorted(datetime.fromisoformat(e["utc"].replace("Z", "+00:00")) for e in eventos)
    saltos = [(b - a).total_seconds() for a, b in zip(horas, horas[1:])]
    return sum(saltos) / 60, sum(s for s in saltos if s <= PAUSA_MINIMA_S) / 60


def millones(n: int) -> str:
    return f"{n / 1e6:.2f} M".replace(".", ",")


def enlace(ruta: Path, texto: str) -> str:
    return f"[{texto}]({ruta.relative_to(RAIZ).as_posix()})" if ruta.exists() else "falta"


def main() -> None:
    corridas = json.loads((FORMAL / "corridas.json").read_text(encoding="utf-8"))
    puntajes = {Path(r["evidencia"]).parent.name: r for r in leer(Path("comparison/ejecuciones.csv"))}
    tokens = {r["ejecucion"]: r for r in leer(FORMAL / "tokens/por-ejecucion.csv")}
    filas, tabla = [], []
    for c in corridas:
        rid, dir_ = c["run_id"], RAIZ / c["run_id"]
        p, t = puntajes[rid], tokens[rid]
        entrada, cache, salida = (int(t[k]) for k in ("entrada_observada", "entrada_cache_observada", "salida_observada"))
        pared, activos = minutos(dir_)
        filas.append({
            "bloque": c["bloque"], "orden": c["orden"], "sistema": c["sistema"], "run_id": rid,
            "f2p_ok": p["F2P_ok"], "f2p_total": p["F2P_total"], "p2p_ok": p["P2P_ok"], "p2p_total": p["P2P_total"],
            "tokens_entrada": entrada, "tokens_entrada_cache": cache, "tokens_salida": salida,
            "tokens_total": entrada + salida, "tokens_sin_cache_mas_salida": entrada - cache + salida,
            "hilos": t["hilos_con_total"], "minutos_pared": f"{pared:.1f}", "minutos_sin_pausas": f"{activos:.1f}",
        })
        entrada_core = FORMAL / "instrucciones-core" / f"{rid}.md"
        extra = f" · {enlace(entrada_core, 'instrucciones')}" if c["sistema"] == "Core-V1" else ""
        revision = (f" · revisión separada: {enlace(dir_ / 'traza/revision.md', 'legible')}"
                    if (dir_ / "traza-revision-resumida.json").exists() else "")
        tabla.append(
            f"| {c['bloque']}.{c['orden']} | {c['sistema']} | {enlace(FORMAL / c['bloque'] / 'enunciado.md', 'enunciado')}"
            f" · {enlace(dir_ / 'entrada.json', 'primer turno')}{extra} | {millones(entrada + salida)} | {f'{activos:.1f}'.replace('.', ',')}"
            f" | {p['F2P_ok']}/{p['F2P_total']} | {p['P2P_ok']}/{p['P2P_total']} | {enlace(dir_ / 'product.patch', 'cambio')}"
            f" | {enlace(dir_ / 'traza-resumida.json', 'resumida')} | {enlace(dir_ / 'traza/principal.md', 'legible')}"
            f" · {enlace(dir_ / 'traza/principal.jsonl.gz', 'completa')}{revision} |")
    with (FORMAL / "resumen.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(filas)

    descartes = []
    for d in sorted(p for p in (RAIZ / "descartados").iterdir() if p.is_dir()):
        t = tokens[d.name]
        res = d / "posterior/resultado.json"
        f2p = "sin evaluar"
        if res.exists():
            n = json.loads(res.read_text(encoding="utf-8"))["test_counts"]["fail_to_pass"]
            f2p = f"{n['passed']}/{n['passed'] + n['failed']}, evaluado después"
        total = int(t["entrada_observada"]) + int(t["salida_observada"])
        descartes.append(f"| {d.name} | {millones(total)} | {f2p} | {enlace(d / 'motivo-y-decision.json', 'motivo')}"
                         f" | {enlace(d / 'traza/principal.md', 'legible')} · {enlace(d / 'traza/principal.jsonl.gz', 'completa')} |")
    completas = sum((RAIZ / c["run_id"] / "traza/principal.jsonl.gz").exists() for c in corridas)
    (RAIZ / "INDICE.md").write_text(f"""# Índice de la evidencia del primer experimento

Este archivo se genera con `python comparison/resumir_evidencia.py`. Los resultados oficiales están en
[ejecuciones.csv](../ejecuciones.csv) y no cambian con este índice.

## Ejecuciones válidas

F2P son las pruebas de la funcionalidad pedida y P2P las de lo que ya funcionaba. Los tokens suman entrada y salida
de todos los hilos del tratamiento, incluida la entrada leída desde caché. Los minutos descuentan los silencios de más
de cinco minutos entre eventos de la traza resumida.

| Fila | Sistema | Qué recibió | Tokens | Minutos | F2P | P2P | Resultado | Traza | Traza completa |
|---|---|---|---:|---:|---:|---:|---|---|---|
{chr(10).join(tabla)}

Trazas completas publicadas: {completas} de {len(corridas)}. Donde dice «falta», el original sigue en el equipo donde se ejecutó. El [encargo para el agente local](../COMPLETAR_EVIDENCIA.md)
indica cómo publicarlo.

Todas las cifras, con la caché por separado, están en [resumen.csv](formal/resumen.csv). El consumo de cada agente está en
[por-hilo.csv](formal/tokens/por-hilo.csv).

## Intentos descartados

Estos intentos no forman parte de los resultados. Se publican para que se vea cuántas veces hubo que repetir y por qué.

| Intento | Tokens | F2P | Motivo | Traza |
|---|---:|---|---|---|
{chr(10).join(descartes)}

## Operador

- [Instrucciones que recibió el operador](formal/operador/instrucciones.md) y [documento de T1](../OPERAR_T1.md)
- [Las 27 respuestas del operador a los tratamientos](formal/operador/respuestas.csv)
- [Tokens del operador por tarea](formal/tokens/operador.csv). No se pueden asignar a una ejecución.

## Otros datos

- [Clasificación de las fallas F2P](formal/fallas-f2p-clasificadas.csv), sin nombres de pruebas
- [Pausas de Core-V1](formal/pausas-core.csv)
- [Cómo se conservaron los intentos descartados](descartados/informe-preservacion.md)

## Qué no se publica

No se publican credenciales, datos de la cuenta, la solución de referencia, los nombres de las pruebas ocultas ni los
informes del evaluador que los contienen. En las trazas se reemplazaron el nombre de usuario y el del equipo. Los eventos
de la cuenta conservan su línea, pero no su contenido.
""", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
