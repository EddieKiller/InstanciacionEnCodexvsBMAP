import gzip
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "comparison/publicar_trazas.py"


def publicar(tmp_path, texto, prohibidos, copia=None):
    origen, lista, destino = tmp_path / "o.jsonl", tmp_path / "p.txt", tmp_path / "d"
    evento = {"payload": {"method": "item/completed", "params": {"item": {
        "type": "commandExecution", "command": "cat", "exitCode": 0, "aggregatedOutput": texto}}}}
    origen.write_text(json.dumps(evento) + "\n", encoding="utf-8")
    lista.write_text("\n".join(prohibidos), encoding="utf-8")
    extra = ["--copia", str(copia), "--commit", "HEAD"] if copia else []
    r = subprocess.run([sys.executable, "-I", str(SCRIPT), str(origen), str(destino),
                        "--prohibidos", str(lista), *extra], capture_output=True, text=True, encoding="utf-8")
    return r, destino


def repo(tmp_path, contenido):
    copia = tmp_path / "copia"
    copia.mkdir()
    (copia / "test_a.py").write_text(contenido, encoding="utf-8")
    for c in (["init", "-q"], ["add", "."], ["-c", "user.name=x", "-c", "user.email=x@localhost",
                                           "-c", "commit.gpgsign=false", "commit", "-qm", "base"]):
        subprocess.run(["git", "-C", str(copia), *c], check=True)
    return copia


def test_bloquea_literal_oculto_sin_revelarlo(tmp_path):
    r, destino = publicar(tmp_path, "x\ntest_oculto PASSED", ["test_oculto"])
    assert r.returncode == 1 and not destino.exists()
    assert "test_oculto" not in r.stdout + r.stderr


def test_no_confunde_un_nombre_mas_largo(tmp_path):
    r, _ = publicar(tmp_path, "def test_log_scale(): pass", ["test_log"])
    assert r.returncode == 0


def test_permite_lo_visible_en_la_copia_y_bloquea_el_resto(tmp_path):
    copia = repo(tmp_path, "def test_visible(): pass\n")
    r, destino = publicar(tmp_path, "test_visible", ["test_visible", "test_oculto"], copia)
    assert r.returncode == 0
    meta = json.loads((destino / "principal.json").read_text(encoding="utf-8"))
    assert (meta["literales_revisados"], meta["literales_visibles_en_la_copia"]) == (2, 1)
    assert gzip.decompress((destino / "principal.jsonl.gz").read_bytes())


def test_lo_que_agrega_el_agente_no_cuenta_como_visible(tmp_path):
    copia = repo(tmp_path, "pass\n")
    (copia / "test_a.py").write_text("def test_oculto(): pass\n", encoding="utf-8")
    r, _ = publicar(tmp_path, "test_oculto", ["test_oculto"], copia)
    assert r.returncode == 1


def test_permite_un_nombre_de_archivo_de_la_copia(tmp_path):
    copia = repo(tmp_path, "pass\n")
    r, _ = publicar(tmp_path, "./tests/test_a.py", ["test_a"], copia)
    assert r.returncode == 0


def test_bloquea_credencial(tmp_path):
    r, _ = publicar(tmp_path, "ghp_" + "a" * 36, [])
    assert r.returncode == 1
