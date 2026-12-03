"""Alta de cliente nuevo con su auto y su primera cita: validaciones y «las tres filas o ninguna».

Todo sobre una copia de datos_demo/ en una carpeta temporal y con un reloj fijo, muy posterior a lo registrado.
Ojo: muchos autos que ya están en los CSV tienen I, O o Q en su número de serie (es conocido y no es una falla);
por eso aquí los números de serie válidos se inventan y nunca se toman de los datos.
"""

import hashlib
import re
import shutil
import string
import threading
import time as reloj
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta

import pandas as pd
import pytest

import alta_cliente as alta
import citas
import config
import datos
from mantenimiento import historial_auto, km_minimo, km_registrado

LUNES = date(2040, 3, 5)
MARTES = LUNES + timedelta(days=1)
AHORA = datetime.combine(LUNES, time(10, 0))
ESCRITOS = ("clientes.csv", "automoviles.csv", "historial.csv")
SERIE = "ZZZZZZZZZZ0000001"  # 17 caracteres válidos
LETRAS_PERMITIDAS = [letra for letra in string.ascii_uppercase if letra not in "IOQ"]


@pytest.fixture
def copia(tmp_path):
    """Copia de datos_demo/ en una carpeta temporal."""
    destino = tmp_path / "datos"
    shutil.copytree(config.CARPETA_DEMO, destino)
    return destino


def huellas(carpeta):
    """Huella de cada archivo de la carpeta (así también se nota un temporal olvidado)."""
    return {a.name: hashlib.sha256(a.read_bytes()).hexdigest() for a in sorted(carpeta.iterdir())}


def celular_libre(t, desde=1):
    usados = set(t["clientes"]["telefono_celular"])
    return next(f"33{n:08d}" for n in range(desde, desde + 10_000) if f"33{n:08d}" not in usados)


def armar(carpeta, cliente=None, auto=None, cita=None, ahora=AHORA):
    """(cliente, auto, cita) de un alta válida; cada diccionario cambia lo que se captura."""
    t = datos.leer_tablas(carpeta)
    c = {"nombre": "Prueba", "apellido_paterno": "Nueva", "apellido_materno": "Demo",
         "telefono": celular_libre(t), "correo": "prueba.nueva@ejemplo.com", **(cliente or {})}
    a = {"id_modelo": t["modelos"].iloc[0]["id_modelo"], "anio": 2030, "placas": "ZZZ-901-Z", "color": "Gris",
         "numero_serie": SERIE, **(auto or {})}
    ct = {"fecha": ahora.date(), "hora": "10:30",
          "id_asesor": citas.asesores_activos(t["asesores"]).iloc[0]["id_asesor"],
          "id_servicio": t["servicios"].iloc[0]["id_servicio"], "km": 49_800, **(cita or {})}
    fila_cliente = alta.construir_cliente(t, ahora=ahora, **c)
    fila_auto = alta.construir_auto(t, fila_cliente["id_cliente"], ahora=ahora, **a)
    fila_cita = alta.construir_cita(t, fila_cliente, fila_auto, ct["fecha"], ct["hora"], ct["id_asesor"],
                                    ct["id_servicio"], ct["km"], ahora)
    return fila_cliente, fila_auto, fila_cita


def conteos(carpeta):
    t = datos.leer_tablas(carpeta)
    return tuple(len(t[nombre]) for nombre in ("clientes", "automoviles", "historial"))


def uno_mas(antes):
    return tuple(n + 1 for n in antes)


def comprobar_alta(carpeta, ahora=AHORA, **cambios):
    """Registra el alta y comprueba que se agregó exactamente una fila en cada uno de los tres archivos."""
    cliente, auto, cita = armar(carpeta, ahora=ahora, **cambios)
    antes = conteos(carpeta)
    alta.registrar(cliente, auto, cita, ahora, carpeta)
    assert conteos(carpeta) == uno_mas(antes)
    return cliente, auto, cita


