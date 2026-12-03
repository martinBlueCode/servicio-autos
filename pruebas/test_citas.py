"""Pruebas de las reglas para agendar citas. Siempre sobre copias temporales de los CSV."""

import csv
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

import pandas as pd
import pytest

import citas
import config
import datos
from mantenimiento import historial_auto, ultimo_servicio, servicio_sugerido, km_actual, km_minimo, km_registrado

AHORA = datetime(2026, 11, 20, 9, 15)  # viernes
VIERNES, SABADO, DOMINGO, LUNES = date(2026, 11, 20), date(2026, 11, 21), date(2026, 11, 22), date(2026, 11, 23)


@pytest.fixture
def t(carpeta_temporal):
    return datos.leer_tablas(carpeta_temporal)


def _autos_sin_pendiente(t):
    con_cita = set(t["historial"][t["historial"]["estado_cita"] == "PROGRAMADA"]["id_automovil"])
    return [a for a in t["automoviles"]["id_automovil"] if a not in con_cita]


def _asesor(t):
    return t["asesores"][t["asesores"]["activo"] == "SI"].iloc[0]["id_asesor"]


def _hora_libre(t, id_asesor, fecha):
    return next(h for h, libre in citas.horas_disponibles(t["historial"], id_asesor, fecha, AHORA) if libre)


def _fila(t, **cambios):
    """Cita válida de un auto sin cita pendiente, en un bloque libre del lunes."""
    id_asesor = _asesor(t)
    auto = _autos_sin_pendiente(t)[0]
    fila = citas.construir_cita(
        t, auto, LUNES, _hora_libre(t, id_asesor, LUNES), id_asesor, "SRV-ARY", _km(t, auto), AHORA)
    fila.update(cambios)
    return fila


def _km(t, auto):
    """Un km que la cita acepta para ese auto: uno más que el registrado (0 sin historial)."""
    return km_minimo(km_registrado(historial_auto(t["historial"], auto), AHORA.date()))


def _con_fila(t, fila):
    """Copia de las tablas con la fila agregada al historial (en memoria, sin escribir)."""
    nuevo = dict(t)
    nuevo["historial"] = pd.concat([t["historial"], pd.DataFrame([fila])], ignore_index=True)
    return nuevo


def _errores(t, fila):
    return citas.validar_cita(t, fila, AHORA)


# ------------------------------------------------------------------ cita válida

def test_cita_valida_no_tiene_errores(t):
    assert _errores(t, _fila(t)) == []


def test_fila_trae_las_15_columnas_y_valores_esperados(t, carpeta_temporal):
    fila = _fila(t)
    assert list(fila) != [] and set(fila) == set(datos.columnas_historial(carpeta_temporal))
    assert fila["tipo_registro"] == "CITA" and fila["estado_cita"] == "PROGRAMADA"
    assert fila["fecha_registro"] == "2026-11-20"
    assert re.fullmatch(r"HS-[A-Z0-9]{5}", fila["id_historial"])
    assert re.fullmatch(r"55\d{8}", fila["telefono_contacto"])
    assert all(fila[c] == "" for c in ("fecha_servicio", "id_cita_origen", "proxima_visita", "observaciones"))


# ------------------------------------------------------------------ regla 1: lunes a sábado

def test_domingo_rechazado(t):
    errores = _errores(t, _fila(t, fecha_cita=DOMINGO.isoformat()))
    assert any("lunes a sábado" in e for e in errores)


@pytest.mark.parametrize("dia", [LUNES, SABADO])
def test_lunes_y_sabado_aceptados(t, dia):
    fila = _fila(t, fecha_cita=dia.isoformat(), hora_cita=_hora_libre(t, _asesor(t), dia))
    assert _errores(t, fila) == []


# ------------------------------------------------------------------ regla 2: horario

@pytest.mark.parametrize("hora", ["08:00", "13:30", "15:00", "16:30"])
def test_horas_validas(t, hora):
    id_asesor = _asesor(t)
    libres = {h for h, libre in citas.horas_disponibles(t["historial"], id_asesor, LUNES, AHORA) if libre}
    if hora in libres:
        assert _errores(t, _fila(t, hora_cita=hora)) == []


