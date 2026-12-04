"""Diseño visual de la app: CSS, íconos y bloques HTML (tarjetas, encabezado, etiquetas).

Los colores base viven en .streamlit/config.toml; aquí solo se repiten los que
necesitan los bloques HTML propios. Todo texto que viene de los CSV se escapa.
"""

from html import escape
from pathlib import Path
from urllib.parse import quote

import streamlit as st

from config import NOMBRE_APP, NOMBRE_MARCA

# Paleta (igual que .streamlit/config.toml)
AZUL_MARINO = "#0F2A4A"
AZUL_ACERO = "#1F4E8C"
AZUL_NIEBLA = "#E8F0FA"
AZUL_MENU = "#92C7DE"  # sección abierta en el menú (azul cielo; lleva letra azul marino para que se lea)
AZUL_MENU_RAYA = "#688296"  # línea de abajo de la sección abierta (color elegido por el usuario)
FONDO = "#F4F6F9"
BORDE = "#D6DEE8"
TEXTO = "#1B2633"
TEXTO_SUAVE = "#556476"

# Imagen de fondo de toda la pantalla: copia ligera de src/images/lobo-1.jpg en src/static/
# (Streamlit la sirve en app/static/ por enableStaticServing en .streamlit/config.toml).
# Las direcciones van SIN «/» al inicio: en Streamlit Cloud la app vive en una subcarpeta del dominio
# (/~/+/) y con la barra las imágenes se piden a la raíz y no cargan.
# OPACIDAD_FONDO = cuánto se ve la imagen: 0.25 = 25 % (el resto se aclara con el color de la página).
IMAGEN_FONDO = "app/static/fondo.jpg"
# Logo del encabezado: copia ligera de src/images/logo-1.jpg
IMAGEN_LOGO = "app/static/logo.svg"
OPACIDAD_FONDO = 0.65  # 35 % de transparencia
# NEGRO_FONDO = capa negra encima de la imagen: 0.40 = 40 % de negro (la oscurece).
NEGRO_FONDO = 0.00

# Panel blanco global detrás de todo el contenido: blanco con 75 % de opacidad (deja ver el fondo)
OPACIDAD_PANEL = 0.75

# Nombre de la marca en el encabezado: amarillo-naranja sobre el azul marino
AMARILLO_NARANJA = "#FFB020"

# Tarjeta «Auto que recibe el servicio» (naranja claro)
NARANJA_FONDO = "#FFF1E0"
NARANJA_BORDE = "#F2C998"
NARANJA_TEXTO = "#8A5300"

# Tonos de las etiquetas de estado: (fondo, texto)
TONOS = {
    "rojo": ("#FBEAEA", "#A12C22"),
    "verde": ("#E6F2EB", "#1D6B45"),
    "ambar": ("#FFF3DC", "#8A5300"),
    "azul": (AZUL_NIEBLA, AZUL_ACERO),
    "gris": ("#D3D7DD", "#374151"),
}

# Tono de las alertas rojas (st.error): igual a redBackgroundColor y redTextColor de .streamlit/config.toml
ROJO_ALERTA_FONDO = "#FBEAEA"
ROJO_ALERTA_TEXTO = "#6E1D16"
ROJO_ALERTA_BORDE = "#E3B5B1"
ROJO_ALERTA_FONDO_HOVER = "#F6D6D3"

# Tamaño de los íconos de teléfono y correo
TAMANO_ICONO = 22

# Íconos de trazo, sin emojis. Se dibujan como imagen de fondo desde el CSS: Streamlit
# elimina los <svg> escritos dentro de st.html, pero el CSS de la app sí se aplica.
_TRAZOS = {
    "telefono": '<rect x="6" y="2" width="12" height="20" rx="2"/><path d="M11 18h2"/>',
    "correo": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    "llave": (
        '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 '
        '7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>'
    ),
    "alerta": '<circle cx="12" cy="12" r="9"/><path d="M12 7v6"/><path d="M12 16.5h.01"/>',
    "ok": '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
}

# Color de cada ícono (los de estado coinciden con el texto de su etiqueta)
_COLOR_ICONO = {
    "telefono": AZUL_ACERO,
    "correo": AZUL_ACERO,
    "llave": "#FFFFFF",
    "alerta": TONOS["rojo"][1],
    "ok": TONOS["verde"][1],
}

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