def comprobar_rechazo(carpeta, mensaje, ahora=AHORA, **cambios):
    """El alta se rechaza solo por la regla probada (un único mensaje) y no cambia ningún archivo."""
    cliente, auto, cita = armar(carpeta, ahora=ahora, **cambios)
    antes = huellas(carpeta)
    with pytest.raises(citas.ErrorCita) as error:
        alta.registrar(cliente, auto, cita, ahora, carpeta)
    assert len(error.value.errores) == 1, error.value.errores
    assert mensaje in error.value.errores[0]
    assert huellas(carpeta) == antes
    return error.value.errores[0]


def ultima_fila(carpeta, archivo):
    return pd.read_csv(carpeta / archivo, dtype=str, keep_default_na=False, encoding="utf-8").iloc[-1].to_dict()


def con_letra(letra, posicion):
    return SERIE[:posicion] + letra + SERIE[posicion + 1:]


# ------------------------------------------------------------------ las tres filas

def test_el_alta_agrega_cliente_auto_y_cita_ligados_entre_si(copia):
    originales = {a.name: a.read_bytes() for a in copia.iterdir()}
    cliente, auto, cita = comprobar_alta(copia)
    guardados = [ultima_fila(copia, archivo) for archivo in ESCRITOS]
    assert guardados == [cliente, auto, cita]
    assert re.fullmatch(r"CL-[A-Z0-9]{5}", cliente["id_cliente"])
    assert re.fullmatch(r"AUT-[A-Z0-9]{3}", auto["id_automovil"])
    assert re.fullmatch(r"HS-[A-Z0-9]{5}", cita["id_historial"])
    assert auto["id_cliente"] == cliente["id_cliente"] and cita["id_automovil"] == auto["id_automovil"]
    assert cita["telefono_contacto"] == cliente["telefono_celular"]
    assert (cita["tipo_registro"], cita["estado_cita"]) == ("CITA", "PROGRAMADA")
    assert cliente["fecha_alta"] == auto["fecha_alta"] == cita["fecha_registro"] == LUNES.isoformat()
    for nombre, antes in originales.items():
        despues = (copia / nombre).read_bytes()
        assert despues.startswith(antes) if nombre in ESCRITOS else despues == antes


def test_todo_el_texto_del_alta_se_guarda_en_mayusculas(copia):
    comprobar_alta(
        copia,
        cliente={"nombre": unicodedata.normalize("NFD", "josé ángel"), "apellido_paterno": "núñez",
                 "apellido_materno": "de la o", "correo": "jose.angel@ejemplo.com"},
        auto={"placas": "zzz-902-z", "color": "azul marino", "numero_serie": "abcdefgh123456789"})
    cliente = ultima_fila(copia, "clientes.csv")
    auto = ultima_fila(copia, "automoviles.csv")
    assert (cliente["nombre"], cliente["apellido_paterno"], cliente["apellido_materno"]) == (
        "JOSÉ ÁNGEL", "NÚÑEZ", "DE LA O")
    assert cliente["correo"] == "JOSE.ANGEL@EJEMPLO.COM"
    assert (auto["placas"], auto["color"], auto["numero_serie"]) == ("ZZZ-902-Z", "AZUL MARINO", "ABCDEFGH123456789")


@pytest.mark.parametrize("campo, etiqueta", [
    ("nombre", "el nombre"), ("apellido_paterno", "el apellido paterno"), ("apellido_materno", "el apellido materno"),
])
@pytest.mark.parametrize("vacio", ["", "   "], ids=["vacio", "solo_espacios"])
def test_los_tres_nombres_son_obligatorios(copia, campo, etiqueta, vacio):
    comprobar_rechazo(copia, f"Escribe {etiqueta}.", cliente={campo: vacio})


# ------------------------------------------------------------------ celular

