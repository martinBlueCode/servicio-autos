"""Pruebas de «Clientes a recuperar». Todo en memoria: no se toca ningún CSV."""

from datetime import date

import pandas as pd
import pytest

import config
import datos
import estilos
import recuperar

HOY = date(2026, 11, 24)

COLUMNAS_HISTORIAL = [
    "id_historial", "id_automovil", "id_servicio", "tipo_registro", "fecha_registro", "kilometraje", "fecha_cita",
    "hora_cita", "telefono_contacto", "estado_cita", "fecha_servicio", "id_cita_origen", "proxima_visita",
    "id_asesor", "observaciones",
]


def _servicio(id_, fecha, km, proxima="", id_servicio="SRV-ARY"):
    return {"id_historial": id_, "id_automovil": "AUT-001", "id_servicio": id_servicio,
            "tipo_registro": "SERVICIO_REALIZADO", "fecha_registro": fecha, "kilometraje": km,
            "fecha_servicio": fecha, "proxima_visita": proxima, "id_asesor": "AS-1"}


def _cita(id_, fecha, estado, hora="10:00", km=10_000):
    return {"id_historial": id_, "id_automovil": "AUT-001", "id_servicio": "SRV-ARY", "tipo_registro": "CITA",
            "fecha_registro": fecha, "kilometraje": km, "fecha_cita": fecha, "hora_cita": hora,
            "estado_cita": estado, "id_asesor": "AS-1"}


def _tablas(*filas):
    """Un cliente con un auto y el historial indicado (las columnas que faltan van vacías)."""
    historial = pd.DataFrame([{c: f.get(c, "") for c in COLUMNAS_HISTORIAL} for f in filas],
                             columns=COLUMNAS_HISTORIAL)
    return {
        "clientes": pd.DataFrame([{"id_cliente": "CL-1", "nombre": "Ana", "apellido_paterno": "Pérez",
                                   "apellido_materno": "Ruiz", "telefono_celular": "5512345678"}]),
        "automoviles": pd.DataFrame([{"id_automovil": "AUT-001", "id_cliente": "CL-1", "id_modelo": "MD-1",
                                      "anio": "2020", "placas": "ABC-123-D"}]),
        "modelos": pd.DataFrame([{"id_modelo": "MD-1", "modelo": "Ranger"}]),
        "servicios": pd.DataFrame([
            {"id_servicio": "SRV-ARY", "kilometraje_servicio": 10_000, "montana": "Arayat"},
            {"id_servicio": "SRV-VSB", "kilometraje_servicio": 20_000, "montana": "Vesubio"},
            {"id_servicio": "SRV-OLI", "kilometraje_servicio": 30_000, "montana": "Olimpo"},
        ]),
        "historial": historial,
        "asesores": pd.DataFrame(),
    }


# ------------------------------------------------------------------ quién entra

def test_entra_con_proxima_visita_vencida_y_cuenta_desde_el_ultimo_servicio():
    t = _tablas(_servicio("HS-1", "2025-01-10", 12_000, proxima="2025-05-10"))
    [c] = recuperar.clientes_a_recuperar(t, HOY)
    assert c.dias_retraso == (HOY - date(2025, 1, 10)).days  # no desde la próxima visita
    assert c.ultima_visita == date(2025, 1, 10)
    assert (c.cliente, c.celular, c.modelo, c.placas) == ("Ana Pérez Ruiz", "5512345678", "Ranger", "ABC-123-D")
    assert (c.ultimo_servicio, c.km, c.servicio_toca) == ("Arayat", 12_000, "Vesubio")
    assert not c.vencido and not c.no_asistio


def test_con_cita_programada_no_entra_ni_aunque_ya_haya_pasado():
    t = _tablas(_servicio("HS-1", "2025-01-10", 12_000, proxima="2025-05-10"), _cita("HS-2", "2026-12-05", "PROGRAMADA"))
    assert recuperar.clientes_a_recuperar(t, HOY) == []
    t = _tablas(_servicio("HS-1", "2025-01-10", 12_000, proxima="2025-05-10"), _cita("HS-2", "2026-11-20", "PROGRAMADA"))
    assert recuperar.clientes_a_recuperar(t, HOY) == []  # sin atender: no se puede agendar otra encima