CSS = f"""
<style>
/* Fondo de pantalla: imagen a toda la pantalla, fija al hacer scroll, aclarada con el color de la página */
.stApp {{ background: linear-gradient(rgba(0, 0, 0, {NEGRO_FONDO:.2f}), rgba(0, 0, 0, {NEGRO_FONDO:.2f})),
  linear-gradient(rgba(244, 246, 249, {1 - OPACIDAD_FONDO:.2f}), rgba(244, 246, 249, {1 - OPACIDAD_FONDO:.2f})),
  url("{IMAGEN_FONDO}") center / cover no-repeat fixed !important; }}
[data-testid="stHeader"] {{ background: transparent; }}
/* Panel global: un solo contenedor blanco semitransparente, centrado, detrás de todo el contenido.
   El margen superior evita el encabezado fijo de Streamlit (3.75rem), que si no tapa el título. */
[data-testid="stMainBlockContainer"] {{ background: rgba(255, 255, 255, {OPACIDAD_PANEL}); border: 1px solid rgba(255, 255, 255, 0.8);
  border-radius: 16px; max-width: 1200px; margin: 4.25rem auto 2rem; padding: 1.5rem clamp(0.75rem, 3vw, 2rem) 2rem; }}
.sa-encabezado {{ background: {AZUL_MARINO}; color: #FFFFFF; border-radius: 12px; padding: 14px 20px;
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }}
.sa-marca {{ display: flex; align-items: center; gap: 12px; }}
/* Logo del encabezado: solo la silueta del auto en blanco, directo sobre el azul (sin recuadro).
   El alto es fijo y el ancho se ajusta solo a la proporción de la imagen */
.sa-logo {{ height: 67px; flex: none; display: flex; opacity: 0.85; }} /* 15 % de transparencia */
.sa-logo img {{ height: 100%; width: auto; max-width: 100%; display: block; object-fit: contain; }}
/* En celular todo el encabezado va centrado y apilado: logo arriba, «Servicio y mantenimiento» debajo,
   «martinBlue» en su propia línea y después el subtítulo y la fecha */
@media (max-width: 640px) {{
  .sa-encabezado {{ justify-content: center; text-align: center; }}
  .sa-logo {{ height: 51px; }}
  .sa-marca {{ flex-direction: column; align-items: center; gap: 10px; }}
  .sa-encabezado .sa-titulo-app {{ font-size: calc(clamp(1.125rem, 5.6vw, 1.5rem) - 4pt); }} /* 4 pt menos */
  .sa-encabezado .sa-marca-nombre {{ display: block; font-size: clamp(1.75rem, 9vw, 2.25rem); }}
}}
.sa-titulo-app {{ font-size: calc(1.25rem + 10pt); font-weight: 700; line-height: 1.2; }}
.sa-marca-nombre {{ font-size: calc(1.25rem + 5px + 10pt); font-weight: 700; color: {AMARILLO_NARANJA}; }}
.sa-subtitulo-app {{ font-size: calc(0.875rem + 3pt); color: #B9C8DB; }}
.sa-fecha {{ font-size: 0.875rem; color: #B9C8DB; }}
.sa-chips {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.sa-chip {{ display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px;
  font-size: 0.8125rem; font-weight: 700; white-space: nowrap; }}
.sa-chip-grande {{ padding: 7px 14px; font-size: 0.9375rem; }}
.sa-id {{ padding: 2px 8px; border-radius: 6px; background: {FONDO}; border: 1px solid {BORDE};
  font-size: 0.8125rem; color: {TEXTO_SUAVE}; white-space: nowrap; }}
.sa-icono {{ display: inline-flex; vertical-align: middle; flex: none; }}
.sa-prop {{ background: {AZUL_NIEBLA}; border: 1px solid #C5D6EC; border-radius: 12px; padding: 20px 24px;
  display: flex; align-items: center; gap: 18px; min-width: 0; font-size: 1.125rem; }}
.sa-prop-avatar {{ flex: none; width: 68px; height: 68px; border-radius: 50%; background: {AZUL_ACERO}; color: #FFFFFF;
  display: flex; align-items: center; justify-content: center; font-size: 1.6rem; font-weight: 700; }}
.sa-prop-datos {{ display: flex; flex-direction: column; gap: 8px; min-width: 0; }}
.sa-prop-nombre {{ font-size: clamp(1.5rem, 4.5vw, 2rem); font-weight: 700; color: {AZUL_MARINO}; line-height: 1.15;
  overflow-wrap: anywhere; }}
.sa-prop-contacto {{ display: inline-flex; align-items: center; gap: 10px; min-width: 0; overflow-wrap: anywhere; font-size: 1.125rem; }}
.sa-prop .sa-id {{ background: #FFFFFF; font-size: 0.9375rem; padding: 3px 10px; }}
.sa-prop a {{ color: {AZUL_ACERO}; }}
.sa-prop a[href^="tel:"] {{ text-decoration: none; font-weight: 600; }}
/* En celular: menos relleno, avatar más chico y arriba (no centrado en una tarjeta alta), texto que sí cabe
   y áreas de contacto de 44 px para tocar el celular (llama) o el correo */
@media (max-width: 640px) {{
  .sa-prop {{ padding: 16px; gap: 12px; align-items: flex-start; font-size: 1rem; }}
  .sa-prop-avatar {{ width: 48px; height: 48px; font-size: 1.1rem; }}
  .sa-prop-contacto {{ min-height: 44px; font-size: 1rem; gap: 8px; }}
  .sa-prop .sa-ic {{ width: 24px !important; height: 24px !important; }}
}}
/* Secciones: sin fondo propio (lo da el panel global). Buscador e historial van sin contorno;
   «Clientes encontrados» conserva su borde. */
.st-key-buscador, .st-key-historial {{ background: transparent; border: none; padding: 16px 20px; }}
.st-key-buscador .sa-chip {{ font-size: calc(0.8125rem + 3pt); padding: 5px 14px; }}
/* Campo de búsqueda más grande: letra de 20 px, más alto y con la lupa más grande */
.st-key-buscador [data-testid="stTextInputRootElement"] {{ min-height: 3.25rem; }}
.st-key-buscador [data-testid="stTextInputField"] {{ font-size: calc(20px + 5pt); }}
.st-key-buscador [data-testid="stTextInputField"]::placeholder {{ font-size: calc(1rem + 1pt); }}
.st-key-buscador [data-testid="stTextInputField"] {{ text-overflow: ellipsis; }}
.st-key-buscador [data-testid="stTextInputRootElement"] {{ min-height: 3.75rem; }}
/* Filas de «Autos encontrados»: texto 3 pt más grande. Cada auto va en dos líneas (modelo y placas;
   color, propietario e ID), separado del siguiente por una línea, y su botón es más alto y legible */
.st-key-autos_encontrados .sa-renglon, .st-key-recuperar .sa-renglon {{ font-size: calc(1rem + 3pt); }}
.st-key-autos_encontrados [class*="st-key-fila_auto_"],
.st-key-recuperar [class*="st-key-fila_recuperar_"] {{ border: 1px solid {BORDE}; border-left-width: 8px; border-radius: 12px;
  padding: 14px 18px; margin-bottom: 12px; background: #FFFFFF; }}
/* Leyenda de la escala de color del retraso: de azul hielo (frío) a rojo fuego (urgente) */
.sa-leyenda {{ margin: 4px 0 14px; }}
.sa-leyenda-barra {{ height: 12px; border-radius: 6px; border: 1px solid {BORDE}; }}
.sa-leyenda-marcas {{ display: flex; justify-content: space-between; gap: 12px; margin-top: 4px; color: {TEXTO_SUAVE}; font-size: 0.875rem; }}
.st-key-autos_encontrados .sa-auto-linea2, .st-key-recuperar .sa-auto-linea2 {{ margin-top: 4px; row-gap: 4px; }}
@media (max-width: 640px) {{ .st-key-autos_encontrados .sa-auto-propietario {{ flex-basis: 100%; }} }}
.st-key-resultados [data-testid="stButton"] button,
.st-key-recuperar [data-testid="stButton"] button,
.st-key-autos_encontrados [data-testid="stButton"] button {{ min-height: 2.75rem; }}
.st-key-resultados [data-testid="stButton"] button p,
.st-key-recuperar [data-testid="stButton"] button p,
.st-key-autos_encontrados [data-testid="stButton"] button p {{ font-size: 1rem; font-weight: 600; }}
.st-key-autos_encontrados .sa-id {{ font-size: calc(0.8125rem + 3pt); }}
.st-key-autos_encontrados .sa-nota, .st-key-recuperar .sa-nota {{ font-size: calc(0.875rem + 3pt); }}
.sa-dueno {{ font-weight: 600; }}
/* Placas con fondo amarillo, del mismo tono que «martinBlue» en el encabezado */
.sa-placa {{ display: inline-block; background: {AMARILLO_NARANJA}; color: {AZUL_MARINO}; font-weight: 400; letter-spacing: 0.06em;
  font-size: calc(1rem + 1pt); /* 2 pt menos que el resto de la fila */
  padding: 1px 10px; border-radius: 6px; border: 1px solid rgba(15, 42, 74, 0.3); }}
.st-key-buscador [data-testid="stTextInputIcon"] {{ font-size: 2.25rem; width: 2.5rem; height: 2.5rem; }}
.st-key-buscador [data-testid="stTextInputIcon"] [data-testid="stIconMaterial"] {{ font-size: 2.25rem !important; width: 2.25rem; height: 2.25rem; }}
/* Prueba: campo de búsqueda amarillo (el tono de «martinBlue») con texto azul */
.st-key-buscador [data-testid="stTextInputRootElement"] {{ background: {AMARILLO_NARANJA}; border-color: {AMARILLO_NARANJA}; }}
.st-key-buscador [data-testid="stTextInputField"] {{ color: {AZUL_MARINO}; caret-color: {AZUL_MARINO}; }}
.st-key-buscador [data-testid="stTextInputField"]::placeholder {{ color: rgba(15, 42, 74, 0.85); }}
.st-key-buscador [data-testid="stTextInputIcon"], .st-key-buscador [data-testid="stIconMaterial"] {{ color: {AZUL_MARINO}; }}
/* Tache para borrar: de 44 px (área táctil mínima) y con buen contraste sobre el amarillo;
   al pasar el mouse o pulsarlo se vuelve rojizo apagado */
.st-key-buscador [data-testid="stTextInputClearButton"] {{ width: 2.75rem; height: 2.75rem; color: rgba(15, 42, 74, 0.75);
  transition: color 0.15s ease; }}
.st-key-buscador [data-testid="stTextInputClearButton"] svg {{ width: 1.625rem; height: 1.625rem; }}
.st-key-buscador [data-testid="stTextInputClearButton"]:hover,
.st-key-buscador [data-testid="stTextInputClearButton"]:active,
.st-key-buscador [data-testid="stTextInputClearButton"]:focus-visible {{ color: #C28080 !important; }}
/* En pantallas de computadora el campo mide la mitad y se centra, igual que la etiqueta y las sugerencias */
@media (min-width: 900px) {{
  .st-key-buscador [data-testid="stTextInput"] {{ width: 50%; margin: 0 auto; }}
  .st-key-buscador .sa-chips {{ justify-content: center; }}
}}
/* En celular la ayuda del buscador es una sola fila que se desliza con el dedo (antes eran 5 filas
   que empujaban los resultados fuera de la pantalla) */
@media (max-width: 640px) {{
  .st-key-buscador .sa-chips {{ flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; }}
  .st-key-buscador .sa-chips::-webkit-scrollbar {{ display: none; }}
  .st-key-buscador .sa-chip {{ flex: none; font-size: 0.875rem; padding: 6px 14px; }}
  .st-key-buscador [data-testid="stTextInputField"]::placeholder {{ font-size: 0.875rem; }}
}}
.st-key-resultados, .st-key-autos_encontrados, .st-key-recuperar, .st-key-estadisticas, .st-key-citas_pendientes, .st-key-cliente_nuevo {{ background: transparent; border: 1px solid {BORDE}; border-radius: 12px; padding: 16px 20px; }}
/* Citas pendientes: una tarjeta por cita, agrupadas por día; la de hoy lleva el borde amarillo */
.st-key-citas_pendientes .sa-renglon {{ font-size: calc(1rem + 3pt); }}
.st-key-citas_pendientes .sa-nota {{ font-size: calc(0.875rem + 3pt); }}
.st-key-citas_pendientes .sa-auto-linea2 {{ margin-top: 4px; row-gap: 4px; }}
.sa-dia {{ display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; margin: 18px 0 10px; }}
.sa-dia:first-child {{ margin-top: 4px; }}
.sa-dia h4 {{ margin: 0; padding: 0; font-size: 1.25rem; font-weight: 700; color: {AZUL_MARINO}; }}
.sa-cita {{ border: 1px solid {BORDE}; border-left: 8px solid {AZUL_ACERO}; border-radius: 12px; padding: 14px 18px;
  margin-bottom: 12px; background: #FFFFFF; }}
.sa-cita-hoy {{ border-left-color: {AMARILLO_NARANJA}; }}
/* Cita de hoy a la que ya se le pasó la hora: en gris (sin color en el borde, la placa ni el celular) */
.sa-cita.sa-cita-vencida {{ background: #E5E7EB; border-color: #C3C8D0; border-left-color: #8B939F; filter: grayscale(1); }}
.sa-cita-hora {{ font-size: 1.5rem; font-weight: 700; color: {AZUL_MARINO}; min-width: 4.5rem; }}
/* Estadísticas: cada recuadro del tablero (autos, asesores, ventas, clientes, citas) es una tarjeta blanca */
[class*="st-key-est_"] {{ background: #FFFFFF; border: 1px solid {BORDE}; border-radius: 12px; padding: 16px 20px; }}
.sa-cifra {{ display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; margin-bottom: 4px; }}
.sa-cifra-num {{ font-size: clamp(1.75rem, 5vw, 2.5rem); font-weight: 700; color: {AZUL_MARINO}; line-height: 1.1; }}
.sa-cifra-texto {{ font-size: 1.125rem; color: {TEXTO}; }}
.st-key-estadisticas h4 {{ margin: 0 0 8px; padding: 0; font-size: 1.25rem; font-weight: 700; color: {AZUL_MARINO}; }}
.st-key-tarjeta_auto {{ background: {NARANJA_FONDO}; border: 1px solid {NARANJA_BORDE}; border-radius: 12px; padding: 20px 24px; }}
.st-key-tarjeta_auto label p {{ font-size: 1.125rem; font-weight: 600; color: {NARANJA_TEXTO}; }}
.st-key-tarjeta_auto [data-baseweb="select"] {{ font-size: 1.125rem; }}
.st-key-tarjeta_auto [data-testid="stButton"] button {{ font-size: 1.0625rem; }}
/* Calendario de «Agendar cita»: 7 columnas siempre (también en celular), botones compactos */
[class*="st-key-cita_"][class*="_calendario"] {{ max-width: 460px; }}
[class*="st-key-cita_"][class*="_cal_mes"] [data-testid="stHorizontalBlock"],
[class*="st-key-cita_"][class*="_cal_dias"] [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap !important; gap: 4px; }}
[class*="st-key-cita_"][class*="_cal_mes"] [data-testid="stColumn"],
[class*="st-key-cita_"][class*="_cal_dias"] [data-testid="stColumn"] {{ min-width: 0 !important; width: auto !important; flex: 1 1 0 !important; }}
[class*="st-key-cita_"][class*="_cal_mes"] [data-testid="stColumn"]:nth-child(2) {{ flex: 4 1 0 !important; }}
[class*="st-key-cita_"][class*="_cal_mes"] button p {{ font-size: 1.5rem; line-height: 1; }}
[class*="st-key-cita_"][class*="_calendario"] button {{ min-height: 2.25rem; padding: 0; }}
/* Botón «Cancelar cita» del diálogo: mismo tono rojo que la alerta «Este auto ya tiene una cita pendiente» */
[class*="st-key-cita_"][class*="_cancelar_cita"] button {{ background: {ROJO_ALERTA_FONDO}; color: {ROJO_ALERTA_TEXTO};
  border: 1px solid {ROJO_ALERTA_BORDE}; }}
[class*="st-key-cita_"][class*="_cancelar_cita"] button:hover,
[class*="st-key-cita_"][class*="_cancelar_cita"] button:focus-visible {{ background: {ROJO_ALERTA_FONDO_HOVER}; color: {ROJO_ALERTA_TEXTO};
  border-color: {TONOS["rojo"][1]}; }}
[class*="st-key-cita_"][class*="_cancelar_cita"] button p {{ color: {ROJO_ALERTA_TEXTO}; }}
.sa-auto {{ display: flex; flex-direction: column; gap: 6px; min-width: 0; }}
.sa-auto .sa-etiqueta {{ font-size: 0.8125rem; color: {NARANJA_TEXTO}; }}
.sa-auto-titulo {{ font-size: clamp(1.375rem, 4vw, 1.75rem); font-weight: 700; color: {AZUL_MARINO}; line-height: 1.2; overflow-wrap: anywhere; }}
.sa-auto-detalle {{ font-size: 1.125rem; color: {TEXTO}; overflow-wrap: anywhere; }}
.sa-lista {{ margin: 4px 0 0; padding-left: 1.25rem; display: flex; flex-direction: column; gap: 6px; line-height: 1.4; }}
.sa-lista li::marker {{ color: {AZUL_ACERO}; }}
.sa-renglon {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px 18px; }}
.sa-contacto {{ display: inline-flex; align-items: center; gap: 8px; min-width: 0; overflow-wrap: anywhere; }}
/* Celular que se puede tocar para llamar (en celular abre el marcador) */
a.sa-tel {{ color: {AZUL_ACERO}; font-weight: 600; text-decoration: none; }}
a.sa-tel:hover {{ text-decoration: underline; }}
.sa-ficha {{ display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px; padding-top: 6px; }}
.sa-etiqueta {{ font-size: 0.75rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: {TEXTO_SUAVE}; }}
.sa-ficha h1 {{ margin: 0; padding: 0; font-size: 1.875rem; font-weight: 700; color: {AZUL_MARINO}; line-height: 1.15; }}
.sa-rejilla {{ display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); }}
.sa-rejilla-ancha {{ grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr)); }}
.sa-tarjeta {{ background: #FFFFFF; border: 1px solid {BORDE}; border-radius: 12px; padding: 16px 20px;
  display: flex; flex-direction: column; gap: 6px; min-width: 0; }}
.st-key-fila_datos [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; align-items: stretch; gap: 16px; }}
.st-key-fila_datos [data-testid="stColumn"] {{ flex: 1 1 220px; min-width: min(100%, 220px); }}
.st-key-fila_datos [data-testid="stColumn"] > [data-testid="stVerticalBlock"],
.st-key-fila_datos [data-testid="stColumn"] [data-testid="stElementContainer"],
.st-key-fila_datos [data-testid="stColumn"] [data-testid="stHtml"] {{ height: 100%; }}
.st-key-fila_datos .sa-tarjeta {{ height: 100%; box-sizing: border-box; }}
.st-key-tarjeta_servicio {{ height: 100%; box-sizing: border-box; background: {AZUL_ACERO}; border: 1px solid {AZUL_ACERO};
  border-radius: 12px; padding: 16px 20px; gap: 6px; }}
.st-key-tarjeta_servicio .sa-etiqueta, .st-key-tarjeta_servicio .sa-nota {{ color: #D3E0F1; }}
.st-key-tarjeta_servicio .sa-nota {{ font-size: 0.875rem; }}
/* El selector se ve como el nombre del servicio (grande y blanco); al tocarlo abre la lista */
.st-key-tarjeta_servicio [data-testid="stSelectbox"] [role="group"] {{ background: transparent !important; border: none !important;
  box-shadow: none !important; padding: 0 !important; min-height: 0 !important; }}
.st-key-tarjeta_servicio [data-testid="stSelectbox"] input {{ color: #FFFFFF !important; -webkit-text-fill-color: #FFFFFF;
  caret-color: #FFFFFF; font-size: 1.75rem !important; font-weight: 700; line-height: 1.2; padding: 0 !important; height: auto !important;
  cursor: pointer; text-overflow: ellipsis; }}
.st-key-tarjeta_servicio [data-testid="stSelectbox"] input::placeholder {{ color: #D3E0F1; -webkit-text-fill-color: #D3E0F1; }}
.st-key-tarjeta_servicio [data-testid="stSelectbox"] button {{ color: #FFB020 !important; background: transparent !important; }}
.st-key-tarjeta_servicio [data-testid="stSelectbox"] button svg {{ width: 1.75rem; height: 1.75rem; }}
.st-key-tarjeta_servicio [data-testid="stButton"] button,
.st-key-tarjeta_servicio [data-testid="stButton"] button p,
.st-key-tarjeta_servicio [data-testid="stButton"] button span {{ color: #FFFFFF !important; font-size: 1.125rem; font-weight: 600; }}
.st-key-tarjeta_servicio [data-testid="stButton"] button {{ padding-left: 0; }}
.sa-tarjeta h3 {{ margin: 0 0 4px; padding: 0; font-size: 1.125rem; font-weight: 700; color: {AZUL_MARINO}; }}
.sa-tarjeta p {{ margin: 0; line-height: 1.5; }}
.sa-valor {{ font-size: 1.75rem; font-weight: 700; color: {AZUL_MARINO}; line-height: 1.2; overflow-wrap: anywhere; }}
.sa-nota {{ font-size: 0.875rem; color: {TEXTO_SUAVE}; }}
.sa-precio-bloque {{ display: flex; flex-direction: column; gap: 2px; }}
.sa-precio {{ font-size: 1.5rem; font-weight: 700; color: {AZUL_MARINO}; line-height: 1.2; }}
.st-key-tarjeta_servicio .sa-precio {{ color: #FFFFFF; }}
.sa-destacada {{ background: {AZUL_ACERO}; border-color: {AZUL_ACERO}; color: #FFFFFF; }}
.sa-destacada .sa-valor {{ color: #FFFFFF; }}
.sa-destacada .sa-etiqueta, .sa-destacada .sa-nota {{ color: #D3E0F1; }}
.sa-datos {{ display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 6px 16px; font-size: 0.9375rem; }}
.sa-datos span:nth-child(odd) {{ color: {TEXTO_SUAVE}; }}
.sa-datos span {{ overflow-wrap: anywhere; }}
.sa-cita {{ display: flex; align-items: center; gap: 12px; }}
.sa-calendario {{ flex: none; width: 52px; border-radius: 8px; overflow: hidden; border: 1px solid {BORDE}; text-align: center; }}
.sa-calendario div:first-child {{ background: {AZUL_ACERO}; color: #FFFFFF; font-size: 0.6875rem; font-weight: 700; padding: 2px 0; }}
.sa-calendario div:last-child {{ font-size: 1.375rem; font-weight: 700; color: {AZUL_MARINO}; padding: 2px 0; }}
.sa-seccion {{ display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 8px; }}
.sa-seccion h3 {{ margin: 0; padding: 0; font-size: 1.125rem; font-weight: 700; color: {AZUL_MARINO}; }}
.sa-seccion-grande h3 {{ font-size: 1.75rem; }}
.sa-seccion-grande .sa-nota {{ font-size: 1.125rem; }}
/* Aire bajo el título del historial: la barra de herramientas de la tabla no debe montarse sobre la nota */
.st-key-historial .sa-seccion {{ margin-bottom: 1.75rem; }}
/* Texto de ayuda y avisos cortos (formato esperado, mínimo de dígitos): legible, no de letra diminuta */
[data-testid="stCaptionContainer"] {{ font-size: 0.9375rem; color: {TEXTO_SUAVE}; }}
/* Lo que se escribe se ve en mayúsculas (captura.py además lo convierte); el texto de ejemplo queda igual */
[data-testid="stTextInput"] input, [class*="st-key-alta"][class*="_color"] input {{ text-transform: uppercase; }}
[data-testid="stTextInput"] input::placeholder, [class*="st-key-alta"][class*="_color"] input::placeholder {{ text-transform: none; }}
.st-key-captura {{ display: none; }}
/* Menú de secciones: azul niebla; la sección abierta en azul cielo con letra azul marino y una línea azul gris
   abajo (la letra blanca o amarilla no se lee sobre un azul tan claro) */
.st-key-seccion button[data-variant="segmented_control"] {{ background: {AZUL_NIEBLA}; border-color: #B7CBE6;
  color: {AZUL_MARINO}; min-height: 2.75rem; transition: background 0.15s ease; }}
.st-key-seccion button[data-variant="segmented_control"] p {{ font-weight: 600; }}
.st-key-seccion button[data-variant="segmented_control"]:hover {{ background: #D3E2F6; border-color: {AZUL_ACERO};
  color: {AZUL_MARINO}; }}
.st-key-seccion button[data-variant="segmented_control"][aria-checked="true"],
.st-key-seccion button[data-variant="segmented_control"][aria-checked="true"][data-hovered] {{ background: {AZUL_MENU};
  border-color: {AZUL_MENU}; color: {AZUL_MARINO}; box-shadow: inset 0 -4px 0 {AZUL_MENU_RAYA}; }}
/* En celular las secciones no caben en una fila: van de dos en dos, cada una como botón completo */
@media (max-width: 640px) {{
  .st-key-seccion, .st-key-seccion [data-testid="stButtonGroup"] {{ width: 100% !important; }}
  .st-key-seccion [role="radiogroup"] {{ flex-wrap: wrap; gap: 6px; width: 100%; }}
  .st-key-seccion button[data-variant="segmented_control"] {{ flex: 1 1 calc(50% - 6px); margin: 0 !important;
    border-radius: 8px !important; border-width: 1px; }}
}}
/* «Resetear datos» en naranja claro: está en la barra pero no es una sección (reemplaza lo que haya registrado) */
.st-key-abrir_reset button {{ background: {NARANJA_FONDO}; border-color: {NARANJA_BORDE}; color: {NARANJA_TEXTO};
  min-height: 2.75rem; }}
.st-key-abrir_reset button p {{ font-weight: 600; }}
.st-key-abrir_reset button:hover, .st-key-abrir_reset button:focus-visible {{ background: #FFE3C0; border-color: {NARANJA_TEXTO};
  color: {NARANJA_TEXTO}; }}
</style>
"""