@pytest.mark.parametrize("capturado, guardado", [
    ("33-9000-0001", "3390000001"), ("33 9000 0002", "3390000002"), ("0123456789", "0123456789"),
    ("9990000003", "9990000003"),
])
def test_un_celular_de_10_digitos_con_cualquier_inicio_se_guarda_sin_guiones(copia, capturado, guardado):
    assert guardado not in set(datos.leer_tablas(copia)["clientes"]["telefono_celular"])
    comprobar_alta(copia, cliente={"telefono": capturado})
    assert ultima_fila(copia, "clientes.csv")["telefono_celular"] == guardado
    assert ultima_fila(copia, "historial.csv")["telefono_contacto"] == guardado


@pytest.mark.parametrize("celular", [
    "123456789", "12345678901", "+523312345678", "(33)12345678", "33.1234.5678", "331234567A", "33123456७8",
], ids=["9_digitos", "11_digitos", "con_lada_de_pais", "con_parentesis", "con_puntos", "con_letra",
        "con_digito_no_latino"])
def test_se_rechaza_un_celular_que_no_tiene_exactamente_10_digitos(copia, celular):
    comprobar_rechazo(copia, "El celular debe tener 10 dígitos", cliente={"telefono": celular})


def test_se_rechaza_un_alta_sin_celular(copia):
    comprobar_rechazo(copia, "Escribe el celular", cliente={"telefono": ""})


@pytest.mark.parametrize("formato", ["{0}{1}{2}", "{0}-{1}-{2}", "{0} {1} {2}", "  {0}{1}{2}  "])
def test_se_rechaza_el_celular_de_otro_cliente_aunque_se_escriba_distinto(copia, formato):
    dueno = datos.leer_tablas(copia)["clientes"].iloc[3]
    numero = dueno["telefono_celular"]
    capturado = formato.format(numero[:2], numero[2:6], numero[6:])
    mensaje = comprobar_rechazo(copia, "Ese celular ya es de", cliente={"telefono": capturado})
    assert dueno["id_cliente"] in mensaje


# ------------------------------------------------------------------ correo

@pytest.mark.parametrize("correo", [
    "a@ejemplo.com", "nombre.apellido+taller@correo.ejemplo.com.mx", "n_1-2%3@mi-dominio.mx", "a.b.c@ejemplo.com",
])
def test_se_acepta_un_correo_valido(copia, correo):
    comprobar_alta(copia, cliente={"correo": correo})
    assert ultima_fila(copia, "clientes.csv")["correo"] == correo.upper()


@pytest.mark.parametrize("correo", [
    "sin-arroba.com", "a@", "@ejemplo.com", "a@ejemplo", "a@@ejemplo.com", "a@b@ejemplo.com", "a b@ejemplo.com",
    "a@ejem plo.com", "a@ejemplo..com", "a@.com", "a@ejemplo.com.", "a,b@ejemplo.com",
    "a..b@ejemplo.com", ".a@ejemplo.com", "a.@ejemplo.com", ".@ejemplo.com",  # puntos mal puestos antes de la arroba
])
def test_se_rechaza_un_correo_que_no_es_valido(copia, correo):
    comprobar_rechazo(copia, "El correo no es válido", cliente={"correo": correo})


def test_se_rechaza_un_alta_sin_correo(copia):
    comprobar_rechazo(copia, "Escribe el correo", cliente={"correo": ""})


# ------------------------------------------------------------------ placas

@pytest.mark.parametrize("variante", [
    lambda p: p, lambda p: p.lower(), lambda p: p.replace("-", ""), lambda p: p.replace("-", " "),
], ids=["igual", "minusculas", "sin_guiones", "con_espacios"])
def test_se_rechazan_las_placas_de_otro_auto_aunque_se_escriban_distinto(copia, variante):
    existente = datos.leer_tablas(copia)["automoviles"].iloc[5]
    mensaje = comprobar_rechazo(copia, "ya son del auto", auto={"placas": variante(existente["placas"])})
    assert existente["id_automovil"] in mensaje


# ------------------------------------------------------------------ número de serie: largo y caracteres

