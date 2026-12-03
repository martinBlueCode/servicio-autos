"""Pruebas de «Cliente nuevo» (alta_cliente.py): siempre en copias temporales, nunca sobre datos/ real.

No dependen de las fechas de los datos (cambian al resetear): usan un «hoy» fijo muy posterior a todo lo registrado.
"""

import hashlib
from datetime import date, datetime, timedelta

import pytest

import alta_cliente as alta
import busqueda
import citas
import datos
import mantenimiento

# Un lunes lejano: nada de lo registrado en los CSV llega hasta ahí
DIA = date(2040, 3, 5)
while DIA.weekday() != 0:
    DIA += timedelta(days=1)
AHORA = datetime.combine(DIA, datetime.strptime("10:00", "%H:%M").time())
ESCRITOS = ["automoviles.csv", "clientes.csv", "historial.csv"]


def tablas(carpeta):
    return datos.leer_tablas(carpeta)


def celular_libre(t):
    usados = set(t["clientes"]["telefono_celular"])
    return next(f"55{n:08d}" for n in range(1, 10_000) if f"55{n:08d}" not in usados)


def armar(carpeta, cliente=None, auto=None, cita=None, ahora=AHORA):
    """(tablas, cliente, auto, cita) de un alta válida; cada diccionario cambia lo que se capturó."""
    t = tablas(carpeta)
    c = {"nombre": "Prueba", "apellido_paterno": "Nueva", "apellido_materno": "Demo",
         "telefono": celular_libre(t), "correo": "prueba.nueva@ejemplo.com", **(cliente or {})}
    a = {"id_modelo": t["modelos"].iloc[0]["id_modelo"], "anio": 2020, "placas": "ZZZ-000-Z", "color": "Gris",
         "numero_serie": "ZZZZZZZZZZ0000001", **(auto or {})}
    km = (cita or {}).get("km", 49_800)
    sugerido = mantenimiento.servicio_sugerido(t["servicios"], None, 49_800).paquete["id_servicio"]
    ct = {"fecha": DIA, "hora": "10:30", "id_asesor": citas.asesores_activos(t["asesores"]).iloc[0]["id_asesor"],
          "id_servicio": sugerido, **(cita or {}), "km": km}
    fila_cliente = alta.construir_cliente(t, ahora=ahora, **c)
    fila_auto = alta.construir_auto(t, fila_cliente["id_cliente"], ahora=ahora, **a)
    fila_cita = alta.construir_cita(t, fila_cliente, fila_auto, ct["fecha"], ct["hora"], ct["id_asesor"],
                                    ct["id_servicio"], ct["km"], ahora)
    return t, fila_cliente, fila_auto, fila_cita


def errores(carpeta, **cambios):
    t, cliente, auto, cita = armar(carpeta, **cambios)
    return " ".join(alta.validar_alta(t, cliente, auto, cita, AHORA))


def huellas(carpeta):
    return {c.name: hashlib.sha256(c.read_bytes()).hexdigest() for c in sorted(carpeta.glob("*.csv"))}


# ---------- el caso normal ----------

def test_registra_cliente_auto_y_cita_sin_tocar_lo_que_ya_habia(carpeta_temporal):
    originales = {c.name: c.read_bytes() for c in carpeta_temporal.glob("*.csv")}
    _, cliente, auto, cita = armar(carpeta_temporal)
    alta.registrar(cliente, auto, cita, AHORA, carpeta_temporal)

    for nombre, antes in originales.items():
        despues = (carpeta_temporal / nombre).read_bytes()
        if nombre in ESCRITOS:  # lo anterior sigue byte por byte y hay exactamente una línea más
            assert despues.startswith(antes) and despues[len(antes):].count(b"\n") == 1
            assert b"\r" not in despues
        else:
            assert despues == antes
    assert not list(carpeta_temporal.glob("*.tmp"))

    t = tablas(carpeta_temporal)
    assert list(busqueda.buscar_por_telefono(t["clientes"], cliente["telefono_celular"])["id_cliente"]) == [
        cliente["id_cliente"]]
    guardado = t["automoviles"][t["automoviles"]["id_automovil"] == auto["id_automovil"]].iloc[0]
    assert guardado["id_cliente"] == cliente["id_cliente"]
    pendiente = citas.cita_pendiente_del_auto(t["historial"], auto["id_automovil"])
    assert pendiente["id_historial"] == cita["id_historial"]
    assert pendiente["telefono_contacto"] == cliente["telefono_celular"]


def test_guarda_en_mayusculas_y_limpia_lo_capturado(carpeta_temporal):
    t, cliente, auto, cita = armar(
        carpeta_temporal,
        cliente={"nombre": "  maría   josé ", "apellido_paterno": "núñez", "telefono": "56-5487-8963",
                 "correo": " mj@Ejemplo.com "},
        auto={"placas": "zzz 111 z", "color": "rojo", "numero_serie": "zzzzzzzzzz0000002"})
    assert (cliente["nombre"], cliente["apellido_paterno"]) == ("MARÍA JOSÉ", "NÚÑEZ")
    assert cliente["telefono_celular"] == "5654878963" and cliente["correo"] == "MJ@EJEMPLO.COM"
    assert (auto["placas"], auto["color"], auto["numero_serie"]) == ("ZZZ-111-Z", "ROJO", "ZZZZZZZZZZ0000002")