def _css_iconos():
    """Regla CSS de cada ícono: imagen SVG (codificada en una URL de datos) como fondo."""
    reglas = [".sa-ic { display: inline-block; flex: none; vertical-align: middle; background-repeat: no-repeat;"
              " background-position: center; background-size: contain; }"]
    for nombre, trazos in _TRAZOS.items():
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{_COLOR_ICONO[nombre]}" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{trazos}</svg>'
        )
        reglas.append(f'.sa-ic-{nombre} {{ background-image: url("data:image/svg+xml;utf8,{quote(svg)}"); }}')
    return "<style>" + " ".join(reglas) + "</style>"


def _url_con_version(url):
    """Dirección de una imagen de src/static/ con la fecha del archivo: si se reemplaza la imagen,
    la dirección cambia y el navegador la descarga de nuevo (si no, usa la que tenía guardada)."""
    archivo = Path(__file__).parent / "static" / Path(url).name
    try:
        return f"{url}?v={archivo.stat().st_mtime_ns}"
    except OSError:
        return url


def aplicar_estilos():
    """Inyecta el CSS de la app (una vez por ejecución)."""
    css = CSS
    css = css.replace(f'url("{IMAGEN_FONDO}")', f'url("{_url_con_version(IMAGEN_FONDO)}")')
    st.html(css + _css_iconos())