def test_el_numero_de_serie_es_de_17_y_las_letras_prohibidas_son_i_o_q():
    assert alta.LARGO_SERIE == 17
    assert sorted(alta.LETRAS_FUERA_DE_SERIE) == ["I", "O", "Q"]
    assert len(SERIE) == 17 and alta.errores_de_serie(SERIE) == []


@pytest.mark.parametrize("letra", LETRAS_PERMITIDAS + [x.lower() for x in LETRAS_PERMITIDAS])
def test_cada_letra_distinta_de_i_o_q_se_acepta_en_el_numero_de_serie(copia, letra):
    cliente, auto, cita = armar(copia, auto={"numero_serie": con_letra(letra, 4)})
    assert auto["numero_serie"][4] == letra.upper()
    assert alta.validar_alta(datos.leer_tablas(copia), cliente, auto, cita, AHORA) == []


@pytest.mark.parametrize("letra", ["I", "O", "Q", "i", "o", "q"])
@pytest.mark.parametrize("posicion", [0, 8, 16], ids=["al_inicio", "en_medio", "al_final"])
def test_un_alta_con_i_o_q_en_el_numero_de_serie_se_rechaza_sin_escribir_nada(copia, letra, posicion):
    mensaje = comprobar_rechazo(
        copia, "nunca lleva las letras I, O ni Q", auto={"numero_serie": con_letra(letra, posicion)})
    assert mensaje.endswith(f"Revisa: {letra.upper()}.")


@pytest.mark.parametrize("letra", ["I", "O", "Q", "i", "o", "q"])
def test_i_o_q_se_detectan_en_cualquiera_de_las_17_posiciones(letra):
    for posicion in range(17):
        errores = alta.errores_de_serie(alta.limpiar_serie(con_letra(letra, posicion)))
        assert len(errores) == 1 and f"Revisa: {letra.upper()}." in errores[0], posicion


def test_si_hay_varias_letras_prohibidas_el_aviso_las_nombra_todas(copia):
    comprobar_rechazo(copia, "Revisa: I, O, Q.", auto={"numero_serie": "qoiZZZZZZZ0000001"})


@pytest.mark.parametrize("digito", list(string.digits))
def test_los_digitos_se_aceptan_incluidos_0_y_1(copia, digito):
    comprobar_alta(copia, auto={"numero_serie": digito * 17})
    assert ultima_fila(copia, "automoviles.csv")["numero_serie"] == digito * 17


def test_un_numero_de_serie_que_mezcla_0_y_1_se_acepta(copia):
    comprobar_alta(copia, auto={"numero_serie": "10101010101010101"})


@pytest.mark.parametrize("largo", [1, 16, 18, 34])
def test_un_numero_de_serie_con_otro_largo_se_rechaza_sin_escribir_nada(copia, largo):
    serie = (SERIE * 2)[-largo:]
    assert len(serie) == largo
    comprobar_rechazo(copia, f"debe tener 17 letras o números (van {largo})", auto={"numero_serie": serie})


@pytest.mark.parametrize("simbolo", ["-", "_", ".", "/", "*", "#", "'", ",", "Ñ", "ñ", "Á", "Ａ", "１", "²"])
def test_un_numero_de_serie_con_algo_que_no_es_letra_o_numero_se_rechaza(copia, simbolo):
    comprobar_rechazo(copia, "solo lleva letras y números", auto={"numero_serie": con_letra(simbolo, 7)})


def test_con_un_simbolo_y_17_caracteres_no_se_culpa_al_largo():
    errores = alta.errores_de_serie(alta.limpiar_serie(con_letra("-", 7)))
    assert len(errores) == 1 and "van 17" not in errores[0]


def test_un_numero_de_serie_corto_y_con_simbolo_dice_las_dos_cosas():
    errores = " ".join(alta.errores_de_serie("ABC-123"))
    assert "solo lleva letras y números" in errores and "(van 7)" in errores


