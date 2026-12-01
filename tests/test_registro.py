"""Registro SQLite: esquema, reanudación, idempotencia y subidas."""

import sqlite3
from pathlib import Path

import pytest

from audiolibros.jobs import (
    ESTADOS,
    Estado,
    RegistroTrabajos,
    escribir_atomico,
    hash_entrada,
)

_COLUMNAS = {
    "libros": ["id", "slug", "titulo", "autor", "estado_derechos", "creado"],
    "capitulos": ["id", "libro_id", "numero", "titulo", "estado"],
    "fragmentos": [
        "id",
        "capitulo_id",
        "orden",
        "texto_hash",
        "config_hash",
        "estado",
        "intentos",
        "duracion_s",
        "error",
    ],
    "etapas": [
        "id",
        "libro_id",
        "capitulo_id",
        "etapa",
        "estado",
        "entrada_hash",
        "salida_ruta",
        "inicio",
        "fin",
        "error",
    ],
    "subidas": [
        "id",
        "capitulo_id",
        "tipo",
        "video_id",
        "privacidad",
        "publish_at",
        "estado",
    ],
}


def _columnas(ruta: Path, tabla: str) -> list[str]:
    with sqlite3.connect(ruta) as conexion:
        filas = conexion.execute(f"PRAGMA table_info({tabla})").fetchall()
    return [str(fila[1]) for fila in filas]


def _estado_etapa(ruta: Path) -> str:
    with sqlite3.connect(ruta) as conexion:
        fila = conexion.execute("SELECT estado FROM etapas").fetchone()
    assert fila is not None
    return str(fila[0])


