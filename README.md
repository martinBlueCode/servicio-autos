# martinBlue · Citas y servicio para un taller automotriz

Aplicación web para que los asesores de una agencia automotriz **agenden citas, registren servicios y recuperen a los clientes que dejaron de venir**. Hecha con **Python, Streamlit y pandas**.

![Ficha de un auto: servicio vencido, paquete sugerido y precio](docs/img/ficha.png)

> Proyecto de portafolio. **Todos los datos son ficticios.** No está afiliado ni respaldado por Ford ni por ninguna otra marca.

## Qué resuelve

| Problema en el taller | Cómo lo atiende la app |
|---|---|
| Encontrar rápido al cliente | Búsqueda mientras se escribe: nombre, celular, modelo y color, placas o ID |
| Saber qué servicio toca | Lo sugiere según el kilometraje y el historial, avisa si está vencido y muestra el precio vigente |
| Evitar choques de agenda | Horario del taller por bloques, un asesor por bloque y sin fechas pasadas |
| Controlar quién no llegó | Detecta las citas sin atender y las marca como «No asistió» |
| Recuperar clientes | Lista los autos que no han regresado, por antigüedad, con botón para agendar |
| Medir el negocio | Autos atendidos, ventas por mes, desempeño por asesor y citas perdidas |

| Citas del día | Clientes a recuperar |
|---|---|
| ![Citas pendientes por hora](docs/img/citas.png) | ![Clientes a recuperar con escala de color](docs/img/recuperar.png) |

![Tablero de estadísticas](docs/img/estadisticas.png)

Un detalle propio: cada paquete de mantenimiento lleva el nombre de una **montaña**; a mayor kilometraje, mayor altura (del Arayat al Everest).

## Lo técnico

- **Reglas de negocio separadas de la interfaz:** citas, mantenimiento, precios y estadísticas son módulos de Python con **pruebas automáticas en pytest**.
- **Escrituras seguras sobre CSV:** candado entre procesos y reemplazo atómico de archivos; los cambios de varios archivos se aplican completos o no se aplican.
- **Validación antes de guardar:** se vuelve a comprobar la disponibilidad justo antes de escribir.
- **Precios con vigencia:** un cambio de precios no altera el valor de los servicios anteriores.
- **Demostración siempre al día:** el botón «Resetear datos» recorre las fechas hasta hoy.

## Probarla en tu equipo

Requiere Python (probado con 3.12).

```bash
git clone https://github.com/martinBlueCode/servicio-autos.git
cd servicio-autos
pip install -r requirements.txt
streamlit run src/app.py
```

Al abrirla, pulsa **«Resetear datos»** para tener citas del día de hoy. Después busca `AUT-VUM` para ver una ficha con servicio vencido.

Pruebas:

```bash
python -m pytest pruebas
```

## Estructura

```
src/            Interfaz (app.py) y reglas de negocio
pruebas/        Pruebas con pytest
datos/          CSV con los que trabaja la app
datos_demo/     Copia limpia para «Resetear datos»
herramientas/   Revisor de consistencia de los datos
docs/           Especificación y capturas
```

Reglas completas y modelo de datos: [docs/especificacion.md](docs/especificacion.md).

## Estado

**Listo:** búsqueda y ficha, agendar y cancelar citas, registrar servicios, alta de cliente nuevo, clientes a recuperar, precios y estadísticas.

**Pendiente:** agregar otro auto a un cliente existente, alta de modelos y registro de autos atendidos fuera del taller.

**Limitación:** es una demostración sin inicio de sesión que guarda en archivos CSV; para un taller real haría falta autenticación y una base de datos.

## Autor

**Luis Alberto Martinez Navarro** ([@martinBlueCode](https://github.com/martinBlueCode)) · proyecto de portafolio