@pytest.mark.parametrize("vacio", ["", "    ", None], ids=["vacio", "solo_espacios", "sin_capturar"])
def test_un_alta_sin_numero_de_serie_se_rechaza(copia, vacio):
    comprobar_rechazo(copia, "Escribe el número de serie.", auto={"numero_serie": vacio})


def test_el_numero_de_serie_se_guarda_sin_espacios_y_en_mayusculas(copia):
    comprobar_alta(copia, auto={"numero_serie": "  zzzzz zzzzz 000 0001 "})
    assert ultima_fila(copia, "automoviles.csv")["numero_serie"] == SERIE


def test_los_espacios_no_cuentan_para_llegar_a_17(copia):
    comprobar_rechazo(copia, "(van 16)", auto={"numero_serie": SERIE[:8] + " " + SERIE[9:]})


@pytest.mark.parametrize("variante", [SERIE, SERIE.lower(), f" {SERIE[:9]} {SERIE[9:]} "],
                         ids=["igual", "minusculas", "con_espacios"])
def test_se_rechaza_el_numero_de_serie_de_otro_auto_aunque_se_escriba_distinto(copia, variante):
    comprobar_alta(copia)  # el primer auto se queda con SERIE
    comprobar_rechazo(
        copia, "Ese número de serie ya está registrado", cliente={"telefono": "3390000099"},
        auto={"placas": "ZZZ-903-Z", "numero_serie": variante}, cita={"hora": "11:00"})


def test_los_autos_que_ya_tenian_i_o_q_en_su_serie_siguen_pudiendo_agendar_cita(copia):
    t = datos.leer_tablas(copia)
    historial = t["historial"]
    con_cita = set(historial.loc[historial["estado_cita"] == "PROGRAMADA", "id_automovil"])
    anteriores = t["automoviles"][t["automoviles"]["numero_serie"].str.upper().str.contains("[IOQ]")
                                  & ~t["automoviles"]["id_automovil"].isin(con_cita)]
    if anteriores.empty:
        anteriores = t["automoviles"][~t["automoviles"]["id_automovil"].isin(con_cita)].head(1)
        ruta = copia / "automoviles.csv"
        tabla = pd.read_csv(ruta, dtype=str, keep_default_na=False)
        tabla.loc[tabla["id_automovil"] == anteriores.iloc[0]["id_automovil"], "numero_serie"] = con_letra("I", 0)
        tabla.to_csv(ruta, index=False, lineterminator="\n", encoding="utf-8")
        t = datos.leer_tablas(copia)
    auto = anteriores.iloc[0]["id_automovil"]
    km = km_minimo(km_registrado(historial_auto(t["historial"], auto), LUNES))
    fila = citas.construir_cita(
        t, auto, MARTES, "11:00", citas.asesores_activos(t["asesores"]).iloc[0]["id_asesor"],
        t["servicios"].iloc[0]["id_servicio"], km, AHORA)
    citas.agendar_cita(fila, AHORA, copia)
    assert ultima_fila(copia, "historial.csv")["id_historial"] == fila["id_historial"]


# ------------------------------------------------------------------ kilometraje

@pytest.mark.parametrize("km", [1, config.KILOMETRAJE_MAXIMO], ids=["uno", "tope"])
def test_un_auto_nuevo_acepta_desde_1_km_hasta_el_tope(copia, km):
    assert config.KILOMETRAJE_MAXIMO == 999_999
    comprobar_alta(copia, cita={"km": km})
    assert ultima_fila(copia, "historial.csv")["kilometraje"] == str(km)


@pytest.mark.parametrize("km, mensaje", [
    (0, "mayor que cero"), ("000", "mayor que cero"), (-1, "mayor que cero"), ("1.5", "mayor que cero"),
    ("", "Captura el kilometraje"), (1_000_000, "no puede pasar de 999,999"),
])
def test_se_rechaza_un_kilometraje_que_no_es_mayor_que_cero_o_pasa_del_tope(copia, km, mensaje):
    comprobar_rechazo(copia, mensaje, cita={"km": km})