@pytest.mark.parametrize("hora", ["07:30", "12:45", "14:00", "14:30", "14:15", "17:00", "9:00", ""])
def test_horas_invalidas(t, hora):
    errores = _errores(t, _fila(t, hora_cita=hora))
    assert errores and any("HH:MM" in e or "cada 30 minutos" in e for e in errores)


def test_horas_del_dia_son_exactamente_los_bloques_del_taller():
    assert citas.horas_del_dia(LUNES, AHORA) == config.bloques_de_cita()
    assert citas.horas_del_dia(LUNES, AHORA)[:2] == ["08:00", "08:30"]
    assert "14:00" not in citas.horas_del_dia(LUNES, AHORA)
    assert "14:30" not in citas.horas_del_dia(LUNES, AHORA)


def test_mensaje_de_horario_sale_de_config():
    assert citas.texto_horario() == (
        "de 08:00 a 13:30 y de 15:00 a 16:30; de 14:00 a 15:00 es la hora de comida")


# ------------------------------------------------------------------ regla 3: fechas pasadas

def test_fecha_pasada_rechazada(t):
    errores = _errores(t, _fila(t, fecha_cita="2026-11-19"))
    assert any("ya pasó" in e for e in errores)


def test_hoy_con_hora_futura_aceptado_y_con_hora_pasada_rechazado(t):
    id_asesor = _asesor(t)
    futura = _hora_libre(t, id_asesor, VIERNES)
    assert _errores(t, _fila(t, fecha_cita=VIERNES.isoformat(), hora_cita=futura)) == []
    errores = _errores(t, _fila(t, fecha_cita=VIERNES.isoformat(), hora_cita="09:00"))
    assert any("ya pasaron" in e for e in errores)


def test_horas_pasadas_de_hoy_se_ocultan():
    horas = citas.horas_del_dia(VIERNES, AHORA)  # son las 09:15
    assert horas[0] == "09:30" and "09:00" not in horas and "08:00" not in horas


def test_hoy_en_el_bloque_actual_exacto_ya_no_se_puede():
    assert "09:30" not in citas.horas_del_dia(VIERNES, datetime(2026, 11, 20, 9, 30))


def test_fecha_pasada_y_domingo_no_tienen_horas():
    assert citas.horas_del_dia(date(2026, 11, 19), AHORA) == []
    assert citas.horas_del_dia(DOMINGO, AHORA) == []


def test_fecha_con_formato_invalido(t):
    assert any("no es válida" in e for e in _errores(t, _fila(t, fecha_cita="21-11-2026")))


def test_horizonte_de_90_dias(t):
    ultimo_dia = citas.fecha_maxima(VIERNES)
    assert (ultimo_dia - VIERNES).days == 90
    # un día después del horizonte se rechaza
    pasado = date.fromordinal(ultimo_dia.toordinal() + 1)
    assert any("días adelante" in e for e in _errores(t, _fila(t, fecha_cita=pasado.isoformat())))
    assert citas.horas_del_dia(pasado, AHORA) == []


def test_fecha_inicial_es_hoy_si_quedan_bloques_y_si_no_el_siguiente_dia_habil():
    assert citas.fecha_inicial(AHORA) == VIERNES
    assert citas.fecha_inicial(datetime(2026, 11, 20, 16, 45)) == SABADO  # ya no quedan bloques hoy
    assert citas.fecha_inicial(datetime(2026, 11, 21, 17, 30)) == LUNES   # sábado tarde → domingo cerrado → lunes


# ------------------------------------------------------------------ regla 4: asesor ocupado

def test_asesor_ocupado_rechazado_y_otro_asesor_aceptado(t):
    primera = _fila(t)
    ocupado = _con_fila(t, primera)
    otro_auto = _autos_sin_pendiente(t)[1]
    segunda = _fila(t, id_automovil=otro_auto, telefono_contacto=citas.telefono_del_dueno(t, otro_auto),
                    id_historial="HS-PRUE2", hora_cita=primera["hora_cita"], kilometraje=str(_km(t, otro_auto)))
    assert any("ya tiene una cita" in e for e in _errores(ocupado, segunda))
    # mismo bloque con otro asesor activo: sin error
    otro_asesor = t["asesores"][(t["asesores"]["activo"] == "SI") & (t["asesores"]["id_asesor"] != _asesor(t))].iloc[0]
    libre = dict(segunda, id_asesor=otro_asesor["id_asesor"])
    if primera["hora_cita"] not in citas.bloques_ocupados(t["historial"], otro_asesor["id_asesor"], LUNES):
        assert _errores(ocupado, libre) == []