def icono(nombre, tamano=TAMANO_ICONO):
    """Ícono decorativo de trazo (teléfono, correo, llave, alerta, ok), en su color fijo."""
    return f'<span class="sa-ic sa-ic-{nombre}" style="width:{tamano}px;height:{tamano}px" aria-hidden="true"></span>'


def chip(texto, tono="azul", grande=False, con_icono=None):
    """Etiqueta redondeada de estado: tono rojo, verde, ambar o azul."""
    fondo, color = TONOS[tono]
    clase = "sa-chip sa-chip-grande" if grande else "sa-chip"
    dibujo = icono(con_icono, tamano=18) if con_icono else ""
    return f'<span class="{clase}" style="background:{fondo};color:{color}">{dibujo}{escape(texto)}</span>'


def fecha_larga(fecha):
    """date → 'Miércoles 18 de noviembre de 2026'."""
    return f"{DIAS[fecha.weekday()].capitalize()} {fecha.day} de {MESES[fecha.month - 1]} de {fecha.year}"


def _titulo_app():
    """Nombre de la app con la marca final resaltada: 'Servicio y mantenimiento <martinBlue>'."""
    if NOMBRE_APP.endswith(NOMBRE_MARCA):
        base = NOMBRE_APP[: -len(NOMBRE_MARCA)].rstrip()
        return f'{escape(base)} <span class="sa-marca-nombre">{escape(NOMBRE_MARCA)}</span>'
    return escape(NOMBRE_APP)