# ------------------------------------------------------------------ reglas de cualquier cita

@pytest.mark.parametrize("cambios, mensaje", [
    ({"fecha": LUNES + timedelta(days=6)}, "el domingo el taller está cerrado"),
    ({"fecha": LUNES - timedelta(days=2)}, "La fecha ya pasó"),
    ({"fecha": LUNES, "hora": "10:00"}, "ya pasaron"),
    ({"fecha": MARTES, "hora": "07:30"}, "Las citas son cada 30 minutos"),
    ({"fecha": MARTES, "hora": "14:00"}, "hora de comida"),
    ({"fecha": MARTES, "hora": "14:30"}, "hora de comida"),
    ({"fecha": MARTES, "hora": "17:00"}, "Las citas son cada 30 minutos"),
    ({"fecha": LUNES + timedelta(days=91)}, "hasta 90 días adelante"),
], ids=["domingo", "fecha_pasada", "hora_pasada", "antes_de_abrir", "comida_14_00", "comida_14_30", "al_cerrar",
        "91_dias"])
def test_la_cita_del_alta_cumple_las_reglas_de_horario(copia, cambios, mensaje):
    comprobar_rechazo(copia, mensaje, cita=cambios)


def test_el_alta_acepta_una_cita_justo_a_90_dias(copia):
    ahora = datetime.combine(MARTES, time(10, 0))
    dia_90 = MARTES + timedelta(days=90)
    assert dia_90.weekday() != 6
    comprobar_alta(copia, ahora=ahora, cita={"fecha": dia_90})


def test_el_alta_se_rechaza_con_un_asesor_inactivo(copia):
    cliente, auto, cita = armar(copia)
    ruta = copia / "asesores.csv"
    asesores = pd.read_csv(ruta, dtype=str, keep_default_na=False)
    asesores.loc[asesores["id_asesor"] == cita["id_asesor"], "activo"] = "NO"
    asesores.to_csv(ruta, index=False, lineterminator="\n", encoding="utf-8")
    antes = huellas(copia)
    with pytest.raises(citas.ErrorCita) as error:
        alta.registrar(cliente, auto, cita, AHORA, copia)
    assert len(error.value.errores) == 1 and "está inactivo" in error.value.errores[0]
    assert huellas(copia) == antes


def test_el_alta_no_puede_usar_un_bloque_ocupado_y_si_uno_liberado_al_cancelar(copia):
    _, _, previa = comprobar_alta(copia)
    segundo = {"cliente": {"telefono": "3390000055"},
               "auto": {"placas": "ZZZ-904-Z", "numero_serie": "ZZZZZZZZZZ0000004"}}
    comprobar_rechazo(copia, "ya tiene una cita", **segundo)
    citas.cancelar_cita(previa["id_historial"], copia)
    comprobar_alta(copia, **segundo)


# ------------------------------------------------------------------ las tres filas o ninguna

@pytest.mark.parametrize("archivo", ESCRITOS)
def test_si_no_se_puede_reemplazar_cualquiera_de_los_tres_no_queda_ninguna_fila(copia, monkeypatch, archivo):
    cliente, auto, cita = armar(copia)
    antes = huellas(copia)
    real = datos.os.replace

    def falla_en_uno(origen, destino):
        if destino.name == archivo:
            raise PermissionError("abierto en otro programa")
        real(origen, destino)

    monkeypatch.setattr(datos.os, "replace", falla_en_uno)
    with pytest.raises(OSError, match="No se escribió nada"):
        alta.registrar(cliente, auto, cita, AHORA, copia)
    assert huellas(copia) == antes  # ni filas nuevas ni temporales olvidados


