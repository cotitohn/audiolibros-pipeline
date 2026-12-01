"""Escape de rutas de Windows para el filtro ass/subtitles de FFmpeg."""

from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from audiolibros.ffmpeg import ejecutable_ffmpeg, escapar_ruta_filtro, filtro_ass


def test_unidad_de_windows_dentro_del_filtro() -> None:
    ruta = PureWindowsPath(r"C:\Users\Mauricio\Videos\cap 01.ass")
    assert escapar_ruta_filtro(ruta) == "C\\:/Users/Mauricio/Videos/cap 01.ass"
    assert filtro_ass(ruta) == "ass='C\\:/Users/Mauricio/Videos/cap 01.ass'"


def test_la_misma_ruta_llega_como_texto() -> None:
    assert escapar_ruta_filtro(r"C:\subs\cap.ass") == "C\\:/subs/cap.ass"


def test_comilla_simple_en_el_nombre() -> None:
    ruta = PureWindowsPath(r"D:\subs\l'audio.ass")
    assert escapar_ruta_filtro(ruta) == "D\\:/subs/l\\'audio.ass"


def test_fontsdir_y_ruta_sin_unidad() -> None:
    subtitulos = PureWindowsPath(r"C:\trabajo\subs\cap.ass")
    fuentes = PureWindowsPath(r"C:\trabajo\fonts")
    assert filtro_ass(subtitulos, fuentes) == (
        "ass='C\\:/trabajo/subs/cap.ass':fontsdir='C\\:/trabajo/fonts'"
    )
    assert escapar_ruta_filtro(PurePosixPath("subs/cap01.ass")) == "subs/cap01.ass"


def test_ejecutable_conserva_la_ruta_de_windows() -> None:
    assert ejecutable_ffmpeg("ffmpeg") == "ffmpeg"
    assert ejecutable_ffmpeg(r"  C:\ffmpeg\bin\ffmpeg.exe  ") == r"C:\ffmpeg\bin\ffmpeg.exe"
    with pytest.raises(ValueError, match="vacío"):
        ejecutable_ffmpeg("   ")


def test_scripts_de_windows_no_suponen_posix() -> None:
    raiz = Path(__file__).resolve().parents[1]
    bat = (raiz / "scripts" / "run.bat").read_text(encoding="utf-8")
    ps1 = (raiz / "scripts" / "run.ps1").read_text(encoding="utf-8")
    assert "audiolibros %*" in bat
    assert ".venv\\Scripts\\activate.bat" in bat
    assert "audiolibros @args" in ps1
    assert "Activate.ps1" in ps1
    assert "bin/activate" not in bat
    assert "bin/activate" not in ps1