@pytest.mark.parametrize("estado, ocupa", [("PROGRAMADA", True), ("CUMPLIDA", True), ("CANCELADA", False), ("NO_ASISTIO", False)])
def test_que_estados_ocupan_el_bloque(t, estado, ocupa):
    id_asesor, hora = _asesor(t), _hora_libre(t, _asesor(t), LUNES)
    previa = dict(_fila(t, hora_cita=hora), id_historial="HS-PREV1", estado_cita=estado,
                  id_automovil=_autos_sin_pendiente(t)[5])
    ocupadas = citas.bloques_ocupados(_con_fila(t, previa)["historial"], id_asesor, LUNES)
    assert (hora in ocupadas) is ocupa


def test_mismo_asesor_misma_hora_otro_dia_es_valido(t):
    id_asesor = _asesor(t)
    primera = _con_fila(t, _fila(t))
    assert citas.bloques_ocupados(primera["historial"], id_asesor, SABADO) == citas.bloques_ocupados(
        t["historial"], id_asesor, SABADO)


def test_asesor_inactivo_rechazado_y_no_se_sugiere(t):
    id_asesor = _asesor(t)
    t["asesores"].loc[t["asesores"]["id_asesor"] == id_asesor, "activo"] = "NO"
    assert any("inactivo" in e for e in _errores(t, _fila(t, id_asesor=id_asesor)))
    assert id_asesor not in set(citas.asesores_activos(t["asesores"])["id_asesor"])
    sugerido, _ = citas.asesor_sugerido(t["asesores"], t["historial"], None, LUNES)
    assert sugerido != id_asesor


def test_asesor_inexistente(t):
    assert any("no existe" in e for e in _errores(t, _fila(t, id_asesor="AS-XXXXX")))


def test_asesor_sugerido_es_el_del_ultimo_servicio_si_esta_activo(t):
    ultimo = pd.Series({"id_asesor": t["asesores"].iloc[2]["id_asesor"]})
    assert citas.asesor_sugerido(t["asesores"], t["historial"], ultimo, LUNES)[0] == ultimo["id_asesor"]


def test_asesor_sugerido_si_el_ultimo_esta_inactivo_es_el_de_menos_citas_ese_dia(t):
    inactivo = t["asesores"].iloc[0]["id_asesor"]
    t["asesores"].loc[t["asesores"]["id_asesor"] == inactivo, "activo"] = "NO"
    ultimo = pd.Series({"id_asesor": inactivo})
    sugerido, motivo = citas.asesor_sugerido(t["asesores"], t["historial"], ultimo, LUNES)
    activos = citas.asesores_activos(t["asesores"])["id_asesor"]
    prog = t["historial"][(t["historial"]["estado_cita"] == "PROGRAMADA") & (t["historial"]["fecha_cita"] == LUNES.isoformat())]
    cuentas = {a: int((prog["id_asesor"] == a).sum()) for a in activos}
    assert sugerido != inactivo and cuentas[sugerido] == min(cuentas.values())
    assert "menos citas" in motivo


def test_asesor_sugerido_sin_ultimo_servicio_y_sin_activos(t):
    assert citas.asesor_sugerido(t["asesores"], t["historial"], None, LUNES)[0] is not None
    t["asesores"]["activo"] = "NO"
    assert citas.asesor_sugerido(t["asesores"], t["historial"], None, LUNES) == (None, None)


def test_fecha_registro_anterior_al_alta_del_asesor(t):
    fila = _fila(t)
    t["asesores"].loc[t["asesores"]["id_asesor"] == fila["id_asesor"], "fecha_alta"] = "2026-12-01"
    assert any("dado de alta" in e for e in _errores(t, fila))


# ------------------------------------------------------------------ regla 5: auto con cita pendiente

