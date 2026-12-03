"""Alerta «Posible servicio por fuera» y la promoción que queda pendiente hasta el siguiente servicio.

Todo sobre una copia de datos_demo/ en una carpeta temporal y con un reloj fijo, muy posterior a lo registrado.
Cada prueba agrega a la copia su propio auto (sin historial) y le hace sus visitas.
"""

import hashlib
import shutil
from datetime import date, datetime, time, timedelta

import pytest

import alta_cliente
import citas
import config
import datos
import registro_servicio as rs
from mantenimiento import historial_auto

LUNES = date(2040, 3, 5)
AHORA = datetime.combine(LUNES, time(10, 0))
NOTA = "PROMO 10% SIGUIENTE SERVICIO"


@pytest.fixture
def copia(tmp_path):
    """Copia de datos_demo/ en una carpeta temporal."""
    destino = tmp_path / "datos"
    shutil.copytree(config.CARPETA_DEMO, destino)
    return destino


@pytest.fixture
def auto(copia):
    """Un auto nuevo, sin ningún registro en el historial, agregado a la copia."""
    t = datos.leer_tablas(copia)
    fila = alta_cliente.construir_auto(
        t, t["clientes"].iloc[0]["id_cliente"], t["modelos"].iloc[0]["id_modelo"], 2030, "ZZZ-900-Z", "Gris",
        "ZZZZZZZZZZ0009001", AHORA)
    ruta = copia / "automoviles.csv"
    columnas = list(t["automoviles"].columns)
    texto = ruta.read_text(encoding="utf-8")
    ruta.write_text(texto + datos.linea_csv(fila, columnas), encoding="utf-8", newline="")
    return fila["id_automovil"]


def huellas(carpeta):
    return {a.name: hashlib.sha256(a.read_bytes()).hexdigest() for a in sorted(carpeta.iterdir())}


def semana(n):
    """Un lunes a las 10:00, `n` semanas después del primero."""
    return AHORA + timedelta(weeks=n)


def filas_del_auto(carpeta, id_auto):
    return historial_auto(datos.leer_tablas(carpeta)["historial"], id_auto)


def agendar(carpeta, id_auto, km, ahora, hora="10:30"):
    t = datos.leer_tablas(carpeta)
    asesor = citas.asesores_activos(t["asesores"]).iloc[0]["id_asesor"]
    fila = citas.construir_cita(t, id_auto, ahora.date(), hora, asesor, t["servicios"].iloc[0]["id_servicio"], km, ahora)
    citas.agendar_cita(fila, ahora, carpeta)
    return fila


def armar_servicio(carpeta, cita, km, ahora, notas=""):
    """Como la pantalla: calcula la sospecha con el historial de antes de guardar y arma la fila con ella."""
    t = datos.leer_tablas(carpeta)
    sospecha = rs.posible_servicio_por_fuera(historial_auto(t["historial"], cita["id_automovil"]), km, ahora.date())
    fila = rs.construir_servicio(
        rs.cita_por_cumplir(t["historial"], cita["id_historial"]), cita["id_servicio"], km, cita["id_asesor"], notas,
        ahora, rs.id_nuevo(t["historial"]), promocion=sospecha is not None)
    return sospecha, fila


def recibir(carpeta, cita, km, ahora, notas=""):
    sospecha, fila = armar_servicio(carpeta, cita, km, ahora, notas)
    rs.registrar_servicio(fila, ahora, carpeta)
    return sospecha, fila


def visita(carpeta, id_auto, km_cita, km_servicio, ahora, hora="10:30"):
    return recibir(carpeta, agendar(carpeta, id_auto, km_cita, ahora, hora), km_servicio, ahora)


def sospecha_de(carpeta, id_auto, km, hoy):
    return rs.posible_servicio_por_fuera(filas_del_auto(carpeta, id_auto), km, hoy)


def promocion_de(carpeta, id_auto, hoy):
    return rs.promocion_pendiente(filas_del_auto(carpeta, id_auto), hoy)


# ------------------------------------------------------------------ límites

def test_los_limites_de_la_alerta_son_20_000_km_y_10_por_ciento():
    assert config.KM_SOSPECHA_SERVICIO_FUERA == 20_000
    assert config.DESCUENTO_SERVICIO_FUERA == 10
    assert rs.NOTA_PROMOCION == NOTA
    assert config.MAX_CARACTERES_OBSERVACIONES == 120