@pytest.mark.parametrize("cual", [1, 2, 3], ids=["primer_temporal", "segundo_temporal", "tercer_temporal"])
def test_si_el_disco_falla_al_escribir_un_temporal_no_se_cambia_nada(copia, monkeypatch, cual):
    cliente, auto, cita = armar(copia)
    antes = huellas(copia)
    real = datos.os.fsync
    llamadas = []

    def disco_lleno(descriptor):
        llamadas.append(descriptor)
        if len(llamadas) == cual:
            raise OSError(28, "No queda espacio en el disco")
        real(descriptor)

    monkeypatch.setattr(datos.os, "fsync", disco_lleno)
    with pytest.raises(OSError, match="No se escribió nada"):
        alta.registrar(cliente, auto, cita, AHORA, copia)
    assert len(llamadas) == cual
    assert huellas(copia) == antes


@pytest.mark.parametrize("archivo", ESCRITOS)
def test_si_uno_de_los_tres_no_se_puede_modificar_con_seguridad_no_se_agrega_ninguna_fila(copia, archivo):
    cliente, auto, cita = armar(copia)
    ruta = copia / archivo
    ruta.write_bytes(ruta.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    antes = huellas(copia)
    with pytest.raises(citas.ErrorCita) as error:
        alta.registrar(cliente, auto, cita, AHORA, copia)
    assert archivo in error.value.errores[0] and "CRLF" in error.value.errores[0]
    assert huellas(copia) == antes


def test_despues_de_una_falla_se_puede_reintentar_y_quedan_las_tres_filas(copia, monkeypatch):
    cliente, auto, cita = armar(copia)
    antes = conteos(copia)

    def falla(*_):
        raise PermissionError("abierto en otro programa")

    monkeypatch.setattr(datos.os, "replace", falla)
    with pytest.raises(OSError):
        alta.registrar(cliente, auto, cita, AHORA, copia)
    monkeypatch.undo()
    alta.registrar(cliente, auto, cita, AHORA, copia)
    assert conteos(copia) == uno_mas(antes)


# ------------------------------------------------------------------ dos altas a la vez

@pytest.mark.parametrize("compartido, mensaje", [
    ("celular", "Ese celular ya es de"),
    ("placas", "ya son del auto"),
    ("serie", "número de serie ya está registrado"),
    ("bloque", "ya tiene una cita"),
])
def test_dos_altas_a_la_vez_que_chocan_en_un_dato_dejan_una_sola(copia, monkeypatch, compartido, mensaje):
    datos_de_cada_una = []
    for numero in (1, 2):
        cambios = {
            "cliente": {"telefono": f"339100000{numero}"},
            "auto": {"placas": f"ZZZ-91{numero}-Z", "numero_serie": f"ZZZZZZZZZZ000001{numero}"},
            "cita": {"hora": f"1{numero}:00"},
        }
        if compartido == "celular":
            cambios["cliente"]["telefono"] = "3391000000"
        elif compartido == "placas":
            cambios["auto"]["placas"] = "ZZZ-910-Z"
        elif compartido == "serie":
            cambios["auto"]["numero_serie"] = SERIE
        else:
            cambios["cita"]["hora"] = "15:00"
        datos_de_cada_una.append(armar(copia, **cambios))

    # Validación lenta a propósito: sin candado, las dos pasarían antes de que alguna escribiera
    validar = alta.validar_alta

    def validar_lento(*argumentos):
        errores = validar(*argumentos)
        reloj.sleep(0.2)
        return errores

    monkeypatch.setattr(alta, "validar_alta", validar_lento)
    salida = threading.Barrier(2)

    def intentar(filas):
        salida.wait(timeout=30)
        try:
            alta.registrar(*filas, AHORA, copia)
            return None
        except citas.ErrorCita as error:
            return error.errores

    antes = conteos(copia)
    with ThreadPoolExecutor(max_workers=2) as grupo:
        resultados = list(grupo.map(intentar, datos_de_cada_una))
    assert sum(r is None for r in resultados) == 1, resultados
    perdedora = next(r for r in resultados if r is not None)
    assert len(perdedora) == 1 and mensaje in perdedora[0], perdedora
    assert conteos(copia) == uno_mas(antes)
    assert not list(copia.glob("*.tmp"))