def encabezado(hoy):
    """Banda azul marino con el nombre de la app (sin logos de marcas)."""
    st.html(
        f'<div class="sa-encabezado"><div class="sa-marca">'
        f'<div class="sa-logo"><img src="{_url_con_version(IMAGEN_LOGO)}" alt="Logo de {escape(NOMBRE_MARCA)}"></div>'
        f'<div><div class="sa-titulo-app">{_titulo_app()}</div>'
        f'<div class="sa-subtitulo-app">Agencia de servicio · demo con datos ficticios, no oficial</div></div>'
        f'</div><div class="sa-fecha">{fecha_larga(hoy)}</div></div>'
    )


def iniciales(nombre, apellido):
    return (nombre[:1] + apellido[:1]).upper()


def tarjeta_cliente(nombre, id_cliente, telefono, correo, siglas):
    """Tarjeta del propietario (fondo azul niebla): iniciales, nombre grande, ID, celular y correo.

    El celular es un enlace tel: (en el teléfono, un toque llama); el correo, un enlace mailto:.
    """
    digitos = "".join(c for c in telefono if c.isdigit())
    return (
        f'<div class="sa-prop"><div class="sa-prop-avatar">{escape(siglas)}</div>'
        f'<div class="sa-prop-datos">'
        f'<span class="sa-etiqueta">Propietario</span>'
        f'<div class="sa-renglon"><span class="sa-prop-nombre">{escape(nombre)}</span>'
        f'<span class="sa-id">{escape(id_cliente)}</span></div>'
        f'<div class="sa-renglon">'
        f'<span class="sa-prop-contacto">{icono("telefono", tamano=28)}'
        f'<a href="tel:{escape(digitos)}">{escape(telefono)}</a></span>'
        f'<span class="sa-prop-contacto">{icono("correo", tamano=28)}'
        f'<a href="mailto:{escape(correo)}">{escape(correo)}</a></span>'
        f"</div></div></div>"
    )