@pytest.mark.parametrize("de_mas", [1, 19_999, 20_000])
def test_hasta_20_000_km_desde_el_ultimo_servicio_no_hay_alerta(copia, auto, de_mas):
    visita(copia, auto, 40_000, 40_100, semana(0))
    assert sospecha_de(copia, auto, 40_100 + de_mas, semana(20).date()) is None


@pytest.mark.parametrize("de_mas", [20_001, 20_002, 100_000])
def test_con_mas_de_20_000_km_desde_el_ultimo_servicio_hay_alerta(copia, auto, de_mas):
    visita(copia, auto, 40_000, 40_100, semana(0))
    assert sospecha_de(copia, auto, 40_100 + de_mas, semana(20).date()) == rs.SospechaPorFuera(
        40_100, semana(0).date().isoformat(), de_mas)


# ------------------------------------------------------------------ contra qué se compara

def test_se_compara_con_el_ultimo_servicio_aunque_la_cita_ya_traiga_mas_km(copia, auto):
    visita(copia, auto, 40_000, 50_000, semana(0))
    cita = agendar(copia, auto, 75_000, semana(20))  # al agendar ya reportó 25,000 km más
    sospecha, _ = armar_servicio(copia, cita, 75_001, semana(20))
    assert sospecha == rs.SospechaPorFuera(50_000, semana(0).date().isoformat(), 25_001)


def test_se_compara_con_el_servicio_mas_reciente_y_no_con_uno_anterior(copia, auto):
    visita(copia, auto, 19_000, 20_000, semana(0))
    visita(copia, auto, 39_000, 40_000, semana(20))
    hoy = semana(40).date()
    assert sospecha_de(copia, auto, 60_000, hoy) is None
    assert sospecha_de(copia, auto, 60_001, hoy) == rs.SospechaPorFuera(40_000, semana(20).date().isoformat(), 20_001)


def test_sin_servicios_en_el_taller_se_compara_con_el_km_de_su_cita(copia, auto):
    cita = agendar(copia, auto, 30_000, semana(0))
    assert sospecha_de(copia, auto, 50_000, semana(0).date()) is None
    sospecha, _ = armar_servicio(copia, cita, 50_001, semana(0))
    assert sospecha == rs.SospechaPorFuera(30_000, "", 20_001)


def test_sin_servicios_en_el_taller_manda_el_km_registrado_mas_reciente(copia, auto):
    primera = agendar(copia, auto, 10_000, semana(0))
    citas.cancelar_cita(primera["id_historial"], copia)
    agendar(copia, auto, 40_000, semana(10))
    hoy = semana(10).date()
    assert sospecha_de(copia, auto, 60_000, hoy) is None
    assert sospecha_de(copia, auto, 60_001, hoy) == rs.SospechaPorFuera(40_000, "", 20_001)


def test_un_auto_sin_ningun_registro_no_levanta_alerta(copia, auto):
    assert sospecha_de(copia, auto, config.KILOMETRAJE_MAXIMO, LUNES) is None


# ------------------------------------------------------------------ no impide registrar

@pytest.mark.parametrize("km", [60_101, 500_000, 999_999])
def test_la_alerta_no_impide_registrar_el_servicio(copia, auto, km):
    visita(copia, auto, 40_000, 40_100, semana(0))
    cita = agendar(copia, auto, 40_200, semana(20))
    sospecha, fila = recibir(copia, cita, km, semana(20))
    assert sospecha is not None
    historial = datos.leer_tablas(copia)["historial"]
    guardado = historial[historial["id_historial"] == fila["id_historial"]].iloc[0]
    assert int(guardado["kilometraje"]) == km and guardado["id_cita_origen"] == cita["id_historial"]
    assert historial.loc[historial["id_historial"] == cita["id_historial"], "estado_cita"].iloc[0] == "CUMPLIDA"


# ------------------------------------------------------------------ la promoción

def test_con_20_000_km_exactos_se_registra_sin_nota_de_promocion(copia, auto):
    visita(copia, auto, 40_000, 40_100, semana(0))
    sospecha, fila = visita(copia, auto, 40_200, 60_100, semana(20))
    assert sospecha is None and NOTA not in fila["observaciones"]
    assert promocion_de(copia, auto, semana(20).date()) is None


