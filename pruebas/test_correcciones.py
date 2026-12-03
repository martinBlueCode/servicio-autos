"""Pruebas de las correcciones que salieron de la revisión de «Agendar cita».

Validación estricta, lecturas de CSV protegidas, escritura atómica, candado entre procesos,
zona horaria y tope de kilometraje. Siempre sobre copias temporales de los CSV.
"""

import csv
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

import citas
import config
import datos
from mantenimiento import historial_auto, km_minimo, km_registrado

AHORA = datetime(2026, 11, 20, 9, 15)  # viernes
LUNES = date(2026, 11, 23)
SRC = Path(__file__).resolve().parent.parent / "src"


@pytest.fixture
def t(carpeta_temporal):
    return datos.leer_tablas(carpeta_temporal)


def _fila(t, **cambios):
    """Cita válida de un auto sin cita pendiente, el lunes a las 10:00."""
    h = t["historial"]
    auto = next(a for a in t["automoviles"]["id_automovil"]
                if a not in set(h[h["estado_cita"] == "PROGRAMADA"]["id_automovil"]))
    asesor = t["asesores"][t["asesores"]["activo"] == "SI"].iloc[0]["id_asesor"]
    km = km_minimo(km_registrado(historial_auto(h, auto), AHORA.date()))
    fila = citas.construir_cita(t, auto, LUNES, "10:00", asesor, "SRV-ARY", km, AHORA)
    fila.update(cambios)
    return fila


def _bytes(carpeta):
    return (carpeta / "historial.csv").read_bytes()


# ------------------------------------------------------------------ validación estricta

def test_la_fila_de_referencia_es_valida(t):
    assert citas.validar_cita(t, _fila(t), AHORA) == []


@pytest.mark.parametrize("texto", ["20261123", "2026-W48-1", "2026-1-5", "2026-11-23 ", " 2026-11-23", "２０２６-11-23", ""])
def test_fecha_iso_rechaza_formatos_que_fromisoformat_si_acepta(texto):
    assert citas.fecha_iso(texto) is None


def test_fecha_iso_acepta_el_formato_exacto():
    assert citas.fecha_iso("2026-11-23") == date(2026, 11, 23)
    assert citas.fecha_iso("2026-02-30") is None  # no existe


@pytest.mark.parametrize("campo, valor", [
    ("fecha_cita", "20261123"),
    ("fecha_cita", "2026-W48-1"),
    ("fecha_registro", "20261120"),
])
def test_validar_rechaza_fechas_en_otro_formato(t, campo, valor):
    assert citas.validar_cita(t, _fila(t, **{campo: valor}), AHORA)


def test_validar_rechaza_id_con_salto_de_linea(t):
    fila = _fila(t)
    errores = citas.validar_cita(t, {**fila, "id_historial": fila["id_historial"] + "\n"}, AHORA)
    assert any("id del registro" in e for e in errores)


@pytest.mark.parametrize("campo", ["observaciones", "id_asesor", "telefono_contacto"])
def test_validar_rechaza_saltos_de_linea_en_cualquier_campo(t, campo):
    fila = _fila(t)
    errores = citas.validar_cita(t, {**fila, campo: fila[campo] + "\nextra"}, AHORA)
    assert any("saltos de línea" in e for e in errores)