def renglon_resultado(nombre, id_cliente, telefono):
    """Un cliente en la lista de resultados de búsqueda."""
    return (
        f'<div class="sa-renglon"><strong>{escape(nombre)}</strong>'
        f'<span class="sa-id">{escape(id_cliente)}</span>'
        f'<span class="sa-contacto">{icono("telefono")}{escape(telefono)}</span></div>'
    )


def renglon_auto(titulo, id_auto, placas, color, propietario):
    """Un auto en la lista de resultados de búsqueda, en dos líneas.

    Línea 1: modelo y año en negritas y las placas (sobre fondo amarillo). Línea 2: color, ID del auto (la
    palabra «ID» va fuera del recuadro) y propietario; en celular el propietario baja a su propia línea para
    que todas las filas queden iguales.
    """
    return (
        f'<div class="sa-renglon"><strong>{escape(titulo)}</strong>'
        f'<span><span class="sa-nota">Placas</span> <span class="sa-placa">{escape(placas)}</span></span></div>'
        f'<div class="sa-renglon sa-auto-linea2"><span>{escape(color)}</span>'
        f'<span><span class="sa-nota">ID</span> <span class="sa-id">{escape(id_auto)}</span></span>'
        f'<span class="sa-nota sa-auto-propietario">Propietario: <span class="sa-dueno">{escape(propietario)}</span></span></div>'
    )