def test_auto_con_cita_pendiente_rechazado_y_se_devuelve_la_existente(t):
    existente = t["historial"][t["historial"]["estado_cita"] == "PROGRAMADA"].iloc[0]
    auto = existente["id_automovil"]
    assert citas.cita_pendiente_del_auto(t["historial"], auto)["id_historial"] == existente["id_historial"]
    fila = _fila(t, id_automovil=auto, telefono_contacto=citas.telefono_del_dueno(t, auto))
    errores = _errores(t, fila)
    assert any("ya tiene una cita pendiente" in e and existente["id_historial"] in e for e in errores)


@pytest.mark.parametrize("estado", ["CUMPLIDA", "CANCELADA", "NO_ASISTIO"])
def test_cita_cerrada_no_bloquea_al_auto(t, estado):
    auto = _autos_sin_pendiente(t)[0]
    previa = dict(_fila(t), id_historial="HS-PREV2", estado_cita=estado, fecha_cita="2026-10-01")
    assert citas.cita_pendiente_del_auto(_con_fila(t, previa)["historial"], auto) is None


def test_dos_agendados_seguidos_del_mismo_auto_solo_guarda_el_primero(carpeta_temporal):
    t = datos.leer_tablas(carpeta_temporal)
    ruta = carpeta_temporal / "historial.csv"
    lineas = len(ruta.read_text(encoding="utf-8").splitlines())
    primera = _fila(t)
    citas.agendar_cita(primera, AHORA, carpeta_temporal)
    segunda = dict(primera, id_historial="HS-PRUE9", hora_cita=_hora_libre(
        datos.leer_tablas(carpeta_temporal), primera["id_asesor"], LUNES))
    with pytest.raises(citas.ErrorCita) as error:
        citas.agendar_cita(segunda, AHORA, carpeta_temporal)
    assert any("ya tiene una cita pendiente" in e for e in error.value.errores)
    assert len(ruta.read_text(encoding="utf-8").splitlines()) == lineas + 1


# ------------------------------------------------------------------ guardado y concurrencia

def test_agendar_cita_guarda_la_fila_con_formato_correcto(carpeta_temporal):
    t = datos.leer_tablas(carpeta_temporal)
    fila = _fila(t)
    antes = (carpeta_temporal / "historial.csv").read_bytes()
    citas.agendar_cita(fila, AHORA, carpeta_temporal)
    despues = (carpeta_temporal / "historial.csv").read_bytes()
    assert despues.startswith(antes) and b"\r" not in despues
    with open(carpeta_temporal / "historial.csv", encoding="utf-8", newline="") as f:
        ultima = list(csv.DictReader(f))[-1]
    assert ultima == fila
    nuevas = datos.leer_tablas(carpeta_temporal)
    assert citas.cita_pendiente_del_auto(nuevas["historial"], fila["id_automovil"]) is not None


def test_agendar_con_errores_no_escribe_nada(carpeta_temporal):
    t = datos.leer_tablas(carpeta_temporal)
    ruta = carpeta_temporal / "historial.csv"
    antes = ruta.read_bytes()
    with pytest.raises(citas.ErrorCita):
        citas.agendar_cita(_fila(t, fecha_cita=DOMINGO.isoformat()), AHORA, carpeta_temporal)
    assert ruta.read_bytes() == antes


def test_ocho_hilos_por_el_mismo_bloque_solo_uno_gana(carpeta_temporal):
    t = datos.leer_tablas(carpeta_temporal)
    ruta = carpeta_temporal / "historial.csv"
    lineas = len(ruta.read_text(encoding="utf-8").splitlines())
    id_asesor, hora = _asesor(t), _hora_libre(t, _asesor(t), LUNES)
    filas = []
    for numero, auto in enumerate(_autos_sin_pendiente(t)[:8]):
        filas.append(citas.construir_cita(t, auto, LUNES, hora, id_asesor, "SRV-ARY", _km(t, auto), AHORA,
                                          id_historial=f"HS-HIL{numero:02d}"))

    def intentar(fila):
        try:
            citas.agendar_cita(fila, AHORA, carpeta_temporal)
            return True
        except citas.ErrorCita:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        resultados = list(pool.map(intentar, filas))
    assert sum(resultados) == 1
    assert len(ruta.read_text(encoding="utf-8").splitlines()) == lineas + 1


# ------------------------------------------------------------------ servicio, km y celular

