"""Pruebas de «Resetear datos» (demo.py): siempre en carpetas temporales, nunca sobre datos/ real."""

import csv
import shutil
from datetime import date, datetime, timedelta

import pytest

import citas
import config
import datos
import demo
import estadisticas

ANCLA = demo.fecha_ancla()
# Fechas de «hoy» para probar: el mismo día, la misma semana, y varios meses y años después
FECHAS = [ANCLA, ANCLA + timedelta(days=3), ANCLA + timedelta(days=6), ANCLA + timedelta(days=52),
          ANCLA + timedelta(days=100), ANCLA + timedelta(days=400), ANCLA + timedelta(days=1000)]


def copia_de_datos(tmp_path):
    """Carpeta temporal con los CSV actuales; la usa resetear() como destino."""
    destino = tmp_path / "datos"
    destino.mkdir()
    for archivo in datos.ARCHIVOS.values():
        shutil.copy2(config.CARPETA_DATOS / archivo, destino / archivo)
    return destino


def filas(carpeta, archivo):
    with open(carpeta / archivo, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ---------- la copia limpia ----------

def test_la_ancla_es_la_fecha_de_registro_mas_reciente_de_la_copia():
    registros = [f["fecha_registro"] for f in filas(config.CARPETA_DEMO, "historial.csv")]
    assert ANCLA == date.fromisoformat(max(registros))


# Lo único que cambia en una cita programada para ponerla hoy o cerrarla si quedó en un día anterior
CAMBIAN_EN_UNA_PROGRAMADA = {"fecha_cita", "hora_cita", "id_asesor", "estado_cita"}


def test_con_la_fecha_ancla_solo_cambian_las_citas_programadas_y_se_agregan_precios():
    textos, resumen = demo.preparar(ANCLA)
    for archivo, texto in textos.items():
        if archivo not in ("precios_servicios.csv", "historial.csv"):
            assert texto == (config.CARPETA_DEMO / archivo).read_text(encoding="utf-8"), archivo
    assert resumen.semanas == 0
    despues = list(csv.DictReader(textos["historial.csv"].splitlines()))
    for a, d in zip(filas(config.CARPETA_DEMO, "historial.csv"), despues, strict=True):
        distintas = {c for c in a if a[c] != d[c]}
        assert distintas <= (CAMBIAN_EN_UNA_PROGRAMADA if a["estado_cita"] == "PROGRAMADA" else set()), a
    originales = filas(config.CARPETA_DEMO, "precios_servicios.csv")
    nuevos = {(f["id_servicio"], f["clase_precio"], f["vigente_desde"]): f["precio_mxn"]
              for f in csv.DictReader(textos["precios_servicios.csv"].splitlines())}
    for f in originales:  # las listas que ya existían se conservan tal cual
        assert nuevos[(f["id_servicio"], f["clase_precio"], f["vigente_desde"])] == f["precio_mxn"]


# ---------- coherencia al resetear para distintas fechas ----------

@pytest.mark.parametrize("hoy", FECHAS)
def test_se_recorre_todo_en_semanas_completas_y_nada_queda_en_el_futuro(tmp_path, hoy):
    destino = copia_de_datos(tmp_path)
    resumen = demo.resetear(hoy, carpeta_datos=destino)
    assert resumen.semanas == (hoy - ANCLA).days // 7
    dias = timedelta(days=resumen.dias)
    antes, despues = filas(config.CARPETA_DEMO, "historial.csv"), filas(destino, "historial.csv")
    assert [f["id_historial"] for f in antes] == [f["id_historial"] for f in despues]  # mismo orden, mismas filas
    for a, d in zip(antes, despues):
        for columna, valor in a.items():
            if a["estado_cita"] == "PROGRAMADA" and columna in CAMBIAN_EN_UNA_PROGRAMADA:
                continue  # algunas se ponen hoy o se cierran (se prueban aparte)
            if columna in demo.COLUMNAS_FECHA["historial"] and valor:
                assert date.fromisoformat(d[columna]) == date.fromisoformat(valor) + dias
            else:
                assert d[columna] == valor, columna  # kilómetros, estados, vínculos, horas: igual
    for d in despues:  # lo registrado nunca queda en el futuro
        assert date.fromisoformat(d["fecha_registro"]) <= hoy
        if d["tipo_registro"] == "SERVICIO_REALIZADO":
            assert date.fromisoformat(d["fecha_servicio"]) <= hoy
    for archivo in ("clientes.csv", "automoviles.csv", "asesores.csv"):
        assert all(date.fromisoformat(f["fecha_alta"]) <= hoy for f in filas(destino, archivo))


@pytest.mark.parametrize("hoy", FECHAS)
def test_las_citas_conservan_dia_de_la_semana_hora_y_bloques(tmp_path, hoy):
    destino = copia_de_datos(tmp_path)
    demo.resetear(hoy, carpeta_datos=destino)
    todas = filas(destino, "historial.csv")
    programadas = [f for f in todas if f["estado_cita"] == "PROGRAMADA"]
    assert all(date.fromisoformat(f["fecha_cita"]) >= hoy for f in programadas)  # ninguna quedó en días anteriores
    assert all(date.fromisoformat(f["fecha_cita"]).weekday() != 6 for f in programadas)  # ninguna en domingo
    bloques = [(f["id_asesor"], f["fecha_cita"], f["hora_cita"]) for f in programadas]
    assert len(set(bloques)) == len(bloques)                                              # nadie con dos citas a la vez
    atendidas = {(f["id_asesor"], f["fecha_cita"], f["hora_cita"]) for f in todas if f["estado_cita"] == "CUMPLIDA"}
    assert not atendidas & {b for b in bloques if b[1] == hoy.isoformat()}  # las de hoy no chocan con las atendidas
    autos = [f["id_automovil"] for f in programadas]
    assert len(set(autos)) == len(autos)                                                  # una programada por auto


@pytest.mark.parametrize("hoy", FECHAS)
def test_queda_de_todo_un_poco_atendidas_por_atender_sin_atender_no_asistio_y_canceladas(tmp_path, hoy):
    destino = copia_de_datos(tmp_path)
    resumen = demo.resetear(hoy, carpeta_datos=destino)
    historial = datos.leer_tablas(destino)["historial"]
    ahora = datetime.combine(hoy, datetime.min.time()).replace(hour=12)
    assert len(citas.citas_por_atender(historial, ahora)) >= 10   # citas por atender en los próximos días
    assert (resumen.servicios, resumen.canceladas) == (1650, 170)
    assert resumen.no_asistio == 177 + (41 - resumen.programadas)  # las 177 de la copia más las que quedaron atrás
    assert len(citas.citas_por_atender(historial, ahora)) + len(citas.citas_sin_atender(historial, ahora)) \
        == resumen.programadas
    assert citas.citas_de_dias_anteriores(historial, ahora).empty  # al entrar no hay nada que cerrar


# ---------- las citas de hoy ----------

SEMANA = [ANCLA + timedelta(days=d) for d in range(7)]  # un día de cada uno, domingo incluido


@pytest.mark.parametrize("hoy", SEMANA + FECHAS[3:])
def test_hoy_quedan_diez_citas_repartidas_y_ninguna_en_domingo(tmp_path, hoy):
    destino = copia_de_datos(tmp_path)
    resumen = demo.resetear(hoy, carpeta_datos=destino)
    t = datos.leer_tablas(destino)
    h = t["historial"]
    de_hoy = h[(h["estado_cita"] == "PROGRAMADA") & (h["fecha_cita"] == hoy.isoformat())]
    assert resumen.de_hoy == len(de_hoy)
    if hoy.weekday() == 6:
        assert de_hoy.empty
        return
    assert len(de_hoy) == demo.CITAS_DE_HOY == 10
    assert set(de_hoy["hora_cita"]) <= set(config.bloques_de_cita())
    assert de_hoy["hora_cita"].min() <= "09:00" and de_hoy["hora_cita"].max() >= "16:00"  # de la mañana a la tarde
    assert (de_hoy["hora_cita"] < "13:00").sum() >= 4 and (de_hoy["hora_cita"] >= "14:00").sum() >= 2
    assert set(de_hoy["id_asesor"]) <= set(citas.asesores_activos(t["asesores"])["id_asesor"])
    assert de_hoy["id_automovil"].is_unique


@pytest.mark.parametrize("hoy", [f for f in SEMANA if f.weekday() != 6])
def test_segun_la_hora_unas_de_hoy_ya_vencieron_y_otras_siguen_pendientes(tmp_path, hoy):
    destino = copia_de_datos(tmp_path)
    demo.resetear(hoy, carpeta_datos=destino)
    h = datos.leer_tablas(destino)["historial"]

    def vencidas_y_pendientes(hora, minuto):
        ahora = datetime(hoy.year, hoy.month, hoy.day, hora, minuto)
        pendientes = citas.citas_por_atender(h, ahora)
        return len(citas.citas_sin_atender(h, ahora)), int((pendientes["fecha_cita"] == hoy.isoformat()).sum())

    assert vencidas_y_pendientes(7, 0) == (0, 10)
    vencidas, pendientes = vencidas_y_pendientes(12, 10)
    assert vencidas >= 3 and pendientes >= 3 and vencidas + pendientes == 10
    assert vencidas_y_pendientes(18, 0) == (10, 0)


def test_preparar_dos_veces_el_mismo_dia_da_lo_mismo():
    assert demo.preparar(ANCLA + timedelta(days=1))[0] == demo.preparar(ANCLA + timedelta(days=1))[0]


@pytest.mark.parametrize("hoy", FECHAS)
def test_hay_una_lista_de_precios_para_cada_anio_y_todo_servicio_tiene_precio(tmp_path, hoy):
    destino = copia_de_datos(tmp_path)
    resumen = demo.resetear(hoy, carpeta_datos=destino)
    t = datos.leer_tablas(destino)
    assert resumen.ultimo_anio_precios == hoy.year
    for anio in range(resumen.primer_anio_precios, hoy.year + 1):
        lista = [p for p in t["precios"].itertuples() if p.vigente_desde == f"{anio}-01-01"]
        assert len(lista) == 16 * 5, anio                                  # 16 servicios × 5 clases por año
    assert (t["precios"]["precio_mxn"] > 0).all()
    servicios = estadisticas.servicios_realizados(t, hoy)
    assert servicios["precio"].notna().all()                              # ningún servicio queda sin precio
    assert estadisticas.hay_precios(servicios, hoy.year) or estadisticas.total_autos(servicios, hoy.year) == 0


def test_los_precios_suben_cada_anio_y_los_de_la_copia_no_cambian(tmp_path):
    destino = copia_de_datos(tmp_path)
    demo.resetear(ANCLA + timedelta(days=400), carpeta_datos=destino)   # 2028: hay que inventar 2027 y 2028
    precios = {(f["id_servicio"], f["clase_precio"], f["vigente_desde"][:4]): int(f["precio_mxn"])
               for f in filas(destino, "precios_servicios.csv")}
    for f in filas(config.CARPETA_DEMO, "precios_servicios.csv"):       # 2025 y 2026 quedan tal cual
        assert precios[(f["id_servicio"], f["clase_precio"], f["vigente_desde"][:4])] == int(f["precio_mxn"])
    de_la_copia = {f["vigente_desde"][:4] for f in filas(config.CARPETA_DEMO, "precios_servicios.csv")}
    for (srv, clase, anio), monto in precios.items():
        siguiente = (srv, clase, str(int(anio) + 1))
        if siguiente in precios and not {anio, siguiente[2]} <= de_la_copia:  # entre dos años de la copia no se toca
            assert precios[siguiente] > monto                                  # cada año generado cuesta más que el anterior
    assert all(m % 100 == 90 for m in precios.values())                # todos terminan en 90


def test_resetear_dos_veces_seguidas_da_lo_mismo(tmp_path):
    destino = copia_de_datos(tmp_path)
    hoy = ANCLA + timedelta(days=200)
    demo.resetear(hoy, carpeta_datos=destino)
    primero = {a: (destino / a).read_bytes() for a in datos.ARCHIVOS.values()}
    demo.resetear(hoy, carpeta_datos=destino)
    assert {a: (destino / a).read_bytes() for a in datos.ARCHIVOS.values()} == primero


def test_restaura_los_datos_aunque_se_hayan_modificado(tmp_path):
    destino = copia_de_datos(tmp_path)
    (destino / "historial.csv").write_text("id_historial\nHS-BASURA\n", encoding="utf-8")
    demo.resetear(ANCLA, carpeta_datos=destino)
    assert (destino / "historial.csv").read_bytes() == demo.preparar(ANCLA)[0]["historial.csv"].encode("utf-8")


# ---------- seguridad al escribir ----------

def test_si_falla_a_mitad_los_archivos_quedan_como_estaban(tmp_path, monkeypatch):
    destino = copia_de_datos(tmp_path)
    antes = {a: (destino / a).read_bytes() for a in datos.ARCHIVOS.values()}
    llamadas = []
    original = datos._reemplazar

    def falla_en_la_cuarta(origen, destino_):
        llamadas.append(destino_.name)
        if len(llamadas) == 4:
            raise PermissionError("archivo abierto en otro programa")
        return original(origen, destino_)

    monkeypatch.setattr(datos, "_reemplazar", falla_en_la_cuarta)
    with pytest.raises(OSError, match="quedaron como estaban"):
        demo.resetear(ANCLA + timedelta(days=100), carpeta_datos=destino)
    assert {a: (destino / a).read_bytes() for a in datos.ARCHIVOS.values()} == antes
    assert not list(destino.glob("*.tmp"))                              # no quedan archivos temporales


def test_si_falta_un_archivo_de_la_copia_no_se_escribe_nada(tmp_path):
    demo_incompleta = tmp_path / "demo"
    shutil.copytree(config.CARPETA_DEMO, demo_incompleta)
    (demo_incompleta / "precios_servicios.csv").unlink()
    destino = copia_de_datos(tmp_path)
    antes = {a: (destino / a).read_bytes() for a in datos.ARCHIVOS.values()}
    with pytest.raises(FileNotFoundError, match="precios_servicios.csv"):
        demo.resetear(ANCLA, carpeta_demo=demo_incompleta, carpeta_datos=destino)
    assert {a: (destino / a).read_bytes() for a in datos.ARCHIVOS.values()} == antes


def test_preparar_no_escribe_nada():
    antes = {a: (config.CARPETA_DATOS / a).stat().st_mtime_ns for a in datos.ARCHIVOS.values()}
    demo.preparar(ANCLA + timedelta(days=500))
    assert {a: (config.CARPETA_DATOS / a).stat().st_mtime_ns for a in datos.ARCHIVOS.values()} == antes


def test_con_hoy_anterior_a_la_ancla_tampoco_queda_nada_en_el_futuro(tmp_path):
    destino = copia_de_datos(tmp_path)
    hoy = ANCLA - timedelta(days=10)
    resumen = demo.resetear(hoy, carpeta_datos=destino)
    assert resumen.semanas == -2
    assert all(date.fromisoformat(f["fecha_registro"]) <= hoy for f in filas(destino, "historial.csv"))


@pytest.mark.parametrize("hoy", SEMANA + FECHAS[3:])
def test_ninguna_cita_por_atender_queda_fuera_del_horario(tmp_path, hoy):
    destino = copia_de_datos(tmp_path)
    demo.resetear(hoy, carpeta_datos=destino)
    programadas = [f for f in filas(destino, "historial.csv") if f["estado_cita"] == "PROGRAMADA"]
    fuera = [(f["id_historial"], f["hora_cita"]) for f in programadas if not config.es_hora_valida(f["hora_cita"])]
    assert not fuera
