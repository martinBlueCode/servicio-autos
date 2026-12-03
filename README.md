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

## Tecnologías

| Tecnología | Para qué se usa |
|---|---|
| **Python** | Lenguaje de la app y de las reglas del taller |
| **Streamlit** | Interfaz web: pantallas, formularios, botones y ventanas de confirmación |
| **pandas** | Leer, cruzar y calcular los datos (búsquedas, historial, estadísticas) |
| **Altair** | Gráficas de la sección de estadísticas |
| **PostgreSQL en Supabase** | Base de datos en la nube; sus restricciones evitan duplicados y citas dobles |
| **SQL** | Crear las tablas y guardar los cambios |
| **SQLAlchemy** y **psycopg2** | Conectar Python con la base y guardar en transacciones |
| **HTML, CSS y JavaScript** | Diseño de tarjetas y formato de los campos mientras se escribe |
| **Pillow** | Cargar el ícono de la pestaña del navegador |
| **pytest** | Pruebas automáticas |
| **Git y GitHub** | Control de versiones y publicación del código |

## Lo técnico

- **Reglas de negocio separadas de la interfaz:** citas, mantenimiento, precios y estadísticas son módulos de Python con **pruebas automáticas en pytest**.
- **CSV o base de datos:** funciona con archivos CSV y, si se configura, con PostgreSQL en Supabase, sin cambiar las pantallas.
- **Escrituras seguras:** en la base, cada cambio es una transacción y sus restricciones impiden la doble cita; en CSV, candado entre procesos y reemplazo atómico de archivos. Todo se aplica completo o no se aplica.
- **Validación antes de guardar:** se vuelve a comprobar la disponibilidad justo antes de escribir.
- **Precios con vigencia:** un cambio de precios no altera el valor de los servicios anteriores.
- **Demostración siempre al día:** el botón «Resetear datos» recorre las fechas hasta hoy. Existe solo porque es una demostración con datos ficticios.

## Probarla en tu equipo

Requiere Python (probado con 3.12).

```bash
git clone https://github.com/martinBlueCode/servicio-autos.git
cd servicio-autos
pip install -r requirements.txt
streamlit run src/app.py
```

Al abrirla, pulsa **«Resetear datos»** para tener citas del día de hoy. Después busca `AUT-VUM` para ver una ficha con servicio vencido.

Así trabaja con los CSV. Para usar Supabase: [instrucciones](docs/especificacion.md#base-de-datos-supabase).

Pruebas (no se conectan a ninguna base):

```bash
python -m pytest pruebas
```

## Estructura

```
src/            Interfaz (app.py) y reglas de negocio
pruebas/        Pruebas con pytest
datos/          CSV con los que trabaja la app si no hay base configurada
datos_demo/     Copia limpia para «Resetear datos»
herramientas/   Revisor de consistencia de los datos
docs/           Especificación y capturas
```

Reglas completas y modelo de datos: [docs/especificacion.md](docs/especificacion.md).

## Estado

**Listo:** búsqueda y ficha, agendar y cancelar citas, registrar servicios, alta de cliente nuevo, clientes a recuperar, precios y estadísticas.

**Pendiente:** agregar otro auto a un cliente existente, alta de modelos y registro de autos atendidos fuera del taller.

**Limitación:** es una demostración sin inicio de sesión; para un taller real haría falta autenticación y permisos por usuario.

## Autor

**Luis Alberto Martinez Navarro** ([@martinBlueCode](https://github.com/martinBlueCode)) · proyecto de portafolio