def test_esquema_de_la_seccion_8(tmp_path: Path) -> None:
    ruta = tmp_path / "jobs.db"
    with RegistroTrabajos(ruta):
        pass
    with sqlite3.connect(ruta) as conexion:
        tablas = {
            str(fila[0])
            for fila in conexion.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert set(_COLUMNAS) <= tablas
    for tabla, columnas in _COLUMNAS.items():
        assert _columnas(ruta, tabla) == columnas


def test_libro_capitulo_y_fragmento(tmp_path: Path) -> None:
    with RegistroTrabajos(tmp_path / "jobs.db") as registro:
        libro = registro.agregar_libro("quijote", "Don Quijote", "Cervantes")
        assert libro.estado_derechos == "derechos_pendientes"
        assert libro.creado
        capitulo = registro.agregar_capitulo(libro.id, 1, "Capítulo primero")
        fragmento = registro.agregar_fragmento(
            capitulo.id,
            orden=1,
            texto_hash="abc",
            config_hash="voz",
        )
        fragmento = registro.actualizar_fragmento(
            fragmento.id,
            estado=Estado.HECHO.value,
            intentos=1,
            duracion_s=1.5,
        )
        assert registro.obtener_libro_por_slug("quijote") == libro
        assert registro.listar_capitulos(libro.id) == [capitulo]
        assert fragmento.estado == "hecho"
        assert fragmento.duracion_s == 1.5
        assert registro.contar_fragmentos(libro.id)["hecho"] == 1
        assert registro.contar_fragmentos(libro.id)["pendiente"] == 0


def test_rechaza_datos_invalidos(tmp_path: Path) -> None:
    with RegistroTrabajos(tmp_path / "jobs.db") as registro:
        libro = registro.agregar_libro("quijote", "Don Quijote", "Cervantes")
        with pytest.raises(ValueError, match="slug"):
            registro.agregar_libro("quijote", "Otro", "Otro")
        with pytest.raises(ValueError, match="vacío"):
            registro.agregar_libro("  ", "Otro", "Otro")
        capitulo = registro.agregar_capitulo(libro.id, 1, "Uno")
        with pytest.raises(ValueError, match="capítulo"):
            registro.agregar_capitulo(libro.id, 1, "Repetido")
        with pytest.raises(ValueError, match="Estado"):
            registro.agregar_capitulo(libro.id, 2, "Dos", estado="publico")
        registro.agregar_fragmento(capitulo.id, 1, "a", "b")
        with pytest.raises(ValueError, match="fragmento"):
            registro.agregar_fragmento(capitulo.id, 1, "c", "d")
        with pytest.raises(ValueError, match="libro"):
            registro.agregar_capitulo(999, 1, "Huérfano")


def test_reanudar_pasa_en_proceso_a_pendiente(tmp_path: Path) -> None:
    ruta = tmp_path / "jobs.db"
    with RegistroTrabajos(ruta) as registro:
        libro = registro.agregar_libro("quijote", "Don Quijote", "Cervantes")
        capitulo = registro.agregar_capitulo(libro.id, 1, "Uno")
        registro.guardar_etapa(
            libro_id=libro.id,
            capitulo_id=capitulo.id,
            etapa="tts",
            estado=Estado.EN_PROCESO.value,
            entrada_hash="hash-1",
            inicio="2026-12-01T00:00:00+00:00",
        )
        assert registro.obtener_etapa(libro.id, capitulo.id, "tts").estado == "en_proceso"  # type: ignore[union-attr]
    assert _estado_etapa(ruta) == "en_proceso"
    with RegistroTrabajos(ruta) as registro:
        etapa = registro.obtener_etapa(libro.id, capitulo.id, "tts")
        assert etapa is not None
        assert etapa.estado == "pendiente"
        assert etapa.entrada_hash == "hash-1"


def test_reanudar_no_toca_lo_hecho(tmp_path: Path) -> None:
    ruta = tmp_path / "jobs.db"
    with RegistroTrabajos(ruta) as registro:
        libro = registro.agregar_libro("quijote", "Don Quijote", "Cervantes")
        registro.guardar_etapa(
            libro_id=libro.id,
            capitulo_id=None,
            etapa="derechos",
            estado=Estado.HECHO.value,
            entrada_hash="hash-ok",
        )
    with RegistroTrabajos(ruta) as registro:
        etapa = registro.obtener_etapa(libro.id, None, "derechos")
        assert etapa is not None
        assert etapa.estado == "hecho"


def test_idempotencia_por_hash_y_archivo(tmp_path: Path) -> None:
    salida = tmp_path / "cap01.wav"
    salida.write_bytes(b"RIFF")
    resumen = hash_entrada("En un lugar de la Mancha", "narrador_1", "24000")
    with RegistroTrabajos(tmp_path / "jobs.db") as registro:
        libro = registro.agregar_libro("quijote", "Don Quijote", "Cervantes")
        capitulo = registro.agregar_capitulo(libro.id, 1, "Uno")
        assert (
            registro.debe_saltarse(libro.id, capitulo.id, "tts", resumen, salida) is False
        )
        registro.guardar_etapa(
            libro_id=libro.id,
            capitulo_id=capitulo.id,
            etapa="tts",
            estado=Estado.HECHO.value,
            entrada_hash=resumen,
            salida_ruta=salida,
        )
        assert registro.debe_saltarse(libro.id, capitulo.id, "tts", resumen, salida) is True
        assert (
            registro.debe_saltarse(libro.id, capitulo.id, "tts", "otro-hash", salida) is False
        )
        otra = tmp_path / "otra.wav"
        otra.write_bytes(b"RIFF")
        assert registro.debe_saltarse(libro.id, capitulo.id, "tts", resumen, otra) is False
        salida.unlink()
        assert registro.debe_saltarse(libro.id, capitulo.id, "tts", resumen, salida) is False


def test_hash_cambia_si_cambia_una_parte() -> None:
    assert hash_entrada("a", "b") == hash_entrada("a", "b")
    assert hash_entrada("a", "b") != hash_entrada("a", "c")
    assert hash_entrada("ab") != hash_entrada("a", "b")
    with pytest.raises(ValueError):
        hash_entrada()


def test_etapa_de_libro_y_de_capitulo_no_chocan(tmp_path: Path) -> None:
    with RegistroTrabajos(tmp_path / "jobs.db") as registro:
        libro = registro.agregar_libro("quijote", "Don Quijote", "Cervantes")
        capitulo = registro.agregar_capitulo(libro.id, 1, "Uno")
        registro.guardar_etapa(
            libro_id=libro.id,
            capitulo_id=None,
            etapa="tts",
            estado="pendiente",
        )
        registro.guardar_etapa(
            libro_id=libro.id,
            capitulo_id=capitulo.id,
            etapa="tts",
            estado="hecho",
            entrada_hash="abc",
        )
        otra_vez = registro.guardar_etapa(
            libro_id=libro.id,
            capitulo_id=capitulo.id,
            etapa="tts",
            estado="fallido",
            entrada_hash="abc",
            error="se cortó",
        )
        assert len(registro.listar_etapas(libro.id)) == 2
        assert otra_vez.estado == "fallido"
        assert otra_vez.error == "se cortó"
        otro_libro = registro.agregar_libro("otro", "Otro", "Alguien")
        with pytest.raises(ValueError, match="no pertenece"):
            registro.guardar_etapa(
                libro_id=otro_libro.id,
                capitulo_id=capitulo.id,
                etapa="tts",
                estado="pendiente",
            )


def test_no_sube_dos_veces(tmp_path: Path) -> None:
    with RegistroTrabajos(tmp_path / "jobs.db") as registro:
        libro = registro.agregar_libro("quijote", "Don Quijote", "Cervantes")
        capitulo = registro.agregar_capitulo(libro.id, 1, "Uno")
        assert registro.puede_subir(capitulo.id, "largo") is True
        registro.agregar_subida(capitulo.id, "largo", estado=Estado.FALLIDO.value)
        assert registro.puede_subir(capitulo.id, "largo") is True
        registro.agregar_subida(
            capitulo.id,
            "largo",
            estado=Estado.HECHO.value,
            video_id="abc123",
            privacidad="private",
        )
        assert registro.puede_subir(capitulo.id, "largo") is False
        assert registro.puede_subir(capitulo.id, "short") is True
        assert registro.listar_subidas(libro.id)[1].video_id == "abc123"


def test_estados_del_plan() -> None:
    assert ESTADOS == {
        "pendiente",
        "en_proceso",
        "hecho",
        "fallido",
        "revision_manual",
    }


def test_escritura_atomica(tmp_path: Path) -> None:
    destino = tmp_path / "anidado" / "nota.txt"
    escribir_atomico(destino, b"hola")
    assert destino.read_bytes() == b"hola"
    assert not (destino.parent / "nota.txt.tmp").exists()
    escribir_atomico(destino, "adiós".encode())
    assert destino.read_bytes() == "adiós".encode()
    with pytest.raises(TypeError):
        escribir_atomico(destino, "texto")  # type: ignore[arg-type]