# Escala de color del retraso: (días desde el último servicio, color). Va de azul hielo a los 6 meses
# (frío: apenas se enfría) pasando por menta, amarillo y naranja, hasta rojo fuego a los 5 años o más.
ESCALA_RETRASO = (
    (180, "#8FD3F4"),   # 6 meses: azul hielo
    (365, "#5CC9A7"),   # 1 año: menta
    (730, "#F2D14B"),   # 2 años: amarillo
    (1095, "#F5A02E"),  # 3 años: naranja
    (1460, "#EF6A25"),  # 4 años: naranja fuego
    (1826, "#D81E0B"),  # 5 años o más: rojo fuego
)


def _a_rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _a_hex(rgb):
    return "#" + "".join(f"{round(c):02X}" for c in rgb)


def color_retraso(dias):
    """Color de los días de retraso, mezclado entre los dos puntos de la escala que lo rodean."""
    if dias <= ESCALA_RETRASO[0][0]:
        return ESCALA_RETRASO[0][1]
    for (d0, c0), (d1, c1) in zip(ESCALA_RETRASO, ESCALA_RETRASO[1:]):
        if dias <= d1:
            fraccion = (dias - d0) / (d1 - d0)
            return _a_hex(a + (b - a) * fraccion for a, b in zip(_a_rgb(c0), _a_rgb(c1)))
    return ESCALA_RETRASO[-1][1]


def _tinte(color, dias):
    """El color diluido en blanco: el fondo de la tarjeta. Lleva más color mientras más días de retraso
    (de 12 % a 32 %), así las más atrasadas se ven más rojas y el texto oscuro se sigue leyendo."""
    primero, ultimo = ESCALA_RETRASO[0][0], ESCALA_RETRASO[-1][0]
    calor = min(max((dias - primero) / (ultimo - primero), 0), 1)
    parte = 0.12 + 0.20 * calor
    return _a_hex(255 + (c - 255) * parte for c in _a_rgb(color))


