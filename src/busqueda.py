"""Búsqueda de clientes y autos: por ID de auto, ID de cliente, nombre, celular, modelo o placas del auto."""

import re
import unicodedata

import pandas as pd

PATRON_AUTO = re.compile(r"^AUT-[A-Z0-9]{3}$")
PATRON_CLIENTE = re.compile(r"^CL-[A-Z0-9]{5}$")
# Un celular escrito solo con dígitos, espacios o guiones (55 2762, 55-2762-4889)
PATRON_TELEFONO = re.compile(r"^[\d\s-]+$")
MIN_DIGITOS_TELEFONO = 4
# Letras mínimas para buscar por modelo del auto (con menos, teclear "ma" de "María" listaría medio catálogo)
MIN_LETRAS_MODELO = 3
# Letras mínimas para aceptar el femenino de un color: «blanca» (6) encuentra Blanco, pero «roja» (4)
# también encuentra Rojo; con menos letras («ala», «oro») el recorte de la última letra sería ambiguo
MIN_LETRAS_GENERO = 4
TERMINACIONES_GENERO = "ao"  # blanc-A / blanc-O

# Orden de los resultados
ORDEN_CLIENTES = ["apellido_paterno", "apellido_materno", "nombre"]


def detectar_tipo(texto):
    """Indica qué escribió el asesor.

    Regresa una tupla (tipo, valor):
      - ("vacio", "")
      - ("auto", "AUT-XXX")
      - ("cliente", "CL-XXXXX")
      - ("id_incompleto", texto)  → empieza como ID pero aún no tiene el formato completo
      - ("telefono", "5527")      → dígitos: se busca por inicio del celular
      - ("telefono_incompleto", "55") → menos de 4 dígitos, aún no se busca
      - ("nombre", texto)         → se busca por nombre
    """
    limpio = texto.strip()
    if not limpio:
        return "vacio", ""
    if PATRON_TELEFONO.match(limpio) and re.search(r"\d", limpio):
        digitos = re.sub(r"\D", "", limpio)
        if len(digitos) < MIN_DIGITOS_TELEFONO:
            return "telefono_incompleto", digitos
        return "telefono", digitos
    id_mayus = limpio.upper().replace(" ", "")
    if PATRON_AUTO.match(id_mayus):
        return "auto", id_mayus
    if PATRON_CLIENTE.match(id_mayus):
        return "cliente", id_mayus
    if id_mayus.startswith(("AUT-", "CL-")):  # empezó a teclear un ID pero aún no tiene el formato completo
        return "id_incompleto", id_mayus
    return "nombre", limpio


def normalizar(texto):
    """Minúsculas y sin acentos: 'Gómez' → 'gomez'."""
    descompuesto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(letra for letra in descompuesto if not unicodedata.combining(letra))


def palabras(texto):
    """Separa un texto normalizado en palabras (letras y números)."""
    return re.findall(r"[a-z0-9]+", normalizar(texto))


def nombre_completo(fila):
    return f"{fila['nombre']} {fila['apellido_paterno']} {fila['apellido_materno']}"


def buscar_clientes(clientes, texto):
    """Clientes cuyo nombre completo coincide con todas las palabras escritas.

    Cada palabra escrita debe ser el inicio de alguna palabra del nombre,
    sin importar el orden, las mayúsculas ni los acentos
    ('sal mar' encuentra a 'María Gómez Salazar').
    """
    buscadas = palabras(texto)
    if not buscadas:
        return clientes.iloc[0:0]

    def coincide(fila):
        del_nombre = palabras(nombre_completo(fila))
        return all(
            any(palabra.startswith(buscada) for palabra in del_nombre)
            for buscada in buscadas
        )

    mascara = clientes.apply(coincide, axis=1)
    resultado = clientes[mascara]
    return resultado.sort_values(ORDEN_CLIENTES)


def _ordenar_autos(autos):
    """Por modelo, del año más nuevo al más viejo; en empate, por ID de auto."""
    return autos.sort_values(["modelo", "anio", "id_automovil"], ascending=[True, False, True])


def _con_modelo(autos, modelos):
    """Copia de los autos con la columna extra `modelo` (el nombre del modelo), ya ordenados."""
    resultado = autos.copy()
    resultado["modelo"] = resultado["id_modelo"].map(dict(zip(modelos["id_modelo"], modelos["modelo"])))
    return _ordenar_autos(resultado)