def test_con_20_001_km_se_guarda_la_nota_y_la_promocion_queda_pendiente(copia, auto):
    visita(copia, auto, 40_000, 40_100, semana(0))
    _, fila = visita(copia, auto, 40_200, 60_101, semana(20))
    assert filas_del_auto(copia, auto).set_index("id_historial").loc[fila["id_historial"], "observaciones"] == NOTA
    assert promocion_de(copia, auto, semana(20).date()) == rs.PromocionPendiente(10, semana(20).date().isoformat())
    assert promocion_de(copia, auto, semana(150).date()) is not None  # no caduca con el tiempo


def test_la_promocion_sigue_pendiente_si_solo_se_agenda_se_cancela_o_no_asiste(copia, auto):
    cita = agendar(copia, auto, 10_000, semana(0))
    recibir(copia, cita, 40_000, semana(0))  # sin servicios previos: 30,000 km más que el de la cita
    esperada = rs.PromocionPendiente(10, semana(0).date().isoformat())

    nueva = agendar(copia, auto, 41_000, semana(10))
    assert promocion_de(copia, auto, semana(10).date()) == esperada
    citas.cancelar_cita(nueva["id_historial"], copia)
    assert promocion_de(copia, auto, semana(10).date()) == esperada

    otra = agendar(copia, auto, 42_000, semana(11))
    citas.marcar_no_asistio([otra["id_historial"]], semana(11).replace(hour=12), copia)
    assert promocion_de(copia, auto, semana(12).date()) == esperada


def test_la_promocion_se_da_por_usada_al_registrar_el_siguiente_servicio(copia, auto):
    visita(copia, auto, 10_000, 40_000, semana(0))
    assert promocion_de(copia, auto, semana(0).date()) is not None
    visita(copia, auto, 41_000, 50_000, semana(20))
    assert promocion_de(copia, auto, semana(20).date()) is None
    assert promocion_de(copia, auto, semana(60).date()) is None


def test_la_promocion_se_usa_aunque_el_siguiente_servicio_sea_el_mismo_dia(copia, auto):
    visita(copia, auto, 10_000, 40_000, semana(0), hora="10:30")
    visita(copia, auto, 40_010, 40_020, semana(0), hora="15:00")
    assert promocion_de(copia, auto, semana(0).date()) is None


def test_si_el_siguiente_servicio_tambien_trae_km_de_mas_queda_pendiente_la_promocion_nueva(copia, auto):
    visita(copia, auto, 10_000, 40_000, semana(0))
    sospecha, _ = visita(copia, auto, 41_000, 60_001, semana(20))
    assert sospecha == rs.SospechaPorFuera(40_000, semana(0).date().isoformat(), 20_001)
    assert promocion_de(copia, auto, semana(20).date()) == rs.PromocionPendiente(10, semana(20).date().isoformat())


def test_la_promocion_no_se_deduce_de_servicios_guardados_sin_la_nota(copia, auto):
    for numero, (km_cita, km_servicio) in enumerate([(10_000, 10_100), (10_200, 90_000)]):
        cita = agendar(copia, auto, km_cita, semana(numero * 20))
        _, fila = armar_servicio(copia, cita, km_servicio, semana(numero * 20))
        rs.registrar_servicio({**fila, "observaciones": ""}, semana(numero * 20), copia)  # como un dato anterior
    assert promocion_de(copia, auto, semana(20).date()) is None


def test_con_89_caracteres_de_notas_se_guardan_completas_junto_con_la_promocion(copia, auto):
    cita = agendar(copia, auto, 10_000, semana(0))
    _, fila = recibir(copia, cita, 40_000, semana(0), notas="a" * 89)
    guardado = filas_del_auto(copia, auto).set_index("id_historial").loc[fila["id_historial"], "observaciones"]
    assert guardado == "A" * 89 + " | " + NOTA and len(guardado) == 120
    assert promocion_de(copia, auto, semana(0).date()) is not None


def test_con_90_caracteres_de_notas_y_promocion_se_rechaza_sin_cambiar_nada(copia, auto):
    cita = agendar(copia, auto, 10_000, semana(0))
    _, fila = armar_servicio(copia, cita, 40_000, semana(0), notas="a" * 90)
    antes = huellas(copia)
    with pytest.raises(citas.ErrorCita) as error:
        rs.registrar_servicio(fila, semana(0), copia)
    assert error.value.errores == [
        "Con la nota de la promoción, las observaciones pueden tener hasta 89 caracteres."]
    assert huellas(copia) == antes