def _luminancia(color):
    def canal(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (canal(c) for c in _a_rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def texto_sobre(color):
    """Blanco o azul marino, el que más contraste dé sobre el color."""
    def contraste(otro):
        claro, oscuro = sorted((_luminancia(color), _luminancia(otro)), reverse=True)
        return (claro + 0.05) / (oscuro + 0.05)
    return max(("#FFFFFF", AZUL_MARINO), key=contraste)


def chip_retraso(texto, dias):
    """Etiqueta con los días de retraso, del color de la escala."""
    fondo = color_retraso(dias)
    return f'<span class="sa-chip sa-chip-grande" style="background:{fondo};color:{texto_sobre(fondo)}">{escape(texto)}</span>'


def estilo_tarjetas_retraso(tarjetas):
    """<style> que colorea cada tarjeta de «Clientes a recuperar»: tarjetas = [(clave del contenedor, días)].

    El fondo es un tinte del color (para que el texto se lea) y el borde izquierdo, el color pleno.
    """
    reglas = "".join(
        f'.st-key-recuperar [class*="st-key-{clave}"] {{ background: {_tinte(color_retraso(dias), dias)}; '
        f'border-color: {color_retraso(dias)}; }}'
        for clave, dias in tarjetas
    )
    return f"<style>{reglas}</style>"


def leyenda_retraso():
    """Barra con la escala de colores: de azul hielo (6 meses) a rojo fuego (5 años o más)."""
    primero, ultimo = ESCALA_RETRASO[0][0], ESCALA_RETRASO[-1][0]
    paradas = ", ".join(f"{color} {(dias - primero) / (ultimo - primero) * 100:.0f}%" for dias, color in ESCALA_RETRASO)
    return (
        '<div class="sa-leyenda"><div class="sa-leyenda-barra" '
        f'style="background:linear-gradient(90deg, {paradas})"></div>'
        '<div class="sa-leyenda-marcas"><span>6 meses sin venir</span><span>5 años o más</span></div></div>'
    )


def _dato(etiqueta, valor):
    """'Etiqueta valor' en una línea: la etiqueta suave y el valor en seminegritas."""
    return f'<span><span class="sa-nota">{escape(etiqueta)}</span> <span class="sa-dueno">{escape(valor)}</span></span>'


def _enlace_telefono(celular):
    """Celular ya con formato como enlace para llamar; 'Sin celular' si no hay dígitos."""
    digitos = "".join(c for c in celular if c.isdigit())
    if not digitos:
        return '<span class="sa-nota">Sin celular</span>'
    return f'<a class="sa-contacto sa-tel" href="tel:{digitos}">{icono("telefono")}{escape(celular)}</a>'


def encabezado_dia(titulo, nota=""):
    """Título de un día en la lista de citas pendientes ('Hoy · Martes 24/Nov/2026') con la cantidad de citas."""
    nota_html = f'<span class="sa-nota">{escape(nota)}</span>' if nota else ""
    return f'<div class="sa-dia"><h4>{escape(titulo)}</h4>{nota_html}</div>'


def renglon_cita(hora, cliente, celular, auto, placas, servicio, asesor, id_historial, avisos_html="", hoy=False,
                 vencida=False):
    """Una cita pendiente en tres líneas: hora, cliente y celular; auto y placas; servicio, asesor e ID de la cita.

    `celular` ya viene con formato (55-2826-1387). `hoy` marca con borde amarillo las citas del día.
    """
    return (
        f'<div class="sa-cita{" sa-cita-hoy" if hoy else ""}{" sa-cita-vencida" if vencida else ""}">'
        f'<div class="sa-renglon"><span class="sa-cita-hora">{escape(hora)}</span><strong>{escape(cliente)}</strong>'
        f'{_enlace_telefono(celular)}{avisos_html}</div>'
        f'<div class="sa-renglon sa-auto-linea2"><span>{escape(auto)}</span>'
        f'<span><span class="sa-nota">Placas</span> <span class="sa-placa">{escape(placas)}</span></span></div>'
        f'<div class="sa-renglon sa-auto-linea2">{_dato("Servicio", servicio)}{_dato("Asesor", asesor)}'
        f'{_dato("Cita", id_historial)}</div></div>'
    )


def renglon_recuperar(cliente, celular, dias_html, auto, placas, ultima_visita, ultimo_servicio, km, servicio_toca,
                      avisos_html=""):
    """Un auto por recuperar, en cuatro líneas, para que el asesor llame al cliente.

    `celular` ya viene con formato (55-2826-1387). 1. Cliente, celular (toca para llamar) y los días de retraso. 2. Modelo y placas.
    3. Última visita, último servicio y último kilometraje. 4. El servicio que le toca y sus avisos.
    """
    return (
        f'<div class="sa-renglon"><strong>{escape(cliente)}</strong>{_enlace_telefono(celular)}{dias_html}</div>'
        f'<div class="sa-renglon sa-auto-linea2"><span>{escape(auto)}</span>'
        f'<span><span class="sa-nota">Placas</span> <span class="sa-placa">{escape(placas)}</span></span></div>'
        f'<div class="sa-renglon sa-auto-linea2">{_dato("Última visita", ultima_visita)}'
        f'{_dato("Último servicio", ultimo_servicio)}{_dato("Último km", km)}</div>'
        f'<div class="sa-renglon sa-auto-linea2">{_dato("Le toca", servicio_toca)}{avisos_html}</div>'
    )


def titulo_ficha(id_auto, titulo, estado_html):
    """'FICHA AUT-XXX' + modelo y año + etiqueta de estado."""
    return (
        f'<div class="sa-ficha"><div style="display:flex;flex-direction:column;gap:4px">'
        f'<span class="sa-etiqueta">Ficha {escape(id_auto)}</span><h1>{escape(titulo)}</h1></div>'
        f"{estado_html}</div>"
    )


def tarjeta_dato(etiqueta, valor, nota="", destacada=False, nota_html=None):
    """Tarjeta pequeña de un dato (km, último servicio, etc.)."""
    clase = "sa-tarjeta sa-destacada" if destacada else "sa-tarjeta"
    pie = nota_html if nota_html is not None else (f'<span class="sa-nota">{escape(nota)}</span>' if nota else "")
    return (
        f'<div class="{clase}"><span class="sa-etiqueta">{escape(etiqueta)}</span>'
        f'<span class="sa-valor">{escape(valor)}</span>{pie}</div>'
    )


def rejilla(tarjetas, ancha=False):
    """Acomoda tarjetas en columnas que se reacomodan según el ancho de pantalla."""
    clase = "sa-rejilla sa-rejilla-ancha" if ancha else "sa-rejilla"
    return f'<div class="{clase}">{"".join(tarjetas)}</div>'


def bloque_precio(precio, nota=""):
    """Precio en grande (ya con formato, '$2,990 MXN') y debajo una nota en letra chica."""
    nota_html = f'<span class="sa-nota">{escape(nota)}</span>' if nota else ""
    return f'<div class="sa-precio-bloque"><span class="sa-precio">{escape(precio)}</span>{nota_html}</div>'


def tarjeta_texto(titulo, cuerpo_html):
    return f'<div class="sa-tarjeta"><h3>{escape(titulo)}</h3>{cuerpo_html}</div>'


def auto_elegido(titulo, detalle, id_auto):
    """Contenido de la tarjeta del auto cuando el cliente solo tiene uno."""
    return (
        f'<div class="sa-auto"><span class="sa-etiqueta">Auto que recibe el servicio</span>'
        f'<div class="sa-renglon"><span class="sa-auto-titulo">{escape(titulo)}</span>'
        f'<span class="sa-id">{escape(id_auto)}</span></div>'
        f'<span class="sa-auto-detalle">{escape(detalle)}</span></div>'
    )


def cuerpo_incluye(encabezado, viñetas):
    """Contenido de la tarjeta «Qué incluye»: encabezado opcional y lista con viñetas."""
    cabeza = f'<p style="font-weight:600">{escape(encabezado)}</p>' if encabezado else ""
    items = "".join(f"<li>{escape(v)}</li>" for v in viñetas)
    return f'{cabeza}<ul class="sa-lista">{items}</ul>'


def lista_datos(pares):
    """Pares (etiqueta, valor) en dos columnas."""
    celdas = "".join(f"<span>{escape(a)}</span><span>{escape(b)}</span>" for a, b in pares)
    return f'<div class="sa-datos">{celdas}</div>'


def bloque_cita(fecha, linea, detalle, aviso_html=""):
    """Cita con su 'hoja de calendario' (mes y día). Con fecha=None (fecha vacía o mal escrita) se ve «— ?»."""
    mes = MESES[fecha.month - 1][:3].upper() if fecha else "—"
    dia = fecha.day if fecha else "?"
    return (
        f'<div class="sa-cita"><div class="sa-calendario"><div>{mes}</div>'
        f"<div>{dia}</div></div>"
        f'<div style="display:flex;flex-direction:column;gap:2px;min-width:0">'
        f'<span style="font-weight:600">{escape(linea)}</span>'
        f'<span class="sa-nota">{escape(detalle)}</span>{aviso_html}</div></div>'
    )


def cifra_titulo(numero, texto):
    """Cifra grande y su descripción al lado: '237' + 'autos atendidos en 2026' (encabezado de un recuadro)."""
    return (f'<div class="sa-cifra"><span class="sa-cifra-num">{escape(numero)}</span>'
            f'<span class="sa-cifra-texto">{escape(texto)}</span></div>')


def titulo_recuadro(titulo):
    """Título corto de un recuadro de Estadísticas."""
    return f"<h4>{escape(titulo)}</h4>"


def titulo_seccion(titulo, nota="", grande=False):
    """Título de sección con una nota a la derecha; grande=True agranda ambos (historial de visitas)."""
    nota_html = f'<span class="sa-nota">{escape(nota)}</span>' if nota else ""
    clase = "sa-seccion sa-seccion-grande" if grande else "sa-seccion"
    return f'<div class="{clase}"><h3>{escape(titulo)}</h3>{nota_html}</div>'
