"""Formatos de presentación de datos."""

import re


def formato_telefono(telefono):
    """'2224157308' → '22-2415-7308'. Si no son 10 dígitos, se regresa tal cual."""
    digitos = re.sub(r"\D", "", telefono or "")
    if len(digitos) != 10:
        return telefono
    return f"{digitos[:2]}-{digitos[2:6]}-{digitos[6:]}"


def formato_precio(monto):
    """12990 → '$12,990 MXN'."""
    return f"${int(monto):,} MXN"


def partes_descripcion(descripcion):
    """Parte la descripción de un paquete de servicios.csv en (encabezado, viñetas).

    Solo reordena el texto original, no agrega nada:
      'Lo del básico + bujías (según modelo), filtros de aire y cabina.'
        → ('', ['Lo del básico', 'Bujías (según modelo)', 'Filtros de aire y cabina'])
      'Servicio mayor: aceite de transmisión, bujías.'
        → ('Servicio mayor', ['Aceite de transmisión', 'Bujías'])
    Las comas dentro de paréntesis no separan viñetas.
    """
    texto = (descripcion or "").strip().rstrip(".")
    encabezado = ""
    if ":" in texto:
        encabezado, texto = (parte.strip() for parte in texto.split(":", 1))
    viñetas = []
    prefijo = "Lo del básico +"
    if texto.startswith(prefijo):
        viñetas.append("Lo del básico")
        texto = texto[len(prefijo):]
    viñetas += [parte.strip() for parte in re.split(r",(?![^()]*\))", texto) if parte.strip()]
    return encabezado, [v[0].upper() + v[1:] for v in viñetas]


def km_desde_texto(texto):
    """Kilometraje escrito como '51,176', '51176' o ' 51 176 ' → 51176; None si está vacío o no es un número entero."""
    limpio = str(texto).replace(",", "").replace(" ", "")
    return int(limpio) if limpio.isascii() and limpio.isdigit() else None