def test_agendar_no_escribe_una_fecha_en_formato_raro(carpeta_temporal, t):
    antes = _bytes(carpeta_temporal)
    with pytest.raises(citas.ErrorCita):
        citas.agendar_cita(_fila(t, fecha_cita="20261123"), AHORA, carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes


def test_linea_csv_rechaza_saltos_de_linea(carpeta_temporal):
    columnas = datos.columnas_historial(carpeta_temporal)
    fila = dict.fromkeys(columnas, "")
    fila["observaciones"] = "uno\ndos"
    with pytest.raises(ValueError, match="saltos de línea"):
        datos.linea_csv(fila, columnas)


def test_hora_limite_ignora_fechas_y_horas_en_formato_raro():
    h = pd.DataFrame([
        {"id_historial": "A", "tipo_registro": "CITA", "fecha_cita": "2026-1-5", "hora_cita": "10:00", "estado_cita": "PROGRAMADA"},
        {"id_historial": "B", "tipo_registro": "CITA", "fecha_cita": "2026-01-05", "hora_cita": "9:00", "estado_cita": "PROGRAMADA"},
        {"id_historial": "C", "tipo_registro": "CITA", "fecha_cita": "2026-01-05", "hora_cita": "10:00", "estado_cita": "PROGRAMADA"},
    ])
    assert list(citas.citas_sin_atender(h, datetime(2026, 11, 20, 18, 0))["id_historial"]) == ["C"]


# ------------------------------------------------------------------ kilometraje máximo

def test_km_maximo_se_acepta_y_uno_mas_se_rechaza(t):
    assert citas.validar_cita(t, _fila(t, kilometraje=str(config.KILOMETRAJE_MAXIMO)), AHORA) == []
    errores = citas.validar_cita(t, _fila(t, kilometraje=str(config.KILOMETRAJE_MAXIMO + 1)), AHORA)
    assert any("no puede pasar de" in e for e in errores)


def test_km_gigante_no_revienta(t):
    errores = citas.validar_cita(t, _fila(t, kilometraje="9" * 30), AHORA)
    assert any("no puede pasar de" in e for e in errores)


# ------------------------------------------------------------------ CSV ilegible durante el guardado

def _dejar_km_vacio(carpeta):
    """Un km vacío en historial.csv: leer_tablas lanza DatosInvalidos."""
    ruta = carpeta / "historial.csv"
    lineas = ruta.read_text(encoding="utf-8").split("\n")
    campos = next(csv.reader([lineas[1]]))
    campos[5] = ""
    lineas[1] = ",".join(campos)
    ruta.write_text("\n".join(lineas), encoding="utf-8", newline="")


def _dejar_fila_rota(carpeta):
    """Una línea con campos de más: pandas lanza ParserError."""
    ruta = carpeta / "historial.csv"
    with open(ruta, "a", encoding="utf-8", newline="") as archivo:
        archivo.write("HS-ROTA1,a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r\n")


@pytest.mark.parametrize("dano", [_dejar_km_vacio, _dejar_fila_rota])
def test_lectura_ilegible_se_convierte_en_error_de_cita_y_no_escribe(carpeta_temporal, dano):
    fila = _fila(datos.leer_tablas(carpeta_temporal))
    dano(carpeta_temporal)
    antes = _bytes(carpeta_temporal)
    for llamada in (
        lambda: citas.agendar_cita(fila, AHORA, carpeta_temporal),
        lambda: citas.cancelar_cita("HS-XXXXX", carpeta_temporal),
        lambda: citas.vista_cancelacion("HS-XXXXX", carpeta_temporal),
        lambda: citas.marcar_no_asistio(["HS-XXXXX"], AHORA, carpeta_temporal),
    ):
        with pytest.raises(citas.ErrorCita, match="No se pudieron leer los datos"):
            llamada()
    assert _bytes(carpeta_temporal) == antes


# ------------------------------------------------------------------ escritura atómica del alta

def test_alta_con_error_de_reemplazo_no_cambia_el_archivo_ni_deja_temporal(carpeta_temporal, t, monkeypatch):
    antes = _bytes(carpeta_temporal)

    def falla(origen, destino):
        raise PermissionError("archivo en uso")

    monkeypatch.setattr(datos.os, "replace", falla)
    with pytest.raises(OSError, match="No se escribió nada"):
        datos.agregar_fila_historial(_fila(t), carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes
    assert not (carpeta_temporal / "historial.csv.tmp").exists()


def test_el_reemplazo_se_reintenta_si_el_archivo_esta_ocupado_un_instante(carpeta_temporal, t, monkeypatch):
    real = datos.os.replace
    llamadas = []

    def inestable(origen, destino):
        llamadas.append(1)
        if len(llamadas) < 3:
            raise PermissionError("otro hilo lo está leyendo")
        real(origen, destino)

    monkeypatch.setattr(datos.os, "replace", inestable)
    antes = _bytes(carpeta_temporal)
    datos.agregar_fila_historial(_fila(t), carpeta_temporal)
    assert len(llamadas) == 3
    assert _bytes(carpeta_temporal).startswith(antes)
    assert len(_bytes(carpeta_temporal)) > len(antes)


def test_alta_conserva_el_formato(carpeta_temporal, t):
    datos.agregar_fila_historial(_fila(t), carpeta_temporal)
    crudo = _bytes(carpeta_temporal)
    assert b"\r" not in crudo and not crudo.startswith(b"\xef\xbb\xbf") and crudo.endswith(b"\n")
    assert not (carpeta_temporal / "historial.csv.tmp").exists()


# ------------------------------------------------------------------ candado entre procesos

_SCRIPT_ALTAS = """
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
import datos
carpeta, prefijo = Path(sys.argv[2]), sys.argv[3]
columnas = datos.columnas_historial(carpeta)
for i in range(8):
    fila = dict.fromkeys(columnas, "")
    fila.update(id_historial=f"HS-{prefijo}{i:03d}", id_automovil="AUT-L7D", id_servicio="SRV-ARY",
                tipo_registro="CITA", fecha_registro="2026-11-20", kilometraje="1",
                fecha_cita="2026-11-21", hora_cita="10:00", telefono_contacto="5528474460",
                estado_cita="CANCELADA", id_asesor="AS-G2Z6W")
    with datos.BLOQUEO_ESCRITURA:
        datos.agregar_fila_historial(fila, carpeta)
"""


def test_tres_procesos_agregando_a_la_vez_no_pierden_filas(carpeta_temporal):
    filas_antes = len(_bytes(carpeta_temporal).decode("utf-8").split("\n"))
    procesos = [
        subprocess.Popen([sys.executable, "-c", _SCRIPT_ALTAS, str(SRC), str(carpeta_temporal), prefijo],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for prefijo in ("AA", "BB", "CC")
    ]
    for proceso in procesos:
        salida, error = proceso.communicate(timeout=120)
        assert proceso.returncode == 0, error.decode("utf-8", "replace")
    texto = _bytes(carpeta_temporal).decode("utf-8")
    assert len(texto.split("\n")) == filas_antes + 24  # 3 procesos × 8 filas, ninguna perdida
    ids = [linea.split(",")[0] for linea in texto.split("\n")[1:] if linea]
    assert len(ids) == len(set(ids))


def test_si_otro_programa_tiene_el_candado_se_avisa_y_no_se_escribe(carpeta_temporal, t, monkeypatch):
    monkeypatch.setattr(datos, "SEGUNDOS_ESPERA_CANDADO", 0.3)
    ajeno = open(datos.RUTA_CANDADO, "a+b")  # otro «programa» con el candado tomado
    datos._tomar_archivo(ajeno)
    try:
        antes = _bytes(carpeta_temporal)
        with pytest.raises(OSError, match="Otro programa está guardando"):
            with datos.BLOQUEO_ESCRITURA:
                datos.agregar_fila_historial(_fila(t), carpeta_temporal)
        assert _bytes(carpeta_temporal) == antes
    finally:
        datos._soltar_archivo(ajeno)
        ajeno.close()
    with datos.BLOQUEO_ESCRITURA:  # ya liberado: se puede tomar de nuevo
        pass


# ------------------------------------------------------------------ zona horaria y horario

def test_el_reloj_del_taller_es_el_de_ciudad_de_mexico_y_sin_zona_adjunta():
    esperado = datetime.now(ZoneInfo("America/Mexico_City")).replace(tzinfo=None)
    ahora = config.ahora()
    assert ahora.tzinfo is None
    assert abs(ahora - esperado) < timedelta(seconds=5)
    assert config.hoy() in (esperado.date(), (esperado + timedelta(seconds=5)).date())


def test_fecha_inicial_no_se_cicla_si_no_hay_dias_habiles(monkeypatch):
    monkeypatch.setattr(config, "DIAS_HABILES", set())
    with pytest.raises(RuntimeError, match="ningún día"):
        citas.fecha_inicial(AHORA)
