"""Pruebas de «Registrar servicio» (registro_servicio.py): siempre en copias temporales, nunca sobre datos/ real.

No dependen de las fechas de los datos (cambian al resetear): usan un «hoy» fijo muy posterior a todo
lo registrado y una cita creada en la propia copia.
"""

import hashlib
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

import citas
import config
import datos
import registro_servicio as rs
from mantenimiento import km_minimo, km_registrado

# Un lunes lejano: nada de lo registrado en los CSV llega hasta ahí
DIA = date(2040, 3, 5)
while DIA.weekday() != 0:
    DIA += timedelta(days=1)
AHORA = datetime.combine(DIA, datetime.strptime("10:00", "%H:%M").time())


def tablas(carpeta):
    return datos.leer_tablas(carpeta)


def agendar(carpeta, fecha=DIA, hora="10:30", ahora=AHORA):
    """Agenda una cita nueva en la copia (auto sin cita pendiente y asesor activo) y regresa su fila."""
    t = tablas(carpeta)
    con_cita = set(t["historial"].loc[t["historial"]["estado_cita"] == "PROGRAMADA", "id_automovil"])
    auto = next(a for a in t["automoviles"]["id_automovil"] if a not in con_cita)
    asesor = citas.asesores_activos(t["asesores"]).iloc[0]["id_asesor"]
    servicio = t["servicios"].iloc[0]["id_servicio"]
    km = km_minimo(km_registrado(t["historial"][t["historial"]["id_automovil"] == auto], ahora.date()))
    fila = citas.construir_cita(t, auto, fecha, hora, asesor, servicio, km, ahora)
    citas.agendar_cita(fila, ahora, carpeta)
    return fila


def armar(carpeta, cita, km=None, servicio=None, asesor=None, observaciones="", ahora=AHORA):
    t = tablas(carpeta)
    fila_cita = rs.cita_por_cumplir(t["historial"], cita["id_historial"])
    km = int(cita["kilometraje"]) + 500 if km is None else km
    return rs.construir_servicio(
        fila_cita, servicio or cita["id_servicio"], km, asesor or cita["id_asesor"], observaciones, ahora,
        rs.id_nuevo(t["historial"]),
    )


def huellas(carpeta):
    return {c.name: hashlib.sha256(c.read_bytes()).hexdigest() for c in sorted(carpeta.glob("*.csv"))}


# ---------- el caso normal ----------

