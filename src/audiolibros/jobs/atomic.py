"""Escritura que no deja el archivo final a medias."""

from pathlib import Path


def escribir_atomico(ruta: Path, contenido: bytes) -> None:
    """Escribe ``ruta.name.tmp`` y lo renombra al terminar.

    Si el proceso se corta durante la escritura, el archivo final anterior
    sigue intacto o no llega a aparecer.
    """
    if not isinstance(contenido, bytes):
        raise TypeError("escribir_atomico recibe bytes.")
    destino = Path(ruta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.parent / f"{destino.name}.tmp"
    try:
        temporal.write_bytes(contenido)
        temporal.replace(destino)
    except Exception:
        temporal.unlink(missing_ok=True)
        raise