def test_cita_cancelada_o_cumplida_no_impide_entrar():
    t = _tablas(_servicio("HS-1", "2025-01-10", 12_000, proxima="2025-05-10"), _cita("HS-2", "2025-03-01", "CANCELADA"))
    assert len(recuperar.clientes_a_recuperar(t, HOY)) == 1


def test_no_entra_si_su_proxima_visita_todavia_no_pasa():
    t = _tablas(_servicio("HS-1", "2026-01-10", 12_000, proxima="2026-12-10"))
    assert recuperar.clientes_a_recuperar(t, HOY) == []


def test_entra_si_no_asistio_a_su_ultima_cita_aunque_la_proxima_no_haya_pasado():
    t = _tablas(_servicio("HS-1", "2025-01-10", 12_000, proxima="2026-12-10"), _cita("HS-2", "2026-06-01", "NO_ASISTIO"))
    [c] = recuperar.clientes_a_recuperar(t, HOY)
    assert c.no_asistio


def test_el_no_asistio_viejo_no_cuenta_si_despues_hubo_otra_cita():
    t = _tablas(_servicio("HS-1", "2025-01-10", 12_000, proxima="2026-12-10"),
                _cita("HS-2", "2026-03-01", "NO_ASISTIO"), _cita("HS-3", "2026-04-01", "CANCELADA"))
    assert recuperar.clientes_a_recuperar(t, HOY) == []


def test_con_menos_de_seis_meses_desde_el_ultimo_servicio_no_entra():
    assert recuperar.DIAS_MINIMOS == 180
    t = _tablas(_servicio("HS-1", "2026-05-29", 12_000, proxima="2026-06-30"))  # 179 días
    assert recuperar.clientes_a_recuperar(t, HOY) == []
    t = _tablas(_servicio("HS-1", "2026-05-28", 12_000, proxima="2026-06-30"))  # 180 días
    assert len(recuperar.clientes_a_recuperar(t, HOY)) == 1


def test_sin_servicios_realizados_no_entra():
    t = _tablas(_cita("HS-1", "2025-01-10", "NO_ASISTIO"))
    assert recuperar.clientes_a_recuperar(t, HOY) == []


def test_un_servicio_con_fecha_futura_se_ignora():
    t = _tablas(_servicio("HS-1", "2025-01-10", 12_000, proxima="2025-05-10"),
                _servicio("HS-2", "2027-01-10", 15_000))
    [c] = recuperar.clientes_a_recuperar(t, HOY)
    assert c.ultima_visita == date(2025, 1, 10)


# ------------------------------------------------------------------ qué servicio le toca

def test_servicio_vencido_cuando_el_km_ya_paso_al_siguiente():
    t = _tablas(_servicio("HS-1", "2025-01-10", 12_000, proxima="2025-05-10"), _cita("HS-2", "2025-08-01", "NO_ASISTIO", km=27_000))
    [c] = recuperar.clientes_a_recuperar(t, HOY)
    assert (c.km, c.vencido, c.servicio_toca) == (27_000, True, "Olimpo")


def test_servicio_inexistente_en_el_catalogo_no_rompe_la_lista():
    t = _tablas(_servicio("HS-1", "2025-01-10", 12_000, proxima="2025-05-10", id_servicio="SRV-XXX"))
    [c] = recuperar.clientes_a_recuperar(t, HOY)
    assert c.servicio_toca is None and c.ultimo_servicio == "SRV-XXX"


# ------------------------------------------------------------------ orden y filtro

