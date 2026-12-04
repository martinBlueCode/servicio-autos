"""La app usa la hora de Ciudad de México aunque el servidor esté en UTC.

Estas pruebas no dependen de la hora ni de la zona de la computadora donde se corren: sustituyen el reloj por
el de un servidor en UTC detenido en un momento fijo. Así fallan también en una PC que ya está en México.
"""

import ast
import csv
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

import citas
import config
import datos

RAIZ = Path(__file__).resolve().parent.parent

# Jueves 3/dic/2026 a las 18:00 en Ciudad de México; para un servidor en UTC ya es viernes 4 a las 00:00
SEIS_DE_LA_TARDE = datetime(2026, 12, 4, 0, 0, tzinfo=timezone.utc)


def reloj_de_servidor_utc(instante):
    """Sustituto de `datetime` cuyo reloj es el de un servidor en UTC detenido en `instante`."""

    class Reloj(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return instante.replace(tzinfo=None)  # lo que daría datetime.now() en ese servidor
            return instante.astimezone(tz)

    return Reloj


@pytest.fixture
def servidor_en_utc(monkeypatch):
    """Pone el reloj del servidor en UTC; regresa una función para detenerlo en otro momento."""

    def detener_en(instante):
        monkeypatch.setattr(config, "datetime", reloj_de_servidor_utc(instante))

    detener_en(SEIS_DE_LA_TARDE)
    return detener_en


# ------------------------------------------------------------------ el reloj del taller

@pytest.mark.parametrize("utc, esperado", [
    ((2026, 12, 4, 0, 0), datetime(2026, 12, 3, 18, 0)),   # 6 de la tarde: sigue siendo hoy
    ((2026, 12, 4, 5, 59), datetime(2026, 12, 3, 23, 59)),  # último minuto del día en México
    ((2026, 12, 4, 6, 0), datetime(2026, 12, 4, 0, 0)),     # aquí empieza el día siguiente
    ((2027, 7, 15, 0, 0), datetime(2027, 7, 14, 18, 0)),    # en verano también son 6 horas (sin horario de verano)
    ((2027, 1, 1, 2, 0), datetime(2026, 12, 31, 20, 0)),    # cambio de año
])
def test_hoy_y_ahora_son_los_de_mexico(servidor_en_utc, utc, esperado):
    servidor_en_utc(datetime(*utc, tzinfo=timezone.utc))
    assert config.ahora() == esperado
    assert config.hoy() == esperado.date()


def test_las_citas_de_hoy_no_se_dan_por_pasadas_a_las_6_de_la_tarde(servidor_en_utc, carpeta_temporal):
    historial = datos.leer_tablas(carpeta_temporal)["historial"].head(1).copy()
    historial[["id_historial", "tipo_registro", "estado_cita", "fecha_cita", "hora_cita"]] = [
        "HS-ZONA1", "CITA", citas.ESTADO_PROGRAMADA, "2026-12-03", "16:30"]

    assert citas.citas_de_dias_anteriores(historial, config.ahora()).empty
    # Control: con la hora del servidor la app sí la habría pasado a NO_ASISTIO
    hora_del_servidor = reloj_de_servidor_utc(SEIS_DE_LA_TARDE).now()
    assert list(citas.citas_de_dias_anteriores(historial, hora_del_servidor)["id_historial"]) == ["HS-ZONA1"]


def test_el_calendario_ofrece_las_horas_que_faltan_en_mexico(servidor_en_utc):
    servidor_en_utc(datetime(2026, 12, 3, 16, 0, tzinfo=timezone.utc))  # 10:00 en México
    assert citas.horas_del_dia(date(2026, 12, 3), config.ahora())[0] == "10:30"
    assert citas.fecha_inicial(config.ahora()) == date(2026, 12, 3)

    servidor_en_utc(SEIS_DE_LA_TARDE)  # ya cerró el taller: la primera fecha posible es mañana
    assert citas.horas_del_dia(date(2026, 12, 3), config.ahora()) == []
    assert citas.fecha_inicial(config.ahora()) == date(2026, 12, 4)


# ------------------------------------------------------------------ la app completa

# Se corre en un proceso aparte para que SERVICIO_AUTOS_DATOS apunte a la copia desde que se importa la app
GUION_APP = """
import json, sys
from datetime import datetime, timezone
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import config
from test_zona_horaria import SEIS_DE_LA_TARDE, reloj_de_servidor_utc
config.datetime = reloj_de_servidor_utc(SEIS_DE_LA_TARDE)
from streamlit.testing.v1 import AppTest
app = AppTest.from_file(sys.argv[1] + "/app.py", default_timeout=90).run()
print(json.dumps({
    "errores": [str(x.value) for x in app.exception],
    "html": [x.proto.body for x in app.get("html")],
}))
"""


def test_la_app_en_un_servidor_utc_muestra_hoy_y_respeta_las_citas_de_hoy(carpeta_temporal, tmp_path):
    ruta = carpeta_temporal / "historial.csv"
    with open(ruta, encoding="utf-8", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    modelo = next(f for f in filas if f["tipo_registro"] == "CITA")
    nuevas = [
        dict(modelo, id_historial=id_historial, fecha_registro="2026-12-01", fecha_cita=fecha, hora_cita="16:30",
             estado_cita=citas.ESTADO_PROGRAMADA)
        for id_historial, fecha in (("HS-ZHOY1", "2026-12-03"), ("HS-ZAYER", "2026-12-02"))
    ]
    with open(ruta, "a", encoding="utf-8", newline="") as archivo:
        csv.DictWriter(archivo, fieldnames=list(modelo), lineterminator="\n").writerows(nuevas)

    proceso = subprocess.run(
        [sys.executable, "-c", GUION_APP, str(RAIZ / "src"), str(RAIZ / "pruebas")],
        cwd=tmp_path,  # sin .streamlit/secrets.toml a la vista
        env=dict(os.environ, SERVICIO_AUTOS_DATOS=str(carpeta_temporal), PYTHONIOENCODING="utf-8"),
        capture_output=True, text=True, encoding="utf-8", timeout=180,
    )
    assert proceso.returncode == 0, proceso.stderr
    resultado = json.loads(proceso.stdout.splitlines()[-1])
    assert resultado["errores"] == []

    # Encabezado: sigue siendo jueves 3, no viernes 4
    assert any("Jueves 3 de diciembre de 2026" in bloque for bloque in resultado["html"])
    # Citas: la de ayer pasa a NO_ASISTIO (la app sí hizo el cierre) y la de hoy se queda PROGRAMADA
    with open(ruta, encoding="utf-8", newline="") as archivo:
        estados = {f["id_historial"]: f["estado_cita"] for f in csv.DictReader(archivo)}
    assert estados["HS-ZAYER"] == citas.ESTADO_NO_ASISTIO
    assert estados["HS-ZHOY1"] == citas.ESTADO_PROGRAMADA


# ------------------------------------------------------------------ que nadie use otro reloj

RELOJES = {"now", "today", "utcnow", "fromtimestamp", "utcfromtimestamp", "localtime", "gmtime"}


def _usos_de_un_reloj(archivo):
    """Líneas de un .py que piden la fecha u hora al sistema (o pasan "today"/"now" a una librería)."""
    for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Attribute) and nodo.attr in RELOJES:
            yield nodo.lineno, ast.unparse(nodo)
        elif isinstance(nodo, ast.Constant) and nodo.value in ("today", "now"):
            yield nodo.lineno, repr(nodo.value)


def test_solo_config_pregunta_la_hora_y_con_la_zona_de_mexico():
    """Cualquier fecha u hora de la app debe salir de config.ahora() o config.hoy()."""
    archivos = sorted((RAIZ / "src").rglob("*.py")) + sorted((RAIZ / "herramientas").rglob("*.py"))
    usos = [(a.relative_to(RAIZ).as_posix(), texto) for a in archivos for _linea, texto in _usos_de_un_reloj(a)]
    assert usos == [("src/config.py", "datetime.now")]
    assert "datetime.now(ZONA_HORARIA)" in (RAIZ / "src" / "config.py").read_text(encoding="utf-8")
    assert str(config.ZONA_HORARIA) == "America/Mexico_City"


def test_la_base_de_datos_no_pone_fechas_con_su_propio_reloj():
    """El servidor de la base también está en UTC: las fechas siempre las manda la app."""
    archivos = [RAIZ / "src" / "datos_supabase.py", *sorted(RAIZ.glob("*.sql"))]
    reloj_sql = re.compile(r"\b(now\s*\(|current_date|current_time|current_timestamp|localtimestamp)", re.IGNORECASE)
    assert [a.name for a in archivos if reloj_sql.search(a.read_text(encoding="utf-8"))] == []
