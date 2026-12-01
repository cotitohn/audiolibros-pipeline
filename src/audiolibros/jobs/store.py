"""Registro SQLite de trabajos.

El esquema es el de la sección 8 del plan. Al abrir el archivo, cualquier
etapa que haya quedado en ``en_proceso`` vuelve a ``pendiente``.
"""

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path


class Estado(StrEnum):
    PENDIENTE = "pendiente"
    EN_PROCESO = "en_proceso"
    HECHO = "hecho"
    FALLIDO = "fallido"
    REVISION_MANUAL = "revision_manual"


ESTADOS = frozenset(estado.value for estado in Estado)

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS libros (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    titulo TEXT NOT NULL,
    autor TEXT NOT NULL,
    estado_derechos TEXT NOT NULL,
    creado TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS capitulos (
    id INTEGER PRIMARY KEY,
    libro_id INTEGER NOT NULL REFERENCES libros(id),
    numero INTEGER NOT NULL,
    titulo TEXT NOT NULL,
    estado TEXT NOT NULL CHECK (
        estado IN ('pendiente', 'en_proceso', 'hecho', 'fallido', 'revision_manual')
    ),
    UNIQUE (libro_id, numero)
);

CREATE TABLE IF NOT EXISTS fragmentos (
    id INTEGER PRIMARY KEY,
    capitulo_id INTEGER NOT NULL REFERENCES capitulos(id),
    orden INTEGER NOT NULL,
    texto_hash TEXT NOT NULL,
    config_hash TEXT NOT NULL,
    estado TEXT NOT NULL CHECK (
        estado IN ('pendiente', 'en_proceso', 'hecho', 'fallido', 'revision_manual')
    ),
    intentos INTEGER NOT NULL DEFAULT 0,
    duracion_s REAL,
    error TEXT,
    UNIQUE (capitulo_id, orden)
);

CREATE TABLE IF NOT EXISTS etapas (
    id INTEGER PRIMARY KEY,
    libro_id INTEGER NOT NULL REFERENCES libros(id),
    capitulo_id INTEGER REFERENCES capitulos(id),
    etapa TEXT NOT NULL,
    estado TEXT NOT NULL CHECK (
        estado IN ('pendiente', 'en_proceso', 'hecho', 'fallido', 'revision_manual')
    ),
    entrada_hash TEXT,
    salida_ruta TEXT,
    inicio TEXT,
    fin TEXT,
    error TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_etapas_unicas
ON etapas (libro_id, IFNULL(capitulo_id, 0), etapa);

CREATE TABLE IF NOT EXISTS subidas (
    id INTEGER PRIMARY KEY,
    capitulo_id INTEGER NOT NULL REFERENCES capitulos(id),
    tipo TEXT NOT NULL,
    video_id TEXT,
    privacidad TEXT,
    publish_at TEXT,
    estado TEXT NOT NULL CHECK (
        estado IN ('pendiente', 'en_proceso', 'hecho', 'fallido', 'revision_manual')
    )
);

CREATE INDEX IF NOT EXISTS idx_capitulos_libro ON capitulos (libro_id);
CREATE INDEX IF NOT EXISTS idx_fragmentos_capitulo ON fragmentos (capitulo_id);
CREATE INDEX IF NOT EXISTS idx_etapas_libro ON etapas (libro_id);
CREATE INDEX IF NOT EXISTS idx_subidas_capitulo ON subidas (capitulo_id);
"""


class LibroNoEncontradoError(LookupError):
    def __init__(self, slug: str) -> None:
        self.slug = slug
        super().__init__(f"No existe el libro {slug!r} en el registro.")


@dataclass(frozen=True, slots=True)
class Libro:
    id: int
    slug: str
    titulo: str
    autor: str
    estado_derechos: str
    creado: str


@dataclass(frozen=True, slots=True)
class Capitulo:
    id: int
    libro_id: int
    numero: int
    titulo: str
    estado: str


@dataclass(frozen=True, slots=True)
class Fragmento:
    id: int
    capitulo_id: int
    orden: int
    texto_hash: str
    config_hash: str
    estado: str
    intentos: int
    duracion_s: float | None
    error: str | None


@dataclass(frozen=True, slots=True)
class Etapa:
    id: int
    libro_id: int
    capitulo_id: int | None
    etapa: str
    estado: str
    entrada_hash: str | None
    salida_ruta: str | None
    inicio: str | None
    fin: str | None
    error: str | None


@dataclass(frozen=True, slots=True)
class Subida:
    id: int
    capitulo_id: int
    tipo: str
    video_id: str | None
    privacidad: str | None
    publish_at: str | None
    estado: str


def hash_entrada(*partes: str) -> str:
    """SHA-256 de las entradas de una etapa, en orden y separadas por un nulo."""
    if not partes:
        raise ValueError("El hash de entrada necesita al menos un dato.")
    resumen = hashlib.sha256()
    for parte in partes:
        if not isinstance(parte, str):
            raise TypeError("Las partes del hash tienen que ser texto.")
        resumen.update(parte.encode("utf-8"))
        resumen.update(b"\0")
    return resumen.hexdigest()


def _ahora() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _exigir_estado(estado: str) -> str:
    if estado not in ESTADOS:
        permitidos = ", ".join(estado.value for estado in Estado)
        raise ValueError(f"Estado no válido: {estado!r}. Estados: {permitidos}.")
    return estado


def _exigir_texto(valor: str, nombre: str) -> str:
    if not isinstance(valor, str) or valor.strip() == "":
        raise ValueError(f"{nombre} no puede estar vacío.")
    return valor


class RegistroTrabajos:
    """jobs.db de una carpeta de trabajo."""

    def __init__(self, ruta: Path) -> None:
        self.ruta = Path(ruta)
        if self.ruta.exists() and self.ruta.is_dir():
            raise ValueError(f"La ruta del registro es un directorio: {self.ruta}")
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = sqlite3.connect(self.ruta)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA busy_timeout = 5000")
        self._conn.executescript(_ESQUEMA)
        self._conn.commit()
        self.reanudar()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> "RegistroTrabajos":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _conexion(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("El registro ya está cerrado.")
        return self._conn

    def reanudar(self) -> int:
        """Pasa a pendiente las etapas que quedaron en proceso."""
        conexion = self._conexion()
        with conexion:
            cursor = conexion.execute(
                "UPDATE etapas SET estado = ? WHERE estado = ?",
                (Estado.PENDIENTE.value, Estado.EN_PROCESO.value),
            )
        return cursor.rowcount

    def agregar_libro(
        self,
        slug: str,
        titulo: str,
        autor: str,
        estado_derechos: str = "derechos_pendientes",
    ) -> Libro:
        slug = _exigir_texto(slug, "El slug")
        if slug != slug.strip() or "/" in slug or "\\" in slug:
            raise ValueError("El slug no puede llevar espacios al borde ni barras.")
        titulo = _exigir_texto(titulo, "El título")
        autor = _exigir_texto(autor, "El autor")
        estado_derechos = _exigir_texto(estado_derechos, "El estado de derechos")
        conexion = self._conexion()
        try:
            with conexion:
                cursor = conexion.execute(
                    """
                    INSERT INTO libros (slug, titulo, autor, estado_derechos, creado)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (slug, titulo, autor, estado_derechos, _ahora()),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Ya existe un libro con el slug {slug!r}.") from exc
        libro = self.obtener_libro(int(cursor.lastrowid))
        if libro is None:
            raise RuntimeError("El libro se insertó pero no se pudo leer.")
        return libro

    def obtener_libro(self, libro_id: int) -> Libro | None:
        fila = self._conexion().execute(
            "SELECT * FROM libros WHERE id = ?",
            (libro_id,),
        ).fetchone()
        return None if fila is None else _libro(fila)

    def obtener_libro_por_slug(self, slug: str) -> Libro | None:
        fila = self._conexion().execute(
            "SELECT * FROM libros WHERE slug = ?",
            (slug,),
        ).fetchone()
        return None if fila is None else _libro(fila)

    def listar_libros(self) -> list[Libro]:
        filas = self._conexion().execute("SELECT * FROM libros ORDER BY id").fetchall()
        return [_libro(fila) for fila in filas]

    def agregar_capitulo(
        self,
        libro_id: int,
        numero: int,
        titulo: str,
        estado: str = Estado.PENDIENTE.value,
    ) -> Capitulo:
        if numero < 0:
            raise ValueError("El número de capítulo no puede ser negativo.")
        titulo = _exigir_texto(titulo, "El título del capítulo")
        estado = _exigir_estado(estado)
        if self.obtener_libro(libro_id) is None:
            raise ValueError(f"No existe el libro {libro_id}.")
        conexion = self._conexion()
        try:
            with conexion:
                cursor = conexion.execute(
                    """
                    INSERT INTO capitulos (libro_id, numero, titulo, estado)
                    VALUES (?, ?, ?, ?)
                    """,
                    (libro_id, numero, titulo, estado),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(
                f"Ya existe el capítulo {numero} en el libro {libro_id}."
            ) from exc
        capitulo = self.obtener_capitulo(int(cursor.lastrowid))
        if capitulo is None:
            raise RuntimeError("El capítulo se insertó pero no se pudo leer.")
        return capitulo

    def obtener_capitulo(self, capitulo_id: int) -> Capitulo | None:
        fila = self._conexion().execute(
            "SELECT * FROM capitulos WHERE id = ?",
            (capitulo_id,),
        ).fetchone()
        return None if fila is None else _capitulo(fila)

    def listar_capitulos(self, libro_id: int) -> list[Capitulo]:
        filas = self._conexion().execute(
            "SELECT * FROM capitulos WHERE libro_id = ? ORDER BY numero",
            (libro_id,),
        ).fetchall()
        return [_capitulo(fila) for fila in filas]

    def actualizar_estado_capitulo(self, capitulo_id: int, estado: str) -> Capitulo:
        estado = _exigir_estado(estado)
        conexion = self._conexion()
        with conexion:
            cursor = conexion.execute(
                "UPDATE capitulos SET estado = ? WHERE id = ?",
                (estado, capitulo_id),
            )
        if cursor.rowcount == 0:
            raise LookupError(f"No existe el capítulo {capitulo_id}.")
        capitulo = self.obtener_capitulo(capitulo_id)
        if capitulo is None:
            raise LookupError(f"No existe el capítulo {capitulo_id}.")
        return capitulo

    def agregar_fragmento(
        self,
        capitulo_id: int,
        orden: int,
        texto_hash: str,
        config_hash: str,
        estado: str = Estado.PENDIENTE.value,
        intentos: int = 0,
    ) -> Fragmento:
        if orden < 0:
            raise ValueError("El orden del fragmento no puede ser negativo.")
        if intentos < 0:
            raise ValueError("Los intentos no pueden ser negativos.")
        texto_hash = _exigir_texto(texto_hash, "El hash del texto")
        config_hash = _exigir_texto(config_hash, "El hash de la configuración")
        estado = _exigir_estado(estado)
        if self.obtener_capitulo(capitulo_id) is None:
            raise ValueError(f"No existe el capítulo {capitulo_id}.")
        conexion = self._conexion()
        try:
            with conexion:
                cursor = conexion.execute(
                    """
                    INSERT INTO fragmentos (
                        capitulo_id, orden, texto_hash, config_hash, estado, intentos
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (capitulo_id, orden, texto_hash, config_hash, estado, intentos),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(
                f"Ya existe el fragmento {orden} en el capítulo {capitulo_id}."
            ) from exc
        fragmento = self.obtener_fragmento(int(cursor.lastrowid))
        if fragmento is None:
            raise RuntimeError("El fragmento se insertó pero no se pudo leer.")
        return fragmento

    def obtener_fragmento(self, fragmento_id: int) -> Fragmento | None:
        fila = self._conexion().execute(
            "SELECT * FROM fragmentos WHERE id = ?",
            (fragmento_id,),
        ).fetchone()
        return None if fila is None else _fragmento(fila)

    def listar_fragmentos(self, capitulo_id: int) -> list[Fragmento]:
        filas = self._conexion().execute(
            "SELECT * FROM fragmentos WHERE capitulo_id = ? ORDER BY orden",
            (capitulo_id,),
        ).fetchall()
        return [_fragmento(fila) for fila in filas]

    def actualizar_fragmento(
        self,
        fragmento_id: int,
        *,
        estado: str | None = None,
        intentos: int | None = None,
        duracion_s: float | None = None,
        error: str | None = None,
    ) -> Fragmento:
        actual = self.obtener_fragmento(fragmento_id)
        if actual is None:
            raise LookupError(f"No existe el fragmento {fragmento_id}.")
        nuevo_estado = actual.estado if estado is None else _exigir_estado(estado)
        nuevos_intentos = actual.intentos if intentos is None else intentos
        if nuevos_intentos < 0:
            raise ValueError("Los intentos no pueden ser negativos.")
        nueva_duracion = actual.duracion_s if duracion_s is None else duracion_s
        if nueva_duracion is not None and nueva_duracion < 0:
            raise ValueError("La duración no puede ser negativa.")
        nuevo_error = actual.error if error is None else error
        conexion = self._conexion()
        with conexion:
            conexion.execute(
                """
                UPDATE fragmentos
                SET estado = ?, intentos = ?, duracion_s = ?, error = ?
                WHERE id = ?
                """,
                (nuevo_estado, nuevos_intentos, nueva_duracion, nuevo_error, fragmento_id),
            )
        fragmento = self.obtener_fragmento(fragmento_id)
        if fragmento is None:
            raise LookupError(f"No existe el fragmento {fragmento_id}.")
        return fragmento

    def guardar_etapa(
        self,
        *,
        libro_id: int,
        capitulo_id: int | None,
        etapa: str,
        estado: str,
        entrada_hash: str | None = None,
        salida_ruta: str | Path | None = None,
        inicio: str | None = None,
        fin: str | None = None,
        error: str | None = None,
    ) -> Etapa:
        """Crea o sustituye la fila de esa etapa.

        En una actualización, un campo omitido (None) se guarda como NULL.
        Hay que volver a pasar el hash y la ruta si siguen vigentes.
        """
        etapa = _exigir_texto(etapa, "El nombre de la etapa")
        estado = _exigir_estado(estado)
        if self.obtener_libro(libro_id) is None:
            raise ValueError(f"No existe el libro {libro_id}.")
        if capitulo_id is not None:
            capitulo = self.obtener_capitulo(capitulo_id)
            if capitulo is None:
                raise ValueError(f"No existe el capítulo {capitulo_id}.")
            if capitulo.libro_id != libro_id:
                raise ValueError("El capítulo no pertenece a ese libro.")
        ruta = None if salida_ruta is None else str(salida_ruta)
        existente = self.obtener_etapa(libro_id, capitulo_id, etapa)
        conexion = self._conexion()
        with conexion:
            if existente is None:
                cursor = conexion.execute(
                    """
                    INSERT INTO etapas (
                        libro_id, capitulo_id, etapa, estado, entrada_hash,
                        salida_ruta, inicio, fin, error
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        libro_id,
                        capitulo_id,
                        etapa,
                        estado,
                        entrada_hash,
                        ruta,
                        inicio,
                        fin,
                        error,
                    ),
                )
                etapa_id = int(cursor.lastrowid)
            else:
                conexion.execute(
                    """
                    UPDATE etapas
                    SET estado = ?, entrada_hash = ?, salida_ruta = ?,
                        inicio = ?, fin = ?, error = ?
                    WHERE id = ?
                    """,
                    (estado, entrada_hash, ruta, inicio, fin, error, existente.id),
                )
                etapa_id = existente.id
        guardada = self._etapa_por_id(etapa_id)
        if guardada is None:
            raise RuntimeError("La etapa se guardó pero no se pudo leer.")
        return guardada

    def obtener_etapa(
        self,
        libro_id: int,
        capitulo_id: int | None,
        etapa: str,
    ) -> Etapa | None:
        if capitulo_id is None:
            fila = self._conexion().execute(
                """
                SELECT * FROM etapas
                WHERE libro_id = ? AND capitulo_id IS NULL AND etapa = ?
                """,
                (libro_id, etapa),
            ).fetchone()
        else:
            fila = self._conexion().execute(
                """
                SELECT * FROM etapas
                WHERE libro_id = ? AND capitulo_id = ? AND etapa = ?
                """,
                (libro_id, capitulo_id, etapa),
            ).fetchone()
        return None if fila is None else _etapa(fila)

    def listar_etapas(self, libro_id: int) -> list[Etapa]:
        filas = self._conexion().execute(
            "SELECT * FROM etapas WHERE libro_id = ? ORDER BY id",
            (libro_id,),
        ).fetchall()
        return [_etapa(fila) for fila in filas]

    def debe_saltarse(
        self,
        libro_id: int,
        capitulo_id: int | None,
        etapa: str,
        entrada_hash: str,
        salida: Path,
    ) -> bool:
        """True si el hash coincide y el archivo de salida ya existe.

        Es la regla de idempotencia de la sección 8: misma entrada y salida
        presente, la etapa no se repite.
        """
        fila = self.obtener_etapa(libro_id, capitulo_id, etapa)
        if fila is None or fila.entrada_hash != entrada_hash:
            return False
        if fila.salida_ruta is not None and Path(fila.salida_ruta) != Path(salida):
            return False
        return Path(salida).is_file()

    def contar_fragmentos(self, libro_id: int) -> dict[str, int]:
        conteo = {estado.value: 0 for estado in Estado}
        filas = self._conexion().execute(
            """
            SELECT f.estado AS estado, COUNT(*) AS n
            FROM fragmentos AS f
            JOIN capitulos AS c ON c.id = f.capitulo_id
            WHERE c.libro_id = ?
            GROUP BY f.estado
            """,
            (libro_id,),
        ).fetchall()
        for fila in filas:
            conteo[str(fila["estado"])] = int(fila["n"])
        return conteo

    def agregar_subida(
        self,
        capitulo_id: int,
        tipo: str,
        estado: str = Estado.PENDIENTE.value,
        video_id: str | None = None,
        privacidad: str | None = None,
        publish_at: str | None = None,
    ) -> Subida:
        tipo = _exigir_texto(tipo, "El tipo de subida")
        estado = _exigir_estado(estado)
        if self.obtener_capitulo(capitulo_id) is None:
            raise ValueError(f"No existe el capítulo {capitulo_id}.")
        conexion = self._conexion()
        with conexion:
            cursor = conexion.execute(
                """
                INSERT INTO subidas (
                    capitulo_id, tipo, video_id, privacidad, publish_at, estado
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (capitulo_id, tipo, video_id, privacidad, publish_at, estado),
            )
        subida = self.obtener_subida(int(cursor.lastrowid))
        if subida is None:
            raise RuntimeError("La subida se insertó pero no se pudo leer.")
        return subida

    def obtener_subida(self, subida_id: int) -> Subida | None:
        fila = self._conexion().execute(
            "SELECT * FROM subidas WHERE id = ?",
            (subida_id,),
        ).fetchone()
        return None if fila is None else _subida(fila)

    def listar_subidas(self, libro_id: int) -> list[Subida]:
        filas = self._conexion().execute(
            """
            SELECT s.*
            FROM subidas AS s
            JOIN capitulos AS c ON c.id = s.capitulo_id
            WHERE c.libro_id = ?
            ORDER BY s.id
            """,
            (libro_id,),
        ).fetchall()
        return [_subida(fila) for fila in filas]

    def puede_subir(self, capitulo_id: int, tipo: str) -> bool:
        """False si ya hay una subida no fallida de ese capítulo y tipo.

        Una fila fallida no bloquea un reintento. El resto sí, para no
        publicar dos veces el mismo capítulo.
        """
        fila = self._conexion().execute(
            """
            SELECT 1 FROM subidas
            WHERE capitulo_id = ? AND tipo = ? AND estado != ?
            LIMIT 1
            """,
            (capitulo_id, tipo, Estado.FALLIDO.value),
        ).fetchone()
        return fila is None

    def _etapa_por_id(self, etapa_id: int) -> Etapa | None:
        fila = self._conexion().execute(
            "SELECT * FROM etapas WHERE id = ?",
            (etapa_id,),
        ).fetchone()
        return None if fila is None else _etapa(fila)


def _libro(fila: sqlite3.Row) -> Libro:
    return Libro(
        id=int(fila["id"]),
        slug=str(fila["slug"]),
        titulo=str(fila["titulo"]),
        autor=str(fila["autor"]),
        estado_derechos=str(fila["estado_derechos"]),
        creado=str(fila["creado"]),
    )


def _capitulo(fila: sqlite3.Row) -> Capitulo:
    return Capitulo(
        id=int(fila["id"]),
        libro_id=int(fila["libro_id"]),
        numero=int(fila["numero"]),
        titulo=str(fila["titulo"]),
        estado=str(fila["estado"]),
    )


def _fragmento(fila: sqlite3.Row) -> Fragmento:
    duracion = fila["duracion_s"]
    error = fila["error"]
    return Fragmento(
        id=int(fila["id"]),
        capitulo_id=int(fila["capitulo_id"]),
        orden=int(fila["orden"]),
        texto_hash=str(fila["texto_hash"]),
        config_hash=str(fila["config_hash"]),
        estado=str(fila["estado"]),
        intentos=int(fila["intentos"]),
        duracion_s=None if duracion is None else float(duracion),
        error=None if error is None else str(error),
    )


def _etapa(fila: sqlite3.Row) -> Etapa:
    capitulo_id = fila["capitulo_id"]
    return Etapa(
        id=int(fila["id"]),
        libro_id=int(fila["libro_id"]),
        capitulo_id=None if capitulo_id is None else int(capitulo_id),
        etapa=str(fila["etapa"]),
        estado=str(fila["estado"]),
        entrada_hash=None if fila["entrada_hash"] is None else str(fila["entrada_hash"]),
        salida_ruta=None if fila["salida_ruta"] is None else str(fila["salida_ruta"]),
        inicio=None if fila["inicio"] is None else str(fila["inicio"]),
        fin=None if fila["fin"] is None else str(fila["fin"]),
        error=None if fila["error"] is None else str(fila["error"]),
    )


def _subida(fila: sqlite3.Row) -> Subida:
    return Subida(
        id=int(fila["id"]),
        capitulo_id=int(fila["capitulo_id"]),
        tipo=str(fila["tipo"]),
        video_id=None if fila["video_id"] is None else str(fila["video_id"]),
        privacidad=None if fila["privacidad"] is None else str(fila["privacidad"]),
        publish_at=None if fila["publish_at"] is None else str(fila["publish_at"]),
        estado=str(fila["estado"]),
    )
