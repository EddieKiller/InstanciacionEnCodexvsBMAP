"""Publica una traza de App Server: copia saneada comprimida y versión legible.

Uso:
  python -I comparison/publicar_trazas.py ORIGEN.jsonl DESTINO --nombre principal \
      [--prohibidos lista-privada.txt] [--copia CHECKOUT --commit SHA] [--host NOMBRE_DEL_EQUIPO]

Escribe en DESTINO:
  NOMBRE.jsonl.gz   una línea por cada línea original, con la misma numeración
  NOMBRE.md         lectura cronológica: entradas, mensajes, comandos, cambios y agentes
  NOMBRE.json       hashes, conteos, tokens por hilo y sustituciones aplicadas

No publica nada si encuentra una credencial o un literal de la lista de prohibidos.
Los literales se comparan como palabras completas. Con --copia y --commit no se bloquean
los que ya estaban en el código o en las rutas entregadas al participante, porque no eran ocultos para él.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

# Eventos de la cuenta o del equipo. Se conserva la línea sin su contenido.
PRIVADOS = ("account/", "remoteControl/", "turn/moderationMetadata", "config/read", "getAuthStatus")
SUSTITUCIONES = [
    (re.compile(r"(?i)([a-z]:(?:\\+|/)users(?:\\+|/))[^\\/\"'\s:<>|]+"), r"\1USUARIO"),
    (re.compile(r"(?i)(/mnt/[a-z]/users/)[^/\"'\s]+"), r"\1USUARIO"),
    (re.compile(r"DESKTOP-[A-Z0-9]{5,}|LAPTOP-[A-Z0-9]{5,}"), "EQUIPO-LOCAL"),
]
CREDENCIALES = re.compile(
    r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}"
    r"|\bhf_[A-Za-z0-9]{20,}|\bAKIA[0-9A-Z]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    r"|\\?\"(?:access|refresh|id)_token\\?\"\s*:\s*\\?\"[^\"\\]{8,}|Bearer\s+[A-Za-z0-9._-]{20,}"
)
MAX_SALIDA = 2500


def huella(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def sanear_texto(texto: str, cuenta: Counter, extra: list) -> str:
    for patron, nuevo in SUSTITUCIONES + extra:
        texto, n = patron.subn(nuevo, texto)
        cuenta[nuevo.replace(r"\1", "")] += n
    return texto


def sanear_linea(linea: str, cuenta: Counter, extra: list) -> str:
    try:
        evento = json.loads(linea)
        carga = evento.get("payload", {})
        metodo = str(carga.get("method") or evento.get("request_method") or "")
    except (ValueError, AttributeError):
        return sanear_texto(linea, cuenta, extra)
    if metodo.startswith(PRIVADOS):
        evento["payload"] = {"method": metodo, "contenido_omitido": "datos de la cuenta o del equipo"}
        cuenta["eventos omitidos"] += 1
        linea = json.dumps(evento, ensure_ascii=False)
    return sanear_texto(linea, cuenta, extra)


def patron_literal(literal: str) -> str:
    return rf"(?<!\w){re.escape(literal)}(?!\w)"


def git(copia: Path, *args: str) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", "-C", str(copia), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode > 1:
        raise RuntimeError(f"No se pudo consultar la copia: {r.stderr.strip()}")
    return r


def visible(literal: str, copia: Path, commit: str, rutas: str) -> bool:
    """Indica si el literal está, como palabra completa, en el código o en las rutas que recibió el participante."""
    return (re.search(patron_literal(literal), rutas) is not None
            or git(copia, "grep", "-qwF", "-e", literal, commit, "--").returncode == 0)


def cerca(texto: str, lenguaje: str = "") -> str:
    marca = "`" * max(3, max((len(m) for m in re.findall(r"`+", texto)), default=0) + 1)
    return f"{marca}{lenguaje}\n{texto.rstrip()}\n{marca}"


def recortar(texto: str, linea: int) -> str:
    texto = texto.replace("\r\n", "\n")
    if len(texto) <= MAX_SALIDA:
        return texto
    medio = MAX_SALIDA // 2
    omitidos = len(texto) - 2 * medio
    return f"{texto[:medio]}\n[... {omitidos} caracteres omitidos; completo en la línea {linea} ...]\n{texto[-medio:]}"


def texto_de(contenido) -> str:
    return "\n\n".join(b.get("text", f"[{b.get('type')}]") for b in contenido or [] if isinstance(b, dict))


def leer(lineas: list[str]) -> tuple[list[str], dict, int]:
    hilos: dict[str, str] = {}
    tokens: dict[str, dict] = {}
    salida: list[str] = []
    ilegibles = 0

    def nombre(hilo: str | None) -> str:
        if not hilo:
            return "sin hilo"
        return hilos.setdefault(hilo, f"H{len(hilos) + 1}")

    for numero, linea in enumerate(lineas, 1):
        try:
            evento = json.loads(linea)
            carga = evento.get("payload") or {}
        except (ValueError, AttributeError):
            ilegibles += 1
            continue
        metodo, datos = carga.get("method"), carga.get("params") or {}
        hora = str(evento.get("captured_at", ""))[:19]
        if metodo == "thread/tokenUsage/updated":
            nombre(datos.get("threadId"))
            tokens[datos["threadId"]] = datos["tokenUsage"]["total"]
        elif metodo == "thread/start":
            instrucciones = datos.get("developerInstructions") or ""
            detalle = (f"{len(instrucciones)} caracteres, SHA-256 {huella(instrucciones.encode())}"
                       if instrucciones else "ninguna")
            salida.append(f"### Línea {numero} · {hora} · Inicio de sesión\n\n"
                          f"Modelo pedido: {datos.get('model') or 'el de la configuración'}. "
                          f"Instrucciones por developerInstructions: {detalle}.")
        elif metodo == "turn/completed":
            turno = datos.get("turn", {})
            error = turno.get("error")
            salida.append(f"### Línea {numero} · {hora} · {nombre(datos.get('threadId'))} · Fin del turno\n\n"
                          f"Estado: {turno.get('status')}. Duración: {(turno.get('durationMs') or 0) / 1000:.0f} s."
                          + (f" Error: {json.dumps(error, ensure_ascii=False)}" if error else ""))
        elif metodo == "item/completed":
            item = datos.get("item", {})
            tipo = item.get("type")
            cabeza = f"### Línea {numero} · {hora} · {nombre(datos.get('threadId'))}"
            if tipo == "userMessage":
                salida.append(f"{cabeza} · Entrada recibida\n\n{cerca(texto_de(item.get('content')))}")
            elif tipo == "agentMessage":
                salida.append(f"{cabeza} · Mensaje del agente\n\n{cerca(item.get('text', ''))}")
            elif tipo == "commandExecution":
                salida.append(f"{cabeza} · Comando, salida {item.get('exitCode')}\n\n"
                              f"{cerca(str(item.get('command', '')), 'sh')}\n\n"
                              f"{cerca(recortar(item.get('aggregatedOutput') or '(sin salida)', numero))}")
            elif tipo == "fileChange":
                partes = [f"`{c.get('path')}`\n\n{cerca(recortar(c.get('diff') or '', numero), 'diff')}"
                          for c in item.get("changes", [])]
                salida.append(f"{cabeza} · Cambio de archivos, {item.get('status')}\n\n" + "\n\n".join(partes))
            elif tipo == "collabAgentToolCall":
                destinos = ", ".join(nombre(h) for h in item.get("receiverThreadIds") or item.get("agentsStates") or {})
                salida.append(f"{cabeza} · Agentes, {item.get('tool')} · destino {destinos or 'sin destino'}"
                              f" · {item.get('status')}"
                              + (f"\n\n{cerca(item['prompt'])}" if item.get("prompt") else ""))
            elif tipo not in ("reasoning", None):
                salida.append(f"{cabeza} · {tipo}\n\n"
                              f"{cerca(recortar(json.dumps(item, ensure_ascii=False, indent=1), numero), 'json')}")
    return salida, {nombre(h): {"hilo": h, **t} for h, t in tokens.items()}, ilegibles


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("origen", type=Path)
    ap.add_argument("destino", type=Path)
    ap.add_argument("--nombre", default="principal")
    ap.add_argument("--host", action="append", default=[], help="otro literal que se sustituye por EQUIPO-LOCAL")
    ap.add_argument("--prohibidos", type=Path, help="un literal por línea; si aparece alguno, no se publica")
    ap.add_argument("--copia", type=Path, help="repositorio Git con el código entregado al participante")
    ap.add_argument("--commit", help="commit de esa copia, anterior a cualquier cambio del agente")
    args = ap.parse_args()
    if bool(args.copia) != bool(args.commit):
        ap.error("--copia y --commit se usan juntos")

    crudo = args.origen.read_bytes()
    extra = [(re.compile(re.escape(h), re.I), "EQUIPO-LOCAL") for h in args.host if h.strip()]
    cuenta: Counter = Counter()
    lineas = [sanear_linea(x, cuenta, extra) for x in crudo.decode("utf-8").split("\n")]
    if lineas and lineas[-1] == "":
        lineas.pop()
    limpio = ("\n".join(lineas) + "\n").encode("utf-8")

    fallas = [f"línea {i}: posible credencial" for i, x in enumerate(lineas, 1) if CREDENCIALES.search(x)]
    vetados, visibles = [], 0
    if args.prohibidos:
        lista = args.prohibidos.read_text(encoding="utf-8-sig").splitlines()
        vetados = list(dict.fromkeys(v.strip() for v in lista if v.strip()))
        if args.copia:
            rutas = git(args.copia, "ls-tree", "-r", "--name-only", args.commit).stdout
            ocultos = [v for v in vetados if not visible(v, args.copia, args.commit, rutas)]
            visibles, vetados = len(vetados) - len(ocultos), ocultos
        if vetados:
            busca = re.compile("|".join(patron_literal(v) for v in vetados))
            fallas += [f"línea {i}: literal prohibido" for i, x in enumerate(lineas, 1)
                       # En JSON, un salto o tabulación escapados quedan pegados a la palabra siguiente.
                       if busca.search(re.sub(r"\\+[nrt]", " ", x))]
    if fallas:
        print(f"NO PUBLICADA: {args.origen.name}", *fallas[:40], sep="\n  ", file=sys.stderr)
        return 1

    eventos, tokens, ilegibles = leer(lineas)
    args.destino.mkdir(parents=True, exist_ok=True)
    comprimido = gzip.compress(limpio, 9, mtime=0)
    (args.destino / f"{args.nombre}.jsonl.gz").write_bytes(comprimido)
    tabla = "\n".join(f"| {h} | {t['inputTokens']} | {t['cachedInputTokens']} | {t['outputTokens']} | {t['totalTokens']} |"
                      for h, t in tokens.items())
    (args.destino / f"{args.nombre}.md").write_text(
        f"# Traza legible · {args.nombre}\n\n"
        f"Generada desde `{args.nombre}.jsonl.gz`. Cada entrada indica la línea de ese archivo. "
        "El razonamiento interno del modelo no figura en el registro. Las horas están en UTC.\n\n"
        "| Hilo | Entrada | De ella, caché | Salida | Total |\n|---|---:|---:|---:|---:|\n"
        f"{tabla}\n\n" + "\n\n".join(eventos) + "\n", encoding="utf-8", newline="\n")
    (args.destino / f"{args.nombre}.json").write_text(json.dumps({
        "sha256_origen": huella(crudo), "sha256_saneado": huella(limpio), "lineas": len(lineas),
        "lineas_ilegibles": ilegibles, "sustituciones": dict(sorted(cuenta.items())), "tokens_por_hilo": tokens,
        "literales_revisados": len(vetados) + visibles, "literales_visibles_en_la_copia": visibles,
        "commit_de_la_copia": args.commit,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"{args.origen.name}: {len(lineas)} líneas, {len(comprimido)} bytes, "
          f"{sum(t['totalTokens'] for t in tokens.values())} tokens")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
