"""Texto del comando status."""

from audiolibros.jobs.store import Estado, Libro, LibroNoEncontradoError, RegistroTrabajos


def formatear_registro(registro: RegistroTrabajos, slug: str | None = None) -> str:
    libros = registro.listar_libros()
    if slug is not None:
        libros = [libro for libro in libros if libro.slug == slug]
        if not libros:
            raise LibroNoEncontradoError(slug)
    lineas = [f"Registro: {registro.ruta}", f"Libros: {len(libros)}"]
    if not libros:
        lineas.append("No hay libros registrados.")
        return "\n".join(lineas)
    lineas.append("")
    for indice, libro in enumerate(libros):
        if indice:
            lineas.append("")
        lineas.extend(_bloque_libro(registro, libro))
    return "\n".join(lineas)


def _bloque_libro(registro: RegistroTrabajos, libro: Libro) -> list[str]:
    capitulos = registro.listar_capitulos(libro.id)
    numeros = {capitulo.id: capitulo.numero for capitulo in capitulos}
    lineas = [
        f"{libro.slug} — {libro.titulo} — {libro.autor}",
        f"  derechos: {libro.estado_derechos}",
    ]
    if capitulos:
        lineas.append("  capítulos:")
        for capitulo in capitulos:
            lineas.append(f"    {capitulo.numero}. {capitulo.titulo}: {capitulo.estado}")
    else:
        lineas.append("  capítulos: ninguno")
    etapas = registro.listar_etapas(libro.id)
    if etapas:
        lineas.append("  etapas:")
        for etapa in etapas:
            if etapa.capitulo_id is None:
                ambito = "libro"
            else:
                numero = numeros.get(etapa.capitulo_id)
                ambito = (
                    f"capítulo {numero}"
                    if numero is not None
                    else f"capítulo id {etapa.capitulo_id}"
                )
            detalle = f"    {etapa.etapa}, {ambito}: {etapa.estado}"
            if etapa.error:
                detalle += f", error: {etapa.error.replace(chr(10), ' ')}"
            lineas.append(detalle)
    else:
        lineas.append("  etapas: ninguna")
    conteo = registro.contar_fragmentos(libro.id)
    partes = ", ".join(f"{estado.value}={conteo[estado.value]}" for estado in Estado)
    lineas.append(f"  fragmentos: {partes}")
    subidas = registro.listar_subidas(libro.id)
    if subidas:
        lineas.append("  subidas:")
        for subida in subidas:
            numero = numeros.get(subida.capitulo_id, "?")
            detalle = f"    capítulo {numero}, {subida.tipo}: {subida.estado}"
            if subida.video_id:
                detalle += f", video {subida.video_id}"
            if subida.privacidad:
                detalle += f", privacidad {subida.privacidad}"
            if subida.publish_at:
                detalle += f", publicar {subida.publish_at}"
            lineas.append(detalle)
    else:
        lineas.append("  subidas: ninguna")
    return lineas
