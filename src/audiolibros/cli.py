"""Comandos de la fase 0. ingest, run y qa responden que llegan en la fase 1."""

from pathlib import Path
from typing import Annotated

import typer
import yaml
from pydantic import ValidationError

from audiolibros.config import Configuracion, cargar_configuracion
from audiolibros.jobs.informe import formatear_registro
from audiolibros.jobs.store import LibroNoEncontradoError, RegistroTrabajos

MENSAJE_PENDIENTE = "pendiente (fase 1)"

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    context_settings={"help_option_names": ["--help", "-h"]},
)


def _pendiente() -> None:
    typer.echo(MENSAJE_PENDIENTE)
    raise typer.Exit(code=1)


@app.callback()
def principal(
    ctx: typer.Context,
    config: Annotated[
        Path | None,
        typer.Option(
            "--config",
            "-c",
            help=(
                "YAML de configuración. Si se omite, se usa el archivo "
                "config.yaml de la carpeta config, si existe."
            ),
        ),
    ] = None,
) -> None:
    """Pipeline local: libros de dominio público en español a audiolibros y videos."""
    try:
        ctx.obj = cargar_configuracion(config)
    except (OSError, ValueError, ValidationError, yaml.YAMLError) as exc:
        typer.echo(f"No se pudo cargar la configuración: {exc}", err=True)
        raise typer.Exit(code=1) from exc


@app.command()
def ingest(
    origen: Annotated[
        str | None,
        typer.Argument(help="Archivo o URL del libro."),
    ] = None,
    fuente: Annotated[
        str | None,
        typer.Option("--fuente", help="Origen declarado, por ejemplo gutenberg."),
    ] = None,
    licencia: Annotated[
        str | None,
        typer.Option("--licencia", help="Licencia, por ejemplo dominio-publico."),
    ] = None,
) -> None:
    """Ingesta un libro (EPUB, TXT o URL). Implementación pendiente de la fase 1."""
    del origen, fuente, licencia
    _pendiente()


@app.command()
def status(
    ctx: typer.Context,
    libro: Annotated[
        str | None,
        typer.Option("--libro", help="Slug de un libro. Sin este dato se listan todos."),
    ] = None,
    work_dir: Annotated[
        Path | None,
        typer.Option(
            "--work-dir",
            help="Carpeta de trabajo. Sustituye a work_dir de la configuración.",
        ),
    ] = None,
) -> None:
    """Muestra el registro de trabajos."""
    configuracion = ctx.obj
    if not isinstance(configuracion, Configuracion):
        typer.echo("No se pudo leer la configuración.", err=True)
        raise typer.Exit(code=1)
    carpeta = work_dir if work_dir is not None else configuracion.work_dir
    try:
        with RegistroTrabajos(carpeta / "jobs.db") as registro:
            texto = formatear_registro(registro, libro)
    except LibroNoEncontradoError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(texto)


@app.command()
def run(
    libro: Annotated[str | None, typer.Argument(help="Slug del libro.")] = None,
    capitulo: Annotated[
        int | None,
        typer.Option("--capitulo", help="Número de capítulo."),
    ] = None,
    hasta: Annotated[
        str | None,
        typer.Option("--hasta", help="Última etapa, por ejemplo render."),
    ] = None,
) -> None:
    """Ejecuta el pipeline de un libro. Implementación pendiente de la fase 1."""
    del libro, capitulo, hasta
    _pendiente()


@app.command()
def qa(
    libro: Annotated[str | None, typer.Argument(help="Slug del libro.")] = None,
) -> None:
    """Genera el reporte de calidad. Implementación pendiente de la fase 1."""
    del libro
    _pendiente()