def test_registra_el_servicio_y_la_cita_pasa_a_cumplida_en_una_sola_escritura(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    antes = huellas(carpeta_temporal)
    fila = armar(carpeta_temporal, cita, observaciones="  Cambio de plumas  ")
    rs.registrar_servicio(fila, AHORA, carpeta_temporal)

    historial = tablas(carpeta_temporal)["historial"]
    cumplida = historial[historial["id_historial"] == cita["id_historial"]].iloc[0]
    assert cumplida["estado_cita"] == "CUMPLIDA"
    servicio = historial[historial["id_historial"] == fila["id_historial"]].iloc[0]
    assert servicio["tipo_registro"] == "SERVICIO_REALIZADO"
    assert servicio["id_cita_origen"] == cita["id_historial"]
    assert servicio["fecha_servicio"] == servicio["fecha_registro"] == DIA.isoformat()
    assert servicio["id_automovil"] == cita["id_automovil"] and servicio["id_asesor"] == cita["id_asesor"]
    assert servicio["observaciones"] == "CAMBIO DE PLUMAS"
    assert servicio["fecha_cita"] == servicio["hora_cita"] == servicio["estado_cita"] == ""
    assert len(historial) == len(tablas(carpeta_temporal)["historial"])
    # Solo cambió historial.csv; los otros 6 CSV quedaron byte por byte igual
    despues = huellas(carpeta_temporal)
    assert [a for a in antes if antes[a] != despues[a]] == ["historial.csv"]


def test_el_resto_del_historial_queda_byte_por_byte_igual(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    antes = (carpeta_temporal / "historial.csv").read_text(encoding="utf-8").split("\n")
    rs.registrar_servicio(armar(carpeta_temporal, cita), AHORA, carpeta_temporal)
    despues = (carpeta_temporal / "historial.csv").read_text(encoding="utf-8").split("\n")
    assert despues[-1] == "" and antes[-1] == ""
    cambiadas = [i for i, (a, d) in enumerate(zip(antes[:-1], despues)) if a != d]  # sin el final vacío del original
    assert len(cambiadas) == 1 and "PROGRAMADA" in antes[cambiadas[0]] and "CUMPLIDA" in despues[cambiadas[0]]
    assert len(despues) == len(antes) + 1  # solo se agregó una línea (la del servicio)


def test_la_proxima_visita_es_a_unos_6_meses_y_no_es_pasada(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    fila = armar(carpeta_temporal, cita)
    assert config.DIAS_PROXIMA_VISITA == 180
    proxima = date.fromisoformat(fila["proxima_visita"])
    assert 180 <= (proxima - DIA).days <= 181 and proxima.weekday() != 6


def test_la_proxima_visita_nunca_cae_en_domingo():
    domingo = date(2027, 5, 23)  # 180 días después de 2026-11-24
    assert (date(2026, 11, 24) + timedelta(days=180)) == domingo and domingo.weekday() == 6
    assert rs.proxima_visita(date(2026, 11, 24)) == date(2027, 5, 24)  # pasa al lunes
    assert rs.proxima_visita(date(2026, 11, 25)) == date(2027, 5, 24)  # 180 días: lunes, queda tal cual


def test_el_cliente_que_llega_antes_de_su_hora_tambien_se_atiende(carpeta_temporal):
    cita = agendar(carpeta_temporal, hora="16:30")  # la cita es en la tarde y son las 10:00
    rs.registrar_servicio(armar(carpeta_temporal, cita), AHORA, carpeta_temporal)
    assert rs.cita_por_cumplir(tablas(carpeta_temporal)["historial"], cita["id_historial"]) is None


def test_el_cliente_que_llega_tarde_a_una_cita_vencida_se_atiende(carpeta_temporal):
    cita = agendar(carpeta_temporal, hora="08:00", ahora=AHORA.replace(hour=7))
    tarde = AHORA.replace(hour=11)  # pasaron mas de 30 min: ya sería «sin atender»
    assert len(citas.citas_sin_atender(tablas(carpeta_temporal)["historial"], tarde)) >= 1
    rs.registrar_servicio(armar(carpeta_temporal, cita, ahora=tarde), tarde, carpeta_temporal)
    assert rs.cita_por_cumplir(tablas(carpeta_temporal)["historial"], cita["id_historial"]) is None


# ---------- lo que no se debe permitir ----------

def test_no_se_registra_un_servicio_sin_cita_ni_con_una_cita_que_ya_no_esta_programada(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    fila = armar(carpeta_temporal, cita)
    citas.cancelar_cita(cita["id_historial"], carpeta_temporal)
    antes = huellas(carpeta_temporal)
    with pytest.raises(citas.ErrorCita, match="ya no está programada"):
        rs.registrar_servicio(fila, AHORA, carpeta_temporal)
    assert huellas(carpeta_temporal) == antes


def test_una_cita_solo_se_cumple_una_vez(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    rs.registrar_servicio(armar(carpeta_temporal, cita), AHORA, carpeta_temporal)
    t = tablas(carpeta_temporal)
    repetido = rs.construir_servicio(
        t["historial"][t["historial"]["id_historial"] == cita["id_historial"]].iloc[0],
        cita["id_servicio"], int(cita["kilometraje"]) + 900, cita["id_asesor"], "", AHORA, rs.id_nuevo(t["historial"]))
    antes = huellas(carpeta_temporal)
    with pytest.raises(citas.ErrorCita):
        rs.registrar_servicio(repetido, AHORA, carpeta_temporal)
    assert huellas(carpeta_temporal) == antes


def test_no_se_registra_el_servicio_de_una_cita_de_un_dia_posterior(carpeta_temporal):
    cita = agendar(carpeta_temporal, fecha=DIA + timedelta(days=1))
    assert not rs.se_puede_registrar(cita, DIA)
    antes = huellas(carpeta_temporal)
    with pytest.raises(citas.ErrorCita, match="día posterior"):
        rs.registrar_servicio(armar(carpeta_temporal, cita), AHORA, carpeta_temporal)
    assert huellas(carpeta_temporal) == antes


def test_el_kilometraje_debe_ser_mayor_que_el_ultimo_registrado(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    antes = huellas(carpeta_temporal)
    fila = armar(carpeta_temporal, cita, km=int(cita["kilometraje"]) - 1)
    with pytest.raises(citas.ErrorCita, match="mayor que el último registrado"):
        rs.registrar_servicio(fila, AHORA, carpeta_temporal)
    igual = armar(carpeta_temporal, cita, km=int(cita["kilometraje"]))  # el mismo de la cita tampoco
    with pytest.raises(citas.ErrorCita, match="mayor que el último registrado"):
        rs.registrar_servicio(igual, AHORA, carpeta_temporal)
    assert huellas(carpeta_temporal) == antes
    rs.registrar_servicio(armar(carpeta_temporal, cita, km=int(cita["kilometraje"]) + 1), AHORA, carpeta_temporal)


@pytest.mark.parametrize("km", ["", "abc", "-5", "12.5", "1000000"])
def test_kilometraje_vacio_o_invalido_no_se_guarda(carpeta_temporal, km):
    cita = agendar(carpeta_temporal)
    fila = {**armar(carpeta_temporal, cita), "kilometraje": km}
    assert rs.validar_servicio(tablas(carpeta_temporal), fila, AHORA)


def test_asesor_inactivo_servicio_inexistente_y_observaciones_largas_no_se_guardan(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    t = tablas(carpeta_temporal)
    fila = armar(carpeta_temporal, cita)
    assert rs.validar_servicio(t, {**fila, "id_servicio": "SRV-XXX"}, AHORA)
    assert rs.validar_servicio(t, {**fila, "id_asesor": "AS-NOEXISTE"}, AHORA)
    assert rs.validar_servicio(t, {**fila, "observaciones": "x" * (config.MAX_CARACTERES_OBSERVACIONES + 1)}, AHORA)
    assert rs.validar_servicio(t, {**fila, "observaciones": "dos\nlíneas"}, AHORA)
    inactivo = t["asesores"][t["asesores"]["activo"] == "NO"]
    if not inactivo.empty:
        assert rs.validar_servicio(t, {**fila, "id_asesor": inactivo.iloc[0]["id_asesor"]}, AHORA)


def test_las_fechas_del_servicio_son_hoy_nunca_futuras(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    t = tablas(carpeta_temporal)
    fila = armar(carpeta_temporal, cita)
    futuro = (DIA + timedelta(days=1)).isoformat()
    assert rs.validar_servicio(t, {**fila, "fecha_servicio": futuro}, AHORA)
    assert rs.validar_servicio(t, {**fila, "fecha_registro": futuro}, AHORA)
    assert rs.validar_servicio(t, {**fila, "proxima_visita": DIA.isoformat()}, AHORA)


def test_si_falla_la_escritura_no_cambia_nada(carpeta_temporal, monkeypatch):
    cita = agendar(carpeta_temporal)
    fila = armar(carpeta_temporal, cita)
    antes = huellas(carpeta_temporal)

    def falla(*_):
        raise PermissionError("archivo abierto en otro programa")

    monkeypatch.setattr(datos, "_reemplazar", falla)
    with pytest.raises(OSError):
        rs.registrar_servicio(fila, AHORA, carpeta_temporal)
    monkeypatch.undo()
    assert huellas(carpeta_temporal) == antes
    assert not list(carpeta_temporal.glob("*.tmp"))


def test_dos_registros_a_la_vez_solo_dejan_uno(carpeta_temporal):
    from concurrent.futures import ThreadPoolExecutor

    cita = agendar(carpeta_temporal)
    filas = [armar(carpeta_temporal, cita, km=int(cita["kilometraje"]) + 100 + i) for i in range(4)]

    def intentar(fila):
        try:
            rs.registrar_servicio(fila, AHORA, carpeta_temporal)
            return True
        except citas.ErrorCita:
            return False

    with ThreadPoolExecutor(4) as pool:
        resultados = list(pool.map(intentar, filas))
    assert sum(resultados) == 1
    h = tablas(carpeta_temporal)["historial"]
    assert (h["id_cita_origen"] == cita["id_historial"]).sum() == 1


def test_asesor_para_servicio_usa_el_de_la_cita_si_sigue_activo(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    t = tablas(carpeta_temporal)
    fila_cita = rs.cita_por_cumplir(t["historial"], cita["id_historial"])
    assert rs.asesor_para_servicio(t["asesores"], fila_cita) == cita["id_asesor"]
    inactiva = fila_cita.copy()
    inactiva["id_asesor"] = "AS-NOEXISTE"
    assert rs.asesor_para_servicio(t["asesores"], inactiva) in set(citas.asesores_activos(t["asesores"])["id_asesor"])


def test_el_servicio_registrado_aparece_en_las_estadisticas_del_dia(carpeta_temporal):
    import estadisticas

    cita = agendar(carpeta_temporal)
    rs.registrar_servicio(armar(carpeta_temporal, cita), AHORA, carpeta_temporal)
    servicios = estadisticas.servicios_realizados(tablas(carpeta_temporal), DIA)
    assert (servicios["fecha"] == str(DIA)).sum() == 1


# ------------------------------------------------------------------ posible servicio por fuera

def historial_del_auto(*filas):
    """Historial de un auto; cada fila es (tipo, fecha, km). La fecha vale para el registro y el servicio."""
    return pd.DataFrame([
        {"tipo_registro": tipo, "fecha_registro": fecha, "kilometraje": km,
         "fecha_servicio": fecha if tipo == "SERVICIO_REALIZADO" else ""}
        for tipo, fecha, km in filas
    ])


def test_se_sospecha_solo_con_mas_de_20000_km():
    h = historial_del_auto(("SERVICIO_REALIZADO", "2026-01-10", 50_000))
    assert config.KM_SOSPECHA_SERVICIO_FUERA == 20_000 and config.DESCUENTO_SERVICIO_FUERA == 10
    assert rs.posible_servicio_por_fuera(h, 60_000, DIA) is None
    assert rs.posible_servicio_por_fuera(h, 70_000, DIA) is None
    assert rs.posible_servicio_por_fuera(h, 70_001, DIA) == rs.SospechaPorFuera(50_000, "2026-01-10", 20_001)


def test_se_compara_contra_el_ultimo_servicio_y_no_contra_el_km_de_la_cita():
    h = historial_del_auto(
        ("SERVICIO_REALIZADO", "2025-03-01", 40_000),
        ("SERVICIO_REALIZADO", "2026-01-10", 50_000),
        ("CITA", "2026-11-20", 90_000),          # la cita ya venía con el km alto
    )
    assert rs.posible_servicio_por_fuera(h, 90_100, DIA) == rs.SospechaPorFuera(50_000, "2026-01-10", 40_100)


def test_sin_servicios_en_el_taller_se_compara_con_el_ultimo_km_registrado():
    h = historial_del_auto(("CITA", "2026-11-20", 30_000))
    assert rs.posible_servicio_por_fuera(h, 50_000, DIA) is None
    assert rs.posible_servicio_por_fuera(h, 50_001, DIA) == rs.SospechaPorFuera(30_000, "", 20_001)
    assert rs.posible_servicio_por_fuera(h.iloc[0:0], 500_000, DIA) is None  # sin historial no hay con qué comparar


def test_la_nota_de_la_promocion_se_agrega_una_sola_vez_y_se_puede_quitar():
    nota = "PROMO 10% SIGUIENTE SERVICIO"
    assert rs.NOTA_PROMOCION == nota
    assert rs.con_nota_de_promocion("") == nota
    assert rs.con_nota_de_promocion("  cambiar plumas ") == f"CAMBIAR PLUMAS | {nota}"
    assert rs.con_nota_de_promocion(f"CAMBIAR PLUMAS | {nota}") == f"CAMBIAR PLUMAS | {nota}"
    assert rs.sin_nota_de_promocion(f"CAMBIAR PLUMAS | {nota}") == "CAMBIAR PLUMAS"
    assert rs.sin_nota_de_promocion(nota) == ""
    assert rs.sin_nota_de_promocion("cambiar plumas") == "CAMBIAR PLUMAS"


def test_la_promocion_queda_pendiente_hasta_el_siguiente_servicio():
    def historial(*filas):  # (fecha, km, observaciones)
        h = historial_del_auto(*[("SERVICIO_REALIZADO", fecha, km) for fecha, km, _ in filas])
        h["observaciones"] = [obs for _, _, obs in filas]
        return h

    con_nota = historial(("2025-01-10", 20_000, ""), ("2026-01-10", 50_000, f"PLUMAS | {rs.NOTA_PROMOCION}"))
    assert rs.promocion_pendiente(con_nota, DIA) == rs.PromocionPendiente(10, "2026-01-10")
    ya_vino = historial(("2026-01-10", 50_000, rs.NOTA_PROMOCION), ("2026-07-10", 60_000, ""))
    assert rs.promocion_pendiente(ya_vino, DIA) is None
    otro_porcentaje = historial(("2026-01-10", 50_000, "PROMO 15% SIGUIENTE SERVICIO"))
    assert rs.promocion_pendiente(otro_porcentaje, DIA).descuento == 15  # se respeta lo que se ofreció
    assert rs.promocion_pendiente(con_nota.iloc[0:0], DIA) is None


def test_la_promocion_se_guarda_se_recuerda_y_se_acaba_con_el_siguiente_servicio(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    auto = cita["id_automovil"]

    def pendiente(hoy):
        h = tablas(carpeta_temporal)["historial"]
        return rs.promocion_pendiente(h[h["id_automovil"] == auto], hoy)

    t = tablas(carpeta_temporal)
    fila_cita = rs.cita_por_cumplir(t["historial"], cita["id_historial"])
    km = int(cita["kilometraje"]) + 50_000
    fila = rs.construir_servicio(fila_cita, cita["id_servicio"], km, cita["id_asesor"], "plumas, aceite", AHORA,
                                 rs.id_nuevo(t["historial"]), promocion=True)
    rs.registrar_servicio(fila, AHORA, carpeta_temporal)
    assert fila["observaciones"] == f"PLUMAS, ACEITE | {rs.NOTA_PROMOCION}"
    assert pendiente(DIA) == rs.PromocionPendiente(10, DIA.isoformat())

    despues = AHORA + timedelta(days=182)          # otro lunes: viene a su siguiente servicio
    t = tablas(carpeta_temporal)
    asesor = citas.asesores_activos(t["asesores"]).iloc[0]["id_asesor"]
    nueva = citas.construir_cita(t, auto, despues.date(), "10:30", asesor, cita["id_servicio"], km + 100, despues)
    citas.agendar_cita(nueva, despues, carpeta_temporal)
    assert pendiente(despues.date()) is not None    # agendar no la consume
    rs.registrar_servicio(armar(carpeta_temporal, nueva, km=km + 9_000, ahora=despues), despues, carpeta_temporal)
    assert pendiente(despues.date()) is None


def test_las_notas_largas_con_promocion_se_rechazan_con_su_limite(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    t = tablas(carpeta_temporal)
    fila_cita = rs.cita_por_cumplir(t["historial"], cita["id_historial"])
    assert rs.MAX_OBSERVACIONES_CON_PROMOCION == 89

    def errores(largo):
        fila = rs.construir_servicio(fila_cita, cita["id_servicio"], int(cita["kilometraje"]) + 50_000,
                                     cita["id_asesor"], "A" * largo, AHORA, rs.id_nuevo(t["historial"]), promocion=True)
        return rs.validar_servicio(t, fila, AHORA)

    assert errores(89) == []
    assert errores(90) == ["Con la nota de la promoción, las observaciones pueden tener hasta 89 caracteres."]


def test_la_sospecha_no_impide_registrar(carpeta_temporal):
    cita = agendar(carpeta_temporal)
    muy_alto = int(cita["kilometraje"]) + 50_000
    rs.registrar_servicio(armar(carpeta_temporal, cita, km=muy_alto), AHORA, carpeta_temporal)
    h = tablas(carpeta_temporal)["historial"]
    assert (h["id_cita_origen"] == cita["id_historial"]).sum() == 1