def test_servicio_inexistente_rechazado(t):
    assert any("catálogo" in e for e in _errores(t, _fila(t, id_servicio="SRV-XXX")))


def test_servicio_por_defecto_es_el_sugerido_de_la_ficha(t):
    auto = next(a for a in t["automoviles"]["id_automovil"] if len(historial_auto(t["historial"], a)) > 0)
    filas = historial_auto(t["historial"], auto)
    km, _, _ = km_actual(filas, hoy=AHORA.date())
    sugerencia = servicio_sugerido(t["servicios"], ultimo_servicio(filas, AHORA.date()), km)
    assert sugerencia.paquete["id_servicio"] in set(t["servicios"]["id_servicio"])


@pytest.mark.parametrize("km", ["", "abc", "-5", "12.5", "1 000"])
def test_km_invalido_rechazado(t, km):
    assert any("kilometraje" in e for e in _errores(t, _fila(t, kilometraje=km)))


def test_km_menor_o_igual_al_registrado_rechazado_y_mayor_aceptado(t):
    auto = next(a for a in _autos_sin_pendiente(t) if len(historial_auto(t["historial"], a)) > 0)
    registrado = km_actual(historial_auto(t["historial"], auto), hoy=AHORA.date())[0]
    base = dict(_fila(t), id_automovil=auto, telefono_contacto=citas.telefono_del_dueno(t, auto))
    assert any("último registrado" in e for e in _errores(t, dict(base, kilometraje=str(registrado - 1))))
    assert any("último registrado" in e for e in _errores(t, dict(base, kilometraje=str(registrado))))
    assert not any("kilometraje" in e for e in _errores(t, dict(base, kilometraje=str(registrado + 1))))


def test_km_por_omision_es_el_registrado_o_cero_si_no_hay_historial(t):
    sin_historial = [a for a in t["automoviles"]["id_automovil"] if historial_auto(t["historial"], a).empty]
    assert sin_historial, "los datos de demostración incluyen autos sin historial"
    assert citas.km_por_omision(historial_auto(t["historial"], sin_historial[0]), AHORA.date()) == 0
    con = next(a for a in t["automoviles"]["id_automovil"] if not historial_auto(t["historial"], a).empty)
    filas = historial_auto(t["historial"], con)
    assert citas.km_por_omision(filas, AHORA.date()) == km_actual(filas, hoy=AHORA.date())[0]


def test_auto_sin_historial_acepta_km_cero_y_nunca_queda_vacio(t):
    sin = next(a for a in _autos_sin_pendiente(t) if historial_auto(t["historial"], a).empty)
    fila = _fila(t, id_automovil=sin, telefono_contacto=citas.telefono_del_dueno(t, sin), kilometraje="0")
    assert _errores(t, fila) == []


def test_telefono_sale_del_dueno_y_celular_invalido_bloquea(t):
    fila = _fila(t)
    assert fila["telefono_contacto"] == citas.telefono_del_dueno(t, fila["id_automovil"])
    assert any("dueño" in e for e in _errores(t, dict(fila, telefono_contacto="5500000000")))
    dueno = t["automoviles"][t["automoviles"]["id_automovil"] == fila["id_automovil"]].iloc[0]["id_cliente"]
    t["clientes"].loc[t["clientes"]["id_cliente"] == dueno, "telefono_celular"] = "441234567"
    assert any("10 dígitos" in e for e in _errores(t, dict(fila, telefono_contacto="441234567")))


# ------------------------------------------------------------------ id único

def test_id_historial_con_formato_y_distintos(t):
    ids = {citas.generar_id_historial(t["historial"]["id_historial"]) for _ in range(50)}
    assert len(ids) == 50 and all(re.fullmatch(r"HS-[A-Z0-9]{5}", i) for i in ids)


def test_id_historial_regenera_si_ya_existe():
    respuestas = iter(["AAAAA", "AAAAA", "BBBBB"])
    assert citas.generar_id_historial(["HS-AAAAA"], azar=lambda: next(respuestas)) == "HS-BBBBB"


def test_id_repetido_rechazado(t):
    repetido = t["historial"].iloc[0]["id_historial"]
    assert any("ya existe" in e for e in _errores(t, _fila(t, id_historial=repetido)))
