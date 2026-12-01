"""Rutas para FFmpeg, sin llamar todavía al programa.

El ejecutable se guarda como texto (ffmpeg_path) y se pasa a subprocess como
un solo argumento, sin shell. El filtro ass/subtitles pide otro escapado:
FFmpeg corta las opciones con ':' y trata '\\' como escape, así que una ruta
de Windows como C:\\subs\\cap.ass no puede entrar tal cual.
"""

from pathlib import PurePath, PurePosixPath, PureWindowsPath


def ejecutable_ffmpeg(ruta: str) -> str:
    """Devuelve el ffmpeg configurado, sin comillas de shell.

    El valor por defecto es ``ffmpeg`` (se busca en el PATH). En la laptop
    puede ser la ruta de ffmpeg.exe.
    """
    if not isinstance(ruta, str):
        raise TypeError("ffmpeg_path tiene que ser texto.")
    texto = ruta.strip()
    if texto == "":
        raise ValueError(
            "ffmpeg_path está vacío. El valor por defecto es ffmpeg, en el PATH."
        )
    return texto


def escapar_ruta_filtro(ruta: PurePath | str) -> str:
    """Escapa una ruta para usarla dentro del filtro ``ass`` o ``subtitles``.

    Primero se escribe con barras que FFmpeg acepta también en Windows.
    Después se escapan la barra invertida, los dos puntos y la comilla simple.
    Los dos puntos de la unidad (C:) dejarían de separar el filtro y sus opciones.
    """
    texto = _a_posix(ruta)
    return texto.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def filtro_ass(subtitulos: PurePath | str, fontsdir: PurePath | str | None = None) -> str:
    """Arma la opción de filtro, con la ruta ya escapada y entre comillas."""
    valor = f"ass='{escapar_ruta_filtro(subtitulos)}'"
    if fontsdir is None:
        return valor
    return f"{valor}:fontsdir='{escapar_ruta_filtro(fontsdir)}'"


def _a_posix(ruta: PurePath | str) -> str:
    if isinstance(ruta, PurePath):
        return ruta.as_posix()
    texto = str(ruta)
    if "\\" in texto or (len(texto) >= 2 and texto[1] == ":"):
        return PureWindowsPath(texto).as_posix()
    return PurePosixPath(texto).as_posix()
