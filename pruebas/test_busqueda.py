"""Pruebas de la búsqueda: casos de la tabla del README."""

import pytest

from busqueda import buscar_autos, buscar_autos_por_modelo, buscar_autos_por_placas, buscar_clientes, detectar_tipo, normalizar
from datos import leer_tablas

TABLAS = leer_tablas()
CLIENTES = TABLAS["clientes"]


def nombres(texto):
    resultado = buscar_clientes(CLIENTES, texto)
    return {f"{f['nombre']} {f['apellido_paterno']} {f['apellido_materno']}" for _, f in resultado.iterrows()}


def test_sal_encuentra_a_todos_los_que_tienen_una_palabra_con_sal():
    # Se cuenta aparte, directo del CSV, para no depender de un número fijo
    esperado = {
        f"{f['nombre']} {f['apellido_paterno']} {f['apellido_materno']}"
        for _, f in CLIENTES.iterrows()
        if any(p.startswith("sal") for p in normalizar(f"{f['nombre']} {f['apellido_paterno']} {f['apellido_materno']}").split())
    }
    assert esperado and nombres("sal") == esperado


@pytest.mark.parametrize("texto", ["sal mar", "mar sal", "SAL   MAR"])
def test_orden_no_importa(texto):
    assert nombres(texto) == {"María Gómez Salazar", "Mariana Salazar Rivera"}


def test_salazar_mariana():
    assert nombres("salazar mariana") == {"Mariana Salazar Rivera"}


def test_sin_acentos():
    assert "María Gómez Salazar" in nombres("maria gomez")


def test_debe_ser_inicio_de_palabra():
    # 'alazar' está dentro de 'Salazar' pero no es el inicio de la palabra
    assert nombres("alazar") == set()


def test_normalizar():
    assert normalizar("Gómez ÑANDÚ") == "gomez nandu"


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("", ("vacio", "")),
        ("aut-l7d", ("auto", "AUT-L7D")),
        (" CL-KGSQS ", ("cliente", "CL-KGSQS")),
        ("AUT-L7", ("id_incompleto", "AUT-L7")),
        ("AUT-L7DX", ("id_incompleto", "AUT-L7DX")),
        ("sal mar", ("nombre", "sal mar")),
    ],
)
def test_detectar_tipo(texto, esperado):
    assert detectar_tipo(texto) == esperado


# ---------------------------------------------------------------- celular

from busqueda import buscar_por_telefono  # noqa: E402


def celulares(digitos):
    return set(buscar_por_telefono(CLIENTES, digitos)["telefono_celular"])


def test_celular_por_inicio():
    esperados = {t for t in CLIENTES["telefono_celular"] if t.startswith("5528")}
    assert esperados and celulares("5528") == esperados
    assert "5528261387" in celulares("5528")


def test_celular_no_busca_en_medio():
    # '2826' está dentro de 5528261387 pero no al inicio
    assert "5528261387" not in celulares("2826")


def test_celular_menos_de_4_digitos_no_busca():
    assert celulares("552") == set()


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("5527", ("telefono", "5527")),
        ("55-27", ("telefono", "5527")),
        ("55 2762 4889", ("telefono", "5527624889")),
        ("55", ("telefono_incompleto", "55")),
        ("-", ("nombre", "-")),
    ],
)
def test_detectar_telefono(texto, esperado):
    assert detectar_tipo(texto) == esperado


# ---------------------------------------------------------------- búsqueda por modelo del auto


def autos_de(texto):
    return buscar_autos_por_modelo(TABLAS["automoviles"], TABLAS["modelos"], texto)


def ids_de_modelos(*nombres_modelo):
    """IDs de autos de esos modelos, contados aparte directo de los CSV."""
    ids_modelo = set(TABLAS["modelos"].loc[TABLAS["modelos"]["modelo"].isin(nombres_modelo), "id_modelo"])
    autos = TABLAS["automoviles"]
    return set(autos.loc[autos["id_modelo"].isin(ids_modelo), "id_automovil"])


def test_mustang_encuentra_todos_los_mustang_registrados():
    esperado = ids_de_modelos("Mustang", "Mustang Mach-E")
    assert esperado and set(autos_de("mustang")["id_automovil"]) == esperado


@pytest.mark.parametrize("texto", ["MUSTANG", "  mustang ", "must"])
def test_modelo_sin_importar_mayusculas_espacios_ni_parcial(texto):
    assert set(autos_de(texto)["id_automovil"]) == ids_de_modelos("Mustang", "Mustang Mach-E")


def test_mach_encuentra_solo_los_mustang_mach_e():
    assert set(autos_de("mach")["id_automovil"]) == ids_de_modelos("Mustang Mach-E")