def test_orden_por_dias_de_retraso_de_mayor_a_menor():
    base = _tablas()["automoviles"].iloc[0].to_dict()
    autos, filas = [], []
    for i, (fecha, id_) in enumerate([("2026-01-10", "AUT-001"), ("2018-03-01", "AUT-002"), ("2024-06-01", "AUT-003")]):
        autos.append({**base, "id_automovil": id_})
        filas.append({**_servicio(f"HS-S{i}", fecha, 12_000, proxima="2026-05-10"), "id_automovil": id_})
    t = _tablas(*filas)
    t["automoviles"] = pd.DataFrame(autos)
    lista = recuperar.clientes_a_recuperar(t, HOY)
    assert [c.id_automovil for c in lista] == ["AUT-002", "AUT-003", "AUT-001"]


def test_separa_por_recuperar_y_perdidos_en_los_dos_años():
    assert recuperar.DIAS_PERDIDO == 730
    base = _tablas()["automoviles"].iloc[0].to_dict()
    # Hoy 2026-11-24: 730 días atrás es 2024-11-24; un día más es 2024-11-23
    fechas = [("AUT-001", "2026-05-28"), ("AUT-002", "2024-11-24"), ("AUT-003", "2024-11-23"), ("AUT-004", "2018-03-01")]
    filas = [{**_servicio(f"HS-{i}", f, 12_000, proxima="2026-05-10"), "id_automovil": a} for i, (a, f) in enumerate(fechas)]
    t = _tablas(*filas)
    t["automoviles"] = pd.DataFrame([{**base, "id_automovil": a} for a, _ in fechas])
    por_recuperar, perdidos = recuperar.separar(recuperar.clientes_a_recuperar(t, HOY))
    assert [c.dias_retraso for c in por_recuperar] == [730, 180]  # el de 2 años justos todavía se recupera
    assert [c.id_automovil for c in perdidos] == ["AUT-004", "AUT-003"]
    assert [c.dias_retraso for c in perdidos] == sorted((c.dias_retraso for c in perdidos), reverse=True)


# ------------------------------------------------------------------ escala de color

def test_la_escala_va_de_azul_hielo_a_rojo_fuego():
    assert estilos.color_retraso(0) == estilos.color_retraso(180) == "#8FD3F4"  # 6 meses: azul hielo
    assert estilos.color_retraso(1826) == estilos.color_retraso(9999) == "#D81E0B"  # 5 años o más: rojo fuego
    for dias, color in estilos.ESCALA_RETRASO:
        assert estilos.color_retraso(dias) == color


def test_cada_dia_mas_de_retraso_es_un_color_mas_calido():
    def rojo_menos_azul(dias):
        r, _, b = estilos._a_rgb(estilos.color_retraso(dias))
        return r - b
    valores = [rojo_menos_azul(d) for d in range(180, 1827, 30)]
    assert valores == sorted(valores)


def test_el_texto_de_los_chips_se_lee_sobre_todo_el_color_de_la_escala():
    for dias in range(180, 2000, 20):
        fondo = estilos.color_retraso(dias)
        assert estilos.texto_sobre(fondo) in ("#FFFFFF", estilos.AZUL_MARINO)
    assert estilos.texto_sobre("#D81E0B") == "#FFFFFF" and estilos.texto_sobre("#8FD3F4") == estilos.AZUL_MARINO


def test_las_tarjetas_mas_atrasadas_llevan_mas_color_de_fondo():
    assert estilos._tinte("#D81E0B", 1826) != estilos._tinte("#D81E0B", 180)
    suave, fuerte = (estilos._a_rgb(estilos._tinte("#D81E0B", d)) for d in (180, 1826))
    assert fuerte[1] < suave[1]  # menos verde = más rojo


# ------------------------------------------------------------------ con los datos reales (solo lectura)

def test_con_los_datos_reales_cada_auto_cae_en_un_rango_y_el_orden_es_correcto():
    lista = recuperar.clientes_a_recuperar(datos.leer_tablas(), config.hoy())
    assert lista, "los datos de demostración deberían traer clientes por recuperar"
    assert all(c.dias_retraso >= recuperar.DIAS_MINIMOS for c in lista)
    assert [c.dias_retraso for c in lista] == sorted((c.dias_retraso for c in lista), reverse=True)
    assert len({c.id_automovil for c in lista}) == len(lista)