@pytest.mark.parametrize("km, montana", [(49_800, "Fuji"), (50_000, "Mont Blanc"), (170_000, "Vesubio")])
def test_servicio_sugerido_de_un_auto_sin_historial(carpeta_temporal, km, montana):
    servicios = tablas(carpeta_temporal)["servicios"]
    assert mantenimiento.servicio_sugerido(servicios, None, km).paquete["montana"] == montana


def test_el_celular_no_necesita_empezar_con_55(carpeta_temporal):
    _, cliente, auto, cita = armar(carpeta_temporal, cliente={"telefono": "33-1234-5678"})
    alta.registrar(cliente, auto, cita, AHORA, carpeta_temporal)
    assert tablas(carpeta_temporal)["clientes"].iloc[-1]["telefono_celular"] == "3312345678"


# ---------- lo que no se acepta ----------

@pytest.mark.parametrize("cambios, mensaje", [
    ({"cliente": {"nombre": ""}}, "Escribe el nombre"),
    ({"cliente": {"apellido_materno": "R2D2"}}, "apellido materno"),
    ({"cliente": {"telefono": "12345"}}, "10 dígitos"),
    ({"cliente": {"telefono": "123456789"}}, "10 dígitos"),
    ({"cliente": {"telefono": "12345678901"}}, "10 dígitos"),
    ({"cliente": {"telefono": "33-1234-567A"}}, "10 dígitos"),
    ({"cliente": {"correo": "sin-arroba"}}, "correo no es válido"),
    ({"auto": {"id_modelo": None}}, "Elige el modelo"),
    ({"auto": {"anio": None}}, "Elige el año"),
    ({"auto": {"anio": 2050}}, "debe estar entre"),
    ({"auto": {"placas": "AB"}}, "placas deben tener"),
    ({"auto": {"color": None}}, "color"),
    ({"auto": {"numero_serie": "CORTO"}}, "17 letras"),
    ({"cita": {"km": ""}}, "Captura el kilometraje"),
    ({"cita": {"km": 0}}, "mayor que cero"),
    ({"cita": {"km": "abc"}}, "número entero"),
    ({"cita": {"km": 2_000_000}}, "no puede pasar de"),
    ({"cita": {"hora": None}}, "Elige la hora"),
    ({"cita": {"id_servicio": None}}, "Elige el servicio"),
    ({"cita": {"hora": "14:00"}}, "Las citas son cada"),
    ({"cita": {"fecha": DIA + timedelta(days=6)}}, "domingo"),
    ({"cita": {"hora": "09:00"}}, "ya pasaron"),
])
def test_rechaza_datos_incorrectos(carpeta_temporal, cambios, mensaje):
    assert mensaje in errores(carpeta_temporal, **cambios)


def test_no_repite_celular_placas_ni_serie(carpeta_temporal):
    t = tablas(carpeta_temporal)
    dueno, existente = t["clientes"].iloc[0], t["automoviles"].iloc[0]
    texto = errores(carpeta_temporal, cliente={"telefono": dueno["telefono_celular"]}, auto={
        "placas": existente["placas"].replace("-", " ").lower(), "numero_serie": existente["numero_serie"]})
    assert dueno["id_cliente"] in texto and existente["id_automovil"] in texto
    assert "número de serie ya está registrado" in texto


def test_si_alguien_tomo_el_horario_no_se_escribe_nada(carpeta_temporal):
    _, cliente, auto, cita = armar(carpeta_temporal)
    _, otro, otro_auto, otra_cita = armar(
        carpeta_temporal, cliente={"telefono": "5599990002"},
        auto={"placas": "ZZZ-222-Z", "numero_serie": "ZZZZZZZZZZ0000003"})
    alta.registrar(otro, otro_auto, otra_cita, AHORA, carpeta_temporal)
    antes = huellas(carpeta_temporal)
    with pytest.raises(citas.ErrorCita, match="ya tiene una cita"):
        alta.registrar(cliente, auto, cita, AHORA, carpeta_temporal)
    assert huellas(carpeta_temporal) == antes


def test_doble_clic_no_duplica(carpeta_temporal):
    _, cliente, auto, cita = armar(carpeta_temporal)
    alta.registrar(cliente, auto, cita, AHORA, carpeta_temporal)
    antes = huellas(carpeta_temporal)
    with pytest.raises(citas.ErrorCita):
        alta.registrar(cliente, auto, cita, AHORA, carpeta_temporal)
    assert huellas(carpeta_temporal) == antes


def test_si_falla_a_la_mitad_los_tres_archivos_quedan_como_estaban(carpeta_temporal, monkeypatch):
    _, cliente, auto, cita = armar(carpeta_temporal)
    antes = huellas(carpeta_temporal)
    real = datos._reemplazar

    def falla_en_historial(origen, destino):
        if destino.name == "historial.csv":
            raise PermissionError("abierto en otro programa")
        real(origen, destino)

    monkeypatch.setattr(datos, "_reemplazar", falla_en_historial)
    with pytest.raises(OSError, match="No se escribió nada"):
        alta.registrar(cliente, auto, cita, AHORA, carpeta_temporal)
    assert huellas(carpeta_temporal) == antes
    assert not list(carpeta_temporal.glob("*.tmp"))