def test_modelo_pegado_o_con_guion_encuentra_lo_mismo():
    esperado = ids_de_modelos("F-150 Lightning")
    assert esperado
    assert set(autos_de("f150")["id_automovil"]) == esperado
    assert set(autos_de("f-150")["id_automovil"]) == esperado


def test_menos_de_3_letras_no_busca_modelos():
    assert autos_de("ma").empty and autos_de("").empty


def test_texto_que_no_es_modelo_no_encuentra_autos():
    assert autos_de("zzzzz").empty and autos_de("gomez").empty


def test_los_autos_vienen_con_su_modelo_y_del_anio_mas_nuevo_al_mas_viejo():
    r = autos_de("mustang")
    assert (r["modelo"].str.startswith("Mustang")).all()
    for _, grupo in r.groupby("modelo"):
        assert list(grupo["anio"]) == sorted(grupo["anio"], reverse=True)


def ids_de_modelo_y_color(nombres_modelo, color):
    ids_modelo = set(TABLAS["modelos"].loc[TABLAS["modelos"]["modelo"].isin(nombres_modelo), "id_modelo"])
    autos = TABLAS["automoviles"]
    return set(autos.loc[autos["id_modelo"].isin(ids_modelo) & (autos["color"] == color), "id_automovil"])


@pytest.mark.parametrize("texto", ["bronco blanco", "blanco bronco", "BRONCO  Blanca", "bronc bla"])
def test_modelo_y_color_encuentra_los_bronco_blancos(texto):
    esperado = ids_de_modelo_y_color(("Bronco", "Bronco Sport"), "Blanco")
    assert esperado and set(autos_de(texto)["id_automovil"]) == esperado


def test_modelo_y_color_con_otro_color():
    esperado = ids_de_modelo_y_color(("Mustang", "Mustang Mach-E"), "Gris")
    assert esperado and set(autos_de("mustang gris")["id_automovil"]) == esperado


def test_un_color_solo_no_busca_autos():
    # 'blanco' también es un apellido: sin modelo no se listan los autos blancos
    assert autos_de("blanco").empty and autos_de("gris plata").empty


def test_modelo_con_un_color_que_no_tiene_resultados():
    assert autos_de("bronco rosa").empty


# ---------------------------------------------------------------- búsqueda por placas


def por_placas(texto):
    return buscar_autos_por_placas(TABLAS["automoviles"], TABLAS["modelos"], texto)


PLACA = TABLAS["automoviles"]["placas"].iloc[0]  # por ejemplo KHA-746-X
ID_DE_PLACA = TABLAS["automoviles"]["id_automovil"].iloc[0]


@pytest.mark.parametrize("texto", [PLACA, PLACA.lower(), PLACA.replace("-", ""), PLACA.replace("-", " ")])
def test_placa_completa_encuentra_su_auto_de_cualquier_forma(texto):
    assert ID_DE_PLACA in set(por_placas(texto)["id_automovil"])
    assert len(por_placas(texto)) == 1  # las placas no se repiten


def test_el_inicio_de_la_placa_encuentra_a_todas_las_que_empiezan_igual():
    inicio = PLACA[:3]
    esperado = {
        f["id_automovil"] for _, f in TABLAS["automoviles"].iterrows()
        if f["placas"].replace("-", "").lower().startswith(inicio.lower())
    }
    assert ID_DE_PLACA in esperado and set(por_placas(inicio)["id_automovil"]) == esperado


def test_placas_con_menos_de_3_caracteres_no_buscan():
    assert por_placas("kh").empty and por_placas("").empty


def test_placa_que_no_existe():
    assert por_placas("zzz-999-z").empty


def test_la_busqueda_combinada_no_repite_autos_y_junta_modelo_y_placas():
    autos = TABLAS["automoviles"]
    modelos = TABLAS["modelos"]
    combinada = buscar_autos(autos, modelos, "mustang")
    assert not combinada["id_automovil"].duplicated().any()
    assert set(combinada["id_automovil"]) >= set(autos_de("mustang")["id_automovil"])
    # una placa se encuentra también por la búsqueda combinada, con su columna de modelo
    r = buscar_autos(autos, modelos, PLACA)
    assert ID_DE_PLACA in set(r["id_automovil"]) and "modelo" in r.columns


def test_sin_resultados_conserva_la_columna_modelo():
    # Con o sin resultados el esquema es el mismo (la pantalla puede confiar en la columna `modelo`)
    autos, modelos = TABLAS["automoviles"], TABLAS["modelos"]
    for texto in ("", "zzzzz", "ma"):
        assert "modelo" in buscar_autos_por_modelo(autos, modelos, texto).columns
        assert "modelo" in buscar_autos_por_placas(autos, modelos, texto).columns
        assert "modelo" in buscar_autos(autos, modelos, texto).columns
