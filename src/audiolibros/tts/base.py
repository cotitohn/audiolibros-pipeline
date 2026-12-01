"""Interfaz del adaptador de voz.

El modelo real de Mauricio todavía no está definido. El resto del programa
solo depende de estos cuatro métodos.
"""

from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class TTSAdapter(Protocol):
    def preparar(self) -> None:
        """Carga el modelo o arranca el servidor local."""

    def sintetizar(self, texto: str, salida_wav: Path, voz: str) -> None:
        """Escribe un WAV mono con la narración de ``texto``."""

    def liberar(self) -> None:
        """Descarga el modelo o para el servidor y libera la memoria."""

    def info(self) -> dict[str, Any]:
        """Nombre, versión y sample rate. El modelo real puede no existir."""