def _sin_autos(automoviles):
    """Resultado vacío con las mismas columnas que uno con resultados (incluida `modelo`)."""
    return automoviles.iloc[0:0].assign(modelo="")


def _coincide_color(buscada, palabras_color):
    """La palabra escrita es el inicio del color; acepta el femenino ('blanca' encuentra Blanco)."""
    for color in palabras_color:
        if color.startswith(buscada):
            return True
        if len(buscada) >= MIN_LETRAS_GENERO and buscada[-1] in TERMINACIONES_GENERO                 and color.startswith(buscada[:-1]):
            return True
    return False


def buscar_autos_por_modelo(automoviles, modelos, texto):
    """Autos cuyo modelo (y opcionalmente color) coincide con las palabras escritas.

    'mustang' encuentra los Mustang y los Mustang Mach-E; 'bronco blanco' solo los Bronco (y Bronco Sport)
    de color blanco. Igual que con los nombres: cada palabra debe ser el inicio de alguna palabra del
    modelo o del color, en cualquier orden y sin importar mayúsculas ni acentos ('mach' encuentra
    Mustang Mach-E, 'blanca' encuentra Blanco). Al menos una palabra debe ser del modelo: escribir solo un
    color no busca autos (sería confundir 'blanco' con el apellido Blanco). También acepta el modelo pegado
    ('f150' encuentra F-150). Se necesitan al menos 3 letras para no llenar la pantalla de resultados
    mientras se teclea un nombre. Regresa los autos con una columna extra `modelo`, ordenados por modelo
    y del año más nuevo al más viejo.
    """
    buscadas = palabras(texto)
    pegadas = "".join(buscadas)
    if len(pegadas) < MIN_LETRAS_MODELO:
        return _sin_autos(automoviles)

    nombres_modelo = dict(zip(modelos["id_modelo"], modelos["modelo"]))
    palabras_modelo = {id_modelo: palabras(nombre) for id_modelo, nombre in nombres_modelo.items()}

    def coincide(auto):
        del_modelo = palabras_modelo.get(auto["id_modelo"], [])
        del_color = palabras(auto["color"])
        en_modelo = [any(p.startswith(b) for p in del_modelo) for b in buscadas]
        por_palabras = any(en_modelo) and all(
            en_el_modelo or _coincide_color(b, del_color) for b, en_el_modelo in zip(buscadas, en_modelo)
        )
        return por_palabras or "".join(del_modelo).startswith(pegadas)

    if automoviles.empty:
        return _sin_autos(automoviles)
    return _con_modelo(automoviles[automoviles.apply(coincide, axis=1)], modelos)


def buscar_autos_por_placas(automoviles, modelos, texto):
    """Autos cuyas placas empiezan con lo escrito ('kha', 'KHA-746' o 'kha 746 x' encuentran KHA-746-X).

    Se ignoran mayúsculas, guiones y espacios. Se necesitan al menos 3 caracteres. Solo dígitos no sirven
    (se tratan como celular), así que las placas se buscan desde las letras del inicio.
    Regresa los autos con la columna extra `modelo`, igual que `buscar_autos_por_modelo`.
    """
    pegadas = "".join(palabras(texto))
    if len(pegadas) < MIN_LETRAS_MODELO:
        return _sin_autos(automoviles)
    placas = automoviles["placas"].map(lambda p: "".join(palabras(p)))
    return _con_modelo(automoviles[placas.str.startswith(pegadas)], modelos)


def buscar_autos(automoviles, modelos, texto):
    """Autos que coinciden por modelo (y color) o por placas, sin repetir ninguno.

    Es la búsqueda que usa la pantalla para la lista «Autos encontrados».
    """
    por_modelo = buscar_autos_por_modelo(automoviles, modelos, texto)
    por_placas = buscar_autos_por_placas(automoviles, modelos, texto)
    if por_placas.empty:
        return por_modelo
    juntos = por_placas if por_modelo.empty else pd.concat([por_modelo, por_placas])
    return _ordenar_autos(juntos.drop_duplicates(subset="id_automovil"))


def buscar_por_telefono(clientes, digitos):
    """Clientes cuyo celular empieza con los dígitos escritos ('5527' encuentra 5527624889)."""
    if len(digitos) < MIN_DIGITOS_TELEFONO:
        return clientes.iloc[0:0]
    resultado = clientes[clientes["telefono_celular"].str.startswith(digitos)]
    return resultado.sort_values(ORDEN_CLIENTES)
