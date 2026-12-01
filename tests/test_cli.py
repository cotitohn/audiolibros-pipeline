"""CLI: ayuda, status y comandos pendientes de la fase 1."""

import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from audiolibros.cli import MENSAJE_PENDIENTE, app
from audiolibros.jobs import Estado, RegistroTrabajos

runner = CliRunner()


def _config(tmp_path: Path) -> Path:
    ruta = tmp_path / "config.yaml"
    ruta.write_text('work_dir: "work"\nidioma: "es"\ntts:\n  adaptador: "fake"\n', encoding="utf-8")
    return ruta


def test_help_muestra_los_comandos_previstos() -> None:
    resultado = runner.invoke(app, ["--help"])
    assert resultado.exit_code == 0
    for nombre in ("ingest", "status", "run", "qa"):
        assert nombre in resultado.stdout


def test_modulo_help() -> None:
    raiz = Path(__file__).resolve().parents[1]
    entorno = os.environ.copy()
    entorno["PYTHONPATH"] = str(raiz / "src")
    resultado = subprocess.run(
        [sys.executable, "-m", "audiolibros", "--help"],
        check=False,
        capture_output=True,
        text=True,
        env=entorno,
        cwd=raiz,
    )
    assert resultado.returncode == 0, resultado.stderr
    for nombre in ("ingest", "status", "run", "qa"):
        assert nombre in resultado.stdout


def test_ejecutable_instalado_muestra_ayuda() -> None:
    carpeta = Path(sys.executable).parent
    nombre = "audiolibros.exe" if sys.platform == "win32" else "audiolibros"
    ejecutable = carpeta / nombre
    if not ejecutable.is_file():
        encontrado = shutil.which(nombre)
        assert encontrado is not None, "Instala el proyecto con: python -m pip install -e '.[dev]'"
        ejecutable = Path(encontrado)
    resultado = subprocess.run(
        [os.fspath(ejecutable), "--help"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert resultado.returncode == 0, resultado.stderr
    for nombre in ("ingest", "status", "run", "qa"):
        assert nombre in resultado.stdout


def test_comandos_pendientes_salen_distinto_de_cero() -> None:
    for argumentos in (
        ["ingest"],
        ["ingest", "libro.epub", "--fuente", "gutenberg", "--licencia", "dominio-publico"],
        ["run"],
        ["run", "quijote", "--capitulo", "1", "--hasta", "render"],
        ["qa"],
        ["qa", "quijote"],
    ):
        resultado = runner.invoke(app, argumentos)
        assert resultado.exit_code == 1
        assert resultado.stdout.strip() == MENSAJE_PENDIENTE


def test_status_sin_libros(tmp_path: Path) -> None:
    work = tmp_path / "work"
    resultado = runner.invoke(
        app,
        ["--config", str(_config(tmp_path)), "status", "--work-dir", str(work)],
    )
    assert resultado.exit_code == 0
    assert "No hay libros registrados." in resultado.stdout
    assert (work / "jobs.db").is_file()


def test_status_muestra_el_libro_y_reanuda(tmp_path: Path) -> None:
    work = tmp_path / "work"
    db = work / "jobs.db"
    with RegistroTrabajos(db) as registro:
        libro = registro.agregar_libro("quijote", "Don Quijote", "Cervantes")
        capitulo = registro.agregar_capitulo(libro.id, 1, "Capítulo primero")
        registro.agregar_fragmento(capitulo.id, 1, "hash-texto", "hash-voz")
        registro.guardar_etapa(
            libro_id=libro.id,
            capitulo_id=capitulo.id,
            etapa="tts",
            estado=Estado.EN_PROCESO.value,
            entrada_hash="hash-1",
        )
        registro.agregar_subida(
            capitulo.id,
            "largo",
            estado=Estado.HECHO.value,
            video_id="abc123",
            privacidad="private",
        )
    resultado = runner.invoke(
        app,
        [
            "--config",
            str(_config(tmp_path)),
            "status",
            "--libro",
            "quijote",
            "--work-dir",
            str(work),
        ],
    )
    assert resultado.exit_code == 0, resultado.stderr
    texto = resultado.stdout
    assert "quijote — Don Quijote — Cervantes" in texto
    assert "derechos: derechos_pendientes" in texto
    assert "1. Capítulo primero: pendiente" in texto
    assert "tts, capítulo 1: pendiente" in texto
    assert "pendiente=1" in texto
    assert "video abc123" in texto
    assert "privacidad private" in texto
    with sqlite3.connect(db) as conexion:
        estado = conexion.execute("SELECT estado FROM etapas").fetchone()
    assert estado is not None
    assert estado[0] == "pendiente"


def test_status_libro_desconocido(tmp_path: Path) -> None:
    work = tmp_path / "work"
    resultado = runner.invoke(
        app,
        [
            "--config",
            str(_config(tmp_path)),
            "status",
            "--libro",
            "no-esta",
            "--work-dir",
            str(work),
        ],
    )
    assert resultado.exit_code == 1
    assert "no-esta" in resultado.stderr


def test_configuracion_desconocida(tmp_path: Path) -> None:
    ruta = tmp_path / "mala.yaml"
    ruta.write_text("esto_no_existe: 1\n", encoding="utf-8")
    resultado = runner.invoke(app, ["--config", str(ruta), "status"])
    assert resultado.exit_code == 1
    assert "No se pudo cargar la configuración" in resultado.stderr
