"""Validate and publish one closed run without exposing the private workspace."""

import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "comparison"))

from publicar_trazas import CREDENCIALES, patron_literal, sanear_texto, visible


REQUIRED = {"entradas", "trazas", "documentos", "respuestas-operador.csv", "proceso.json",
            "tokens.csv", "duracion.json", "config.toml", "herramientas.json", "entorno.json",
            "product.patch", "resultado.json"}
FIELDS = ("corrida", "intento", "tratamiento", "principal", "proceso_completo", "f2p", "f2p_total",
          "p2p", "p2p_total", "tokens", "duracion_activa_ms", "estado")
LIMIT = 50_000_000


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def checked_file(path):
    if path.is_symlink() or path.stat().st_size > LIMIT:
        raise ValueError(f"Enlace o tamaño superior a 50 MB en {path.name}")


def public_text(source, target, forbidden, checkout, commit):
    checked_file(source)
    data = source.read_text(encoding="utf-8-sig")
    data = sanear_texto(data, Counter(), [])
    if CREDENCIALES.search(data):
        raise ValueError(f"Posible credencial en {source.name}")
    for literal in forbidden:
        if re.search(patron_literal(literal), data) and (checkout is None or
                                                        not visible(literal, checkout, commit, "")):
            raise ValueError(f"Literal privado en {source.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(data, encoding="utf-8", newline="\n")


def traces(raw, dst, forbidden_file, checkout, commit, gaps, label):
    dst.mkdir(exist_ok=True)
    token_rows = {}
    for path in sorted(raw.glob("*.jsonl")):
        if path.is_symlink():
            raise ValueError("No se permite publicar una traza enlazada")
        args = [sys.executable, "-I", str(ROOT / "comparison/publicar_trazas.py"), str(path),
                str(dst), "--nombre", path.stem, "--prohibidos", str(forbidden_file)]
        if os.environ.get("COMPUTERNAME"):
            args.extend(["--host", os.environ["COMPUTERNAME"]])
        if checkout is not None and path.stem != "operador":
            args.extend(["--copia", str(checkout), "--commit", commit])
        output = subprocess.run(args, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if output.returncode == 1 and b"NO PUBLICADA:" in output.stderr:
            gaps[f"{label}/trazas/{path.stem}"] = "El publicador bloqueó la traza. Original privado."
            continue
        output.check_returncode()
        metadata = read_json(dst / f"{path.stem}.json")
        if metadata["sha256_origen"] != sha256(path):
            raise ValueError(f"Hash del original incorrecto para {path.stem}")
        for counters in metadata["tokens_por_hilo"].values():
            token_rows[path.stem, counters["hilo"]] = tuple(counters[name] for name in
                ("inputTokens", "cachedInputTokens", "outputTokens", "totalTokens"))
    return token_rows


def assemble(raw, destination, manifest, forbidden_file, bases):
    if not forbidden_file.is_file() or forbidden_file.resolve().is_relative_to(ROOT):
        raise ValueError("Se requiere una lista privada de literales fuera del repositorio")
    forbidden = set(filter(None, map(str.strip, forbidden_file.read_text(encoding="utf-8-sig").splitlines())))
    destination.mkdir(parents=True)
    gaps = manifest.setdefault("faltantes", {})
    for source in sorted(p for p in raw.iterdir() if re.fullmatch(r"(?:intento|falla)-[1-9][0-9]*", p.name)):
        target = destination / source.name
        target.mkdir()
        checkout, commit = bases.get(source.name, (None, None))
        token_rows = traces(source / "trazas", target / "trazas", forbidden_file, checkout, commit, gaps, source.name)
        allowed = REQUIRED - {"trazas"} if source.name.startswith("intento-") else {"motivo.json"}
        for name in allowed:
            path = source / name
            if path.is_dir():
                (target / name).mkdir()
                for child in sorted(path.rglob("*")):
                    if child.is_file():
                        public_text(child, target / child.relative_to(source), forbidden, checkout, commit)
            elif path.is_file():
                public_text(path, target / name, forbidden, checkout, commit)
            else:
                gaps.setdefault(f"{source.name}/{name}", "Archivo ausente al cerrar")
        if (target / "tokens.csv").is_file():
            with (target / "tokens.csv").open(encoding="utf-8", newline="") as stream:
                reported = {(r["sesion"], r["hilo"]): tuple(int(r[key]) for key in
                            ("entrada", "cache", "salida", "total")) for r in csv.DictReader(stream)}
            visible_traces = {p.stem for p in (target / "trazas").glob("*.json")}
            required_traces = {r.stem for r in (source / "trazas").glob("*.jsonl")}
            reported_traces = {key[0] for key in reported}
            if ({key: row for key, row in reported.items() if key[0] in visible_traces} != token_rows
                    or reported_traces - required_traces):
                raise ValueError(f"La traza y tokens.csv no coinciden en {source.name}")
            for name in required_traces - reported_traces:
                gaps.setdefault(f"{source.name}/tokens/{name}", "La traza no contiene un contador nativo.")
    write_json(destination / "corrida.json", manifest)
    for path in destination.rglob("*"):
        if path.is_file():
            checked_file(path)


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout.strip()


def publish(raw, manifest, forbidden_file, bases, rows, *, statement=None):
    label, run = manifest["tarea"], manifest["corrida"]
    if label != "piloto" and not re.fullmatch(r"t[1-8]", label):
        raise ValueError("Etiqueta de tarea inválida")
    if not re.fullmatch(rf"v2-{label}-[1-6]-(?:core|bmad-completo|bmad-build)", run):
        raise ValueError("Identificador de corrida inválido")
    branch = f"evidencia-v2-{label}"
    git(ROOT, "fetch", "origin")
    known = git(ROOT, "branch", "--list", "--remotes", f"origin/{branch}")
    with tempfile.TemporaryDirectory(prefix="v2-publicacion-", dir=raw.parent) as temp:
        tree = Path(temp) / "git"
        git(ROOT, "worktree", "add", "--detach", str(tree), f"origin/{branch}" if known else "origin/main")
        try:
            evidence = tree / "comparison-v2/evidence"
            assemble(raw, evidence / label / run, manifest, forbidden_file, bases)
            if statement and label != "piloto":
                shared = evidence / label / "enunciado.md"
                if not shared.exists():
                    literals = forbidden_file.read_text(encoding="utf-8-sig").splitlines()
                    public_text(statement, shared, [value for value in literals if value.strip()], None, None)
                elif shared.read_bytes() != statement.read_bytes():
                    raise ValueError("El enunciado no coincide con el de las otras corridas")
            summary = evidence / "resumen.csv"
            previous = []
            if summary.exists():
                with summary.open(encoding="utf-8", newline="") as stream:
                    previous = list(csv.DictReader(stream))
            write_csv(summary, FIELDS, [*previous, *rows])
            index = evidence / "INDICE.md"
            lines = ["# Evidencia del segundo experimento", ""]
            for item in sorted(evidence.glob("*/v2-*/corrida.json")):
                record = read_json(item)
                lines.append(f"- [{item.parent.name}]({item.relative_to(evidence).as_posix()}) — {record['estado']}")
            index.write_text("\n".join(lines) + "\n", encoding="utf-8")
            git(tree, "add", "--", "comparison-v2/evidence")
            changed = git(tree, "diff", "--cached", "--name-only").splitlines()
            if not changed or any(not name.startswith("comparison-v2/evidence/") for name in changed):
                raise ValueError("El commit de evidencia toca una ruta inesperada")
            git(tree, "commit", "-m", f"Publica evidencia de {run}")
            git(tree, "push", "origin", f"HEAD:refs/heads/{branch}")
        finally:
            # The worktree is disposable staging; all originals remain outside it.
            git(ROOT, "worktree", "remove", "--force", str(tree))
