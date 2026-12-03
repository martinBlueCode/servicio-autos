# Control de Servicio y Mantenimiento Automotriz — Agencia Ford (Demo)

> **Proyecto demostrativo para portafolio.** Todos los datos (clientes, vehículos, teléfonos, citas) son **ficticios** y fueron generados únicamente con fines de demostración. Este proyecto no está afiliado, patrocinado ni respaldado por Ford Motor Company.

---

## Descripción

Aplicación para que el personal de una agencia automotriz Ford lleve el control de las **visitas de servicio y mantenimiento** de los vehículos de sus clientes.

El asesor ingresa el **ID del cliente** y la app muestra sus datos y los automóviles registrados a su nombre. Si el cliente tiene más de un auto, se elige en una lista cuál recibirá el servicio. Después se carga el historial de ese auto: último servicio realizado, paquete de mantenimiento aplicado y el **siguiente servicio sugerido** según el kilometraje. Desde ahí se puede **agendar una cita** o **confirmar un servicio ya realizado**.

Como toque distintivo, cada paquete de mantenimiento lleva el nombre de una **montaña famosa del mundo**: a mayor kilometraje, más alta la montaña. Son 16 montañas, del Arayat al Everest: un auto que llega a su servicio de 160,000 km "alcanza el Everest".

---

## Funcionalidades principales

### 1. Búsqueda del cliente
El asesor puede encontrar al cliente de dos formas.

**Por ID del cliente**
- El asesor captura el ID del cliente con el formato `CL-XXXXX` (ejemplo: `CL-A7K3P`).
- La app valida el formato antes de buscar.
- Si el ID no existe, se muestra un mensaje indicándolo y se ofrece **registrar un cliente nuevo**.

**Por nombre, en tiempo real**
- Un campo de texto busca en `clientes.csv` mientras el asesor escribe, sin necesidad de presionar un botón. La lista de coincidencias se acota con cada letra.
- Busca en el nombre completo: nombre(s), apellido paterno y apellido materno.
- **El orden no importa:** se puede escribir primero el nombre y luego los apellidos, o al revés. Cada palabra escrita se compara por separado y el cliente aparece solo si **todas** las palabras coinciden.
- Cada palabra puede estar incompleta: coincide si es el **inicio** de alguna palabra del nombre (`mar` encuentra a *María*, *Mariana* y *Martínez*).
- No distingue mayúsculas ni acentos (`gomez` encuentra a *Gómez*).
- Cada resultado muestra el nombre completo, el ID y el celular, para distinguir a clientes con nombres parecidos. Al elegir uno se continúa igual que con la búsqueda por ID.
- Si ningún cliente coincide, se ofrece **registrar un cliente nuevo**.

**Por número celular**
- Si se escriben solo dígitos (se aceptan espacios y guiones), se busca por celular a partir del **4.º dígito**: aparecen los clientes cuyo celular **empieza** con esos dígitos (`5528` encuentra `5528261387`, `5528592457` y `5528474460`; `2826` no encuentra nada, porque no está al inicio). En los datos de demostración todos los celulares empiezan con `55`, así que conviene escribir al menos 4 dígitos que incluyan los siguientes después del 55.
- Los resultados se muestran igual que en la búsqueda por nombre, con el celular en formato `55-2826-1387`.

**Por modelo del auto**
- El mismo campo de texto busca también en el modelo (`modelos.csv`) de los autos registrados: `mustang` muestra **todos** los Mustang y Mustang Mach-E que hay en `automoviles.csv`.
- Funciona igual que con los nombres: cada palabra puede estar incompleta (`must`), no importa el orden, las mayúsculas ni los acentos, y también acepta el modelo pegado (`f150` encuentra *F-150 Lightning*). Se necesitan **3 letras o más**, para que escribir `ma` (de *María*) no llene la pantalla de autos.
- También se puede agregar el **color**: `bronco blanco` muestra solo los Bronco y Bronco Sport blancos (`mustang gris`, `ranger negra`, en cualquier orden y en masculino o femenino). Al menos una palabra debe ser del modelo: escribir solo un color no busca autos, porque `blanco` también es un apellido.
- Cada resultado muestra modelo y año, ID del auto, placas, color y propietario, ordenados por modelo y del año más nuevo al más viejo. El botón **Ver ficha** abre la tarjeta del propietario y la ficha del auto, con un enlace para volver a la lista.
- Si lo escrito coincide con un cliente y con un modelo, se muestran las dos listas (*Clientes encontrados* y *Autos encontrados*). Si no coincide con ninguno, se avisa y se ofrece registrar un cliente nuevo.

**Por placas del auto**
- El mismo campo busca también por placas: `KHA-746-X`, `kha746x`, `kha 746` o solo las letras del inicio (`kha`) encuentran el auto (o autos) cuyas placas **empiezan** así. Se ignoran mayúsculas, guiones y espacios y se necesitan **3 caracteres o más**. Escribir solo dígitos se toma como celular, así que las placas se buscan desde las letras del inicio.
- Los resultados salen en *Autos encontrados*, junto con los de modelo y color si coinciden (sin repetir autos). Cada renglón muestra: modelo y año, `ID` (sin recuadro) y el ID del auto en su recuadro, `Placas` con la placa sobre fondo amarillo y el color, y el propietario.

**Por ID del automóvil**
- Con un ID `AUT-XXX` válido se abre directamente la ficha del auto, con los datos de su dueño.

Ejemplo de búsqueda por nombre con los datos de demostración:

| Texto escrito | Clientes que coinciden |
|---|---|
| `sal` | 9 clientes con *Sal…* en su nombre (Salazar, etc.) |
| `sal mar` | María Gómez Salazar, Mariana Salazar Rivera |
| `mar sal` | Las mismas dos: el orden no importa |
| `salazar mariana` | Mariana Salazar Rivera |

### 2. Registro de cliente nuevo
Para un cliente que nunca ha venido a la agencia. El asesor captura:
- Nombre(s), apellido paterno y apellido materno.
- Teléfono celular (10 dígitos).
- Correo electrónico.

La app genera su ID `CL-XXXXX`, guarda la fecha de alta y lo agrega a `clientes.csv`. Después se registra su primer auto.

### 3. Registro de auto nuevo
Para un auto que nunca ha venido a servicio, ya sea de un cliente nuevo o de uno existente que trae otro vehículo. El asesor:
- Elige el **modelo** en una lista desplegable que se llena con el catálogo de `modelos.csv` (Ranger, Lobo, Bronco, etc.).
- Captura año, placas, color y número de serie. El **número de serie (VIN)** tiene exactamente **17 letras o números** y **nunca las letras I, O ni Q**, para no confundirlas con 1 y 0; el formulario lo avisa al capturarlo y no permite registrar. La regla aplica a las altas nuevas (varios autos de demostración anteriores todavía las tienen).

La app genera su ID `AUT-XXX`, lo liga al cliente con su `id_cliente` y lo agrega a `automoviles.csv`. Como el auto no tiene historial, el servicio sugerido se calcula con la regla de [auto sin historial](#reglas-para-sugerir-el-siguiente-servicio) y ya se le puede agendar su primera cita.

### 4. Selección del automóvil
- Se muestran los datos del cliente: nombre, apellidos y teléfono celular.
- Si el cliente tiene **un solo auto**, se selecciona automáticamente.
- Si tiene **más de un auto**, se muestra una lista desplegable (select) con cada vehículo (modelo, año, placas y color) para indicar a cuál se le hará el servicio.
- Si el auto que trae no aparece en la lista, se usa **Registrar auto nuevo**.

### 5. Consulta del historial del automóvil
Al seleccionar el auto se carga:
- **Datos del auto:** marca, modelo, año, placas y color.
- **Último servicio realizado:** fecha, kilometraje y paquete aplicado (con su montaña).
- **Historial completo:** todas las citas y servicios confirmados, del más reciente al más antiguo.
- **Citas pendientes**, si existen.

### 6. Sugerencia del siguiente servicio
De acuerdo con el kilometraje actual y el último servicio realizado, la app sugiere el siguiente paquete de mantenimiento según la [tabla de servicios](#tabla-de-servicios-de-mantenimiento).

**Precio:** la tarjeta azul del servicio muestra el precio vigente hoy del paquete elegido, en pesos mexicanos, junto con la clase de precio del modelo y la fecha desde la que rige (por ejemplo, `$8,990 MXN · Clase V6 · 6 cilindros · vigente desde 01/Ene/2026`). Al cambiar de paquete el precio se actualiza. Ver [`precios_servicios.csv`](#precios_servicioscsv).

### 7. Programación de cita
Permite agendar el mantenimiento capturando:
- Fecha de la cita.
- Hora de la cita.
- Número celular de contacto (10 dígitos; se precarga el del cliente y puede cambiarse para esa cita).
- Kilometraje actual reportado.
- Servicio a realizar (precargado con el sugerido, pero editable). Debajo se muestra el **precio vigente el día de la cita** para el modelo del auto, y la pantalla de confirmación lo repite. El precio es informativo: no se guarda en `historial.csv`.
- Asesor que atenderá: lista desplegable con los asesores activos de `asesores.csv`, precargada con el asesor sugerido y editable. Regla para sugerirlo:
  1. Si el asesor que atendió el **último servicio realizado** del auto está activo, se sugiere ese (continuidad con el cliente).
  2. Si no (auto sin servicios o asesor inactivo), se sugiere el asesor activo con **menos citas `PROGRAMADA` en la fecha elegida**; en empate, el de menos citas `PROGRAMADA` en total.
- Observaciones opcionales.

### 8. Tipo de registro: Cita o Servicio realizado
Cada registro del historial indica si se trata de:
- **CITA**: mantenimiento programado a futuro.
- **SERVICIO REALIZADO**: confirmación de que el mantenimiento ya se hizo.

Al confirmar un servicio, el registro se vincula con la cita que le dio origen y la cita cambia su estado a **CUMPLIDA**. El asesor que atendió se precarga con el de la cita origen y puede cambiarse (solo asesores activos).

**Todo servicio parte de una cita.** Si un cliente llega sin cita, primero se le **agenda una** para ese momento (el siguiente bloque libre de hoy) o una hora posterior, y luego se registra su servicio. No hay servicios sin cita.

#### Registrar servicio
Botón **«Registrar servicio»**, disponible en tres lugares:
- en la **ficha del auto**, junto a «Agendar cita», cuando el auto tiene una cita pendiente de hoy;
- en cada cita de hoy de la sección **«Citas pendientes»**, con el nombre **«Recibir auto»** (abre el mismo diálogo; las citas de días posteriores todavía no lo traen);
- en la lista **«Citas sin atender»**, para el cliente que sí llegó tarde (se cierra la lista y se abre el registro de esa cita).

Abre un diálogo con la cita arriba y el formulario: **asesor** (el de la cita), **kilometraje** (por omisión el último registrado; no puede ser menor; se escribe y se muestra con comas de 3 en 3, como `51,176`, y se acepta con o sin comas), **servicio realizado** (por omisión el de la cita; muestra el precio de hoy) y **observaciones** opcionales (hasta 120 caracteres). «Revisar servicio» lleva a una pantalla de confirmación con el resumen y, solo con **«Sí, registrar servicio»**, se hacen **dos cambios en una sola escritura de `historial.csv`** (todo o nada):
1. se agrega una fila `SERVICIO_REALIZADO` con la fecha de hoy (`fecha_servicio` y `fecha_registro`), el kilometraje, el servicio, el asesor, `id_cita_origen` = la cita y la **próxima visita a unos 6 meses** (180 días, `DIAS_PROXIMA_VISITA`; si cae en domingo, pasa al lunes);
2. la cita pasa de `PROGRAMADA` a `CUMPLIDA`.

**Posible servicio por fuera:** al capturar el kilometraje, si el auto trae **más de 20,000 km** que en su último servicio en el taller (si nunca ha tenido uno, que el último registrado), aparece la alerta «Posible servicio por fuera», que propone ofrecer un **10 % de descuento en su siguiente servicio**. Se ve en el formulario, en la confirmación y en la pantalla principal después de guardar; no impide registrar.

**La app recuerda la promoción:** guarda la nota `PROMO 10% SIGUIENTE SERVICIO` en las observaciones de ese servicio (a las notas del asesor les quedan 89 caracteres) y muestra «Promoción pendiente» al **agendar** y al **recibir** ese auto, hasta que se registra su siguiente servicio. Los precios que se muestran son los de lista, **sin el descuento** (también en Estadísticas).

Una cita se cumple una sola vez; si otra persona la cancela o la marca «No asistió» mientras tanto, no se guarda nada. El servicio cuenta enseguida en **Estadísticas** (autos atendidos y ventas).

### 9. Datos de demostración en CSV
La información está separada en **siete archivos CSV**, uno por tipo de dato, relacionados entre sí por sus IDs. Incluye **200 clientes ficticios**, sus automóviles y su historial de citas y mantenimientos.

---

### Citas pendientes
Sección aparte (selector «Sección» en la parte superior, a la derecha de «Buscar cliente») con todas las citas `PROGRAMADA` que todavía no vencen. La lista solo lee; lo único que escribe es el botón «Registrar servicio» de las citas de hoy (ver [Registrar servicio](#registrar-servicio)).

- **Orden:** de la más próxima a la más lejana (por fecha y hora). Las citas se agrupan por día, con el título «Hoy», «Mañana» o la fecha completa y cuántas citas tiene ese día; las de hoy llevan el borde amarillo.
- **Cuándo vence una cita:** 30 minutos después de su hora (`MINUTOS_ESPERA_CLIENTE`). Hasta entonces sigue en la lista; si ya pasó su hora pero el cliente todavía está a tiempo, la tarjeta lo avisa. Al vencer, si es de hoy se queda en la lista **en gris** (todavía se le puede recibir el auto) y además cuenta en el aviso «Hay N citas sin atender» de la pantalla principal.
- **Al día siguiente:** las citas de días anteriores que siguen `PROGRAMADA` **pasan solas a `NO_ASISTIO`** al entrar a la app, que avisa cuáles fueron. Las de hoy, las canceladas y las de fecha u hora ilegible no se tocan.
- **Qué se ve por cita:** hora, nombre del cliente, celular de contacto de la cita (se puede tocar para llamar; si la cita no lo trae, el del cliente), modelo, año y placas del auto, servicio con su kilometraje, asesor y el ID de la cita.
- **Citas con fecha u hora ilegibles:** no se pueden ordenar, así que no aparecen en la lista; un aviso arriba las nombra para corregirlas en `historial.csv`.

### Clientes a recuperar
Sección aparte (selector «Sección» en la parte superior) con la lista completa, dividida en dos pestañas, para llamar a los clientes que no han regresado y agendarles una cita.

- **Quién aparece:** autos sin ninguna cita `PROGRAMADA`, con al menos un servicio realizado, cuya próxima visita ya pasó (o cuya última cita fue `NO_ASISTIO`) y que llevan 6 meses (180 días) o más sin servicio.
- **Días de retraso:** se cuentan desde la fecha del último servicio realizado.
- **Dos listas:** «Por recuperar» (de 6 meses a 2 años sin venir, hasta 730 días) y «Perdidos» (más de 2 años, 731 días o más). Cada pestaña muestra cuántos autos tiene y va de mayor a menor retraso.
- **Color de la tarjeta:** cada auto es una tarjeta cuyo color sube con los días de retraso: azul hielo a los 6 meses (frío), pasando por menta, amarillo y naranja, hasta rojo fuego a los 5 años o más. Arriba de la lista hay una barra con la escala. La escala está en `ESCALA_RETRASO` de `src/estilos.py`.
- **Qué se ve por auto:** nombre del cliente, celular (se puede tocar para llamar), modelo y placas, última visita, último servicio, último kilometraje, días de retraso, servicio que le toca (con aviso si está vencido) y, si aplica, que no asistió a su última cita. Ordenado de mayor a menor retraso.
- **Agendar:** el botón «Agendar cita» de cada renglón abre el mismo diálogo de la ficha. Al guardar la cita el auto sale de la lista.

### Estadísticas
Sección aparte (selector «Sección» en la parte superior) con un tablero de solo lectura, armado a partir de `historial.csv`, `precios_servicios.csv` y la lista de clientes a recuperar. Arriba a la derecha hay un selector de **año** (por omisión el actual) que cambia los recuadros de autos, asesores, ventas y citas. Sigue el boceto de cuatro cuadrantes, más un recuadro de citas:

| Recuadro | Qué muestra |
|---|---|
| **Autos atendidos** (arriba izquierda) | La cifra del año («237 autos atendidos en lo que va de 2026») y barras por mes de enero a diciembre, cada una con su cantidad. Los meses que todavía no llegan quedan vacíos. |
| **Asesores** (arriba derecha) | Una fila por asesor, de quien más autos atendió a quien menos: nombre, barra con sus autos atendidos y su **venta total**. Incluye a los asesores con cero. |
| **Ventas mensuales** (abajo izquierda) | Las ventas del año y un pastel con un sector por mes (mes y porcentaje del año; el monto sale al pasar el mouse). Abajo, el mejor mes. |
| **Clientes activos, por recuperar y perdidos** (abajo derecha) | Tres cifras y una barra dividida en tres. Es la situación de **hoy**, no del año elegido. |
| **Servicios realizados por paquete** (a lo ancho, antes de citas) | Una gráfica en forma de **perfil de montaña**: una columna por paquete, de menor a mayor kilometraje (Arayat → Everest), separadas por líneas verticales; la silueta sube con los servicios de cada uno, con su cantidad encima y el nombre de la montaña abajo. El más solicitado se resalta y se nombra debajo. |
| **Citas no atendidas por los clientes** (abajo, a lo ancho) | Cuántas citas terminaron en `NO_ASISTIO` en el año, su porcentaje y barras por mes. |

**Cómo se calcula:**
- **Autos atendidos** = servicios realizados (`SERVICIO_REALIZADO`) por su fecha de servicio. Un auto que viene dos veces en el año cuenta dos veces.
- **Ventas** = suma del precio de lista de cada servicio realizado: el paquete que se hizo, la clase de precio del modelo del auto y la fecha del servicio (la vigencia más reciente que no pase de esa fecha; ver [`precios_servicios.csv`](#precios_servicioscsv)). Es el precio de lista con IVA incluido, no lo que realmente se cobró.
- **Años sin precios:** la primera lista rige desde `2025-01-01`. Para años anteriores se muestran los autos atendidos pero no las ventas: la sección avisa «No hay lista de precios para ese año» y no inventa montos. Un servicio sin precio (modelo sin clase) no suma y se avisa.
- **Clientes activos / por recuperar / perdidos** cuenta **autos**, igual que la sección «Clientes a recuperar», para que las cifras coincidan con sus pestañas. *Por recuperar* = de 180 a 730 días sin servicio; *perdidos* = más de 730 (reglas de esa sección); *activos* = autos con algún servicio que no están en esa lista. Los autos que nunca han tenido un servicio no se cuentan en ninguno y se avisan aparte.
- **Citas no atendidas:** el porcentaje es `no asistió ÷ (cumplidas + no asistió)`, es decir, sobre las citas que ya tuvieron su día. No cuentan las canceladas ni las programadas.

El código está en `src/estadisticas.py` (cálculos, lógica pura y probada) y `src/graficas.py` (gráficas con Altair y los colores de la app).

### Resetear datos
El botón «Resetear datos» (a la derecha del selector «Sección») deja los CSV listos **para la fecha en que se usa la app**, sea 2026, 2027 o cualquier otra, para que quien la pruebe (por ejemplo, una persona que revisa el proyecto) no se encuentre con todas las citas ya vencidas. También sirve para volver a empezar después de agendar o cancelar citas de prueba.

- **Confirmación:** abre una pantalla que explica qué se reemplaza y cómo van a quedar los datos (fecha de hoy, cuántas semanas se recorren las fechas, servicios realizados, citas por atender, no asistió, canceladas y precios). Los CSV solo cambian con «Sí, resetear». **Lo que se haya registrado en la app se pierde.**
- **Cómo funciona:** la carpeta `datos_demo/` guarda una copia limpia de los 7 CSV con las fechas del día en que se generó (la *fecha ancla*: la `fecha_registro` más reciente). Al resetear se **recorren todas las fechas la misma cantidad de semanas completas** hasta hoy (la mayor que no deje nada registrado en el futuro) y el resultado se escribe en `datos/`. Como el movimiento es de semanas completas, cada cita conserva su día de la semana y su hora, nadie queda en domingo ni con dos citas a la misma hora, y se conservan los kilometrajes y los vínculos entre citas y servicios.
- **Qué queda:** de todo un poco, como en la copia original: 1,650 servicios realizados, citas por atender, al menos 177 que no asistieron y 170 canceladas. Las fechas de alta de clientes, autos y asesores se recorren igual.
- **Citas de hoy:** quedan **10 programadas repartidas a lo largo del día** (ninguna en domingo), para que según la hora unas salgan vencidas (en gris) y otras pendientes. Se toman citas de la propia copia (primero las que quedaron en días anteriores y luego las más lejanas), cambiando solo la fecha, la hora y, si ese bloque está ocupado, el asesor. Las de días anteriores que sobran quedan como `NO_ASISTIO`.
- **Precios para cada año:** se arma una lista por año, del primer año con servicios hasta el actual. Las listas de 2025 y 2026 de la copia se conservan tal cual; los demás años suben o bajan 6 % por año (siempre al menos $100 de diferencia) con precios que terminan en 90. Así las ventas de Estadísticas tienen precio en todos los años.
- **Seguridad:** los 7 archivos se escriben de golpe con archivos temporales; si algo falla a la mitad (por ejemplo, un CSV abierto en otro programa), todo queda como estaba. Resetear dos veces el mismo día da lo mismo.
- **Aviso:** como los datos viven en una sola carpeta, el reseteo afecta a todas las personas que estén usando la app en ese momento.

El código está en `src/demo.py` (lógica pura y probada). Para cambiar la demostración de base se edita la copia de `datos_demo/`, no `datos/`.

### Base de datos (Supabase)
La app puede leer y escribir en una base PostgreSQL de Supabase en lugar de los CSV. Las pantallas y las reglas son las mismas.

**Configuración:**
1. Ejecutar `schema.sql` en el SQL Editor de Supabase e importar los 7 CSV en el orden que indica ese archivo. Si las tablas se crearon antes de que existiera la columna `orden`, ejecutar además `migracion_orden.sql`.
2. Crear `.streamlit/secrets.toml` (nunca se sube a git):

```toml
[connections.supabase]
dialect = "postgresql"
host = "..."          # botón Connect de Supabase, «Session pooler»
port = 5432
database = "postgres"
username = "postgres.REF_DEL_PROYECTO"
password = "..."

[connections.supabase.query]
sslmode = "require"
```

3. `pip install -r requirements.txt` y ejecutar la app **desde la raíz del proyecto**.

**Cuándo se usa:** con la sección `[connections.supabase]`, la base; sin ella, los CSV. Con `SERVICIO_AUTOS_DATOS` y en las pruebas, siempre CSV. Si la conexión está configurada pero falla, la app muestra el error y no cambia a los CSV.

**Cómo escribe:** cada cambio es una transacción (todo o nada). Si la base lo rechaza (asesor con dos citas a la misma hora, auto con dos citas pendientes, cita ya cumplida, celular, placas o número de serie repetidos), la app lo explica en español y no guarda nada. «Resetear datos» borra las 7 tablas y carga la demostración al día. Un cambio hecho desde otro equipo tarda hasta 30 segundos en verse. La regla del kilometraje mayor que el anterior la revisa la app, no la base.

El código está en `src/datos_supabase.py`.

## Flujo de uso

1. El asesor ingresa el **ID del cliente** (`CL-XXXXX`) o lo **busca por nombre** en tiempo real. Si es un cliente nuevo, lo **registra** primero.
2. La app muestra los **datos del cliente** y sus **automóviles**.
3. Si hay más de un auto, el asesor **selecciona el auto** que recibirá el servicio. Si el auto nunca ha venido, lo **registra** eligiendo su modelo del catálogo `modelos.csv`.
4. La app muestra el **historial del auto**, el **último servicio** y el **servicio sugerido**.
5. El asesor elige una acción:
   - **Agendar cita:** captura fecha, hora, celular y kilometraje, confirma el **asesor sugerido** (o elige otro) y se guarda como *CITA*.
   - **Registrar servicio:** sobre la cita pendiente (si el cliente llegó sin cita, primero se le agenda una), captura el kilometraje real y el asesor que atendió, y se guarda como *SERVICIO REALIZADO* mientras la cita pasa a *CUMPLIDA*.
6. El historial se actualiza al instante y el nuevo registro queda guardado en el CSV.

---

## Tabla de servicios de mantenimiento

Los servicios se aplican cada **10,000 km**. Cada uno incluye "lo del básico" (servicio de 10,000 km) más los trabajos adicionales indicados. La montaña, el país y la altura son solo un **dato curioso** para identificar cada paquete.

| ID servicio | Servicio | Descripción | Montaña | País | Altura |
|---|---|---|---|---|---|
| `SRV-ARY` | 10,000 km | Cambio de aceite y filtro, revisión de niveles, inspección visual de frenos y suspensión, rotación de llantas. | Arayat | Filipinas | 1,026 m |
| `SRV-VSB` | 20,000 km | Lo del básico + filtro de aire del motor y de cabina, revisión o cambio de líquido de frenos. | Vesubio | Italia | 1,281 m |
| `SRV-OLM` | 30,000 km | Lo del básico + revisión de pastillas de freno y batería, alineación y balanceo. | Olimpo | Grecia | 2,918 m |
| `SRV-ETN` | 40,000 km | Lo del básico + bujías (según modelo), anticongelante, filtros de aire y cabina, líquido de frenos. | Etna | Italia | 3,357 m |
| `SRV-FJI` | 50,000 km | Lo del básico + cambio de balatas, filtro de combustible. | Fuji | Japón | 3,776 m |
| `SRV-MTB` | 60,000 km | Lo del básico + banda o correa de distribución y accesorios, filtros, líquido de frenos. | Mont Blanc | Francia/Italia | 4,808 m |
| `SRV-ORZ` | 70,000 km | Lo del básico + revisión de amortiguadores, alineación y balanceo. | Pico de Orizaba | México | 5,636 m |
| `SRV-KLM` | 80,000 km | Lo del básico + bujías, anticongelante, filtros, líquido de frenos, revisión de transmisión. | Kilimanjaro | Tanzania | 5,895 m |
| `SRV-DNL` | 90,000 km | Lo del básico + pastillas y discos de freno, filtro de combustible, revisión de batería. | Denali | Alaska, EE. UU. | 6,190 m |
| `SRV-ILM` | 100,000 km | Lo del básico + aceite de transmisión, revisión mayor de componentes mecánicos y suspensión. | Illimani | Bolivia | 6,438 m |
| `SRV-ACN` | 110,000 km | Lo del básico + alineación y balanceo, revisión del sistema de escape. | Aconcagua | Argentina | 6,961 m |
| `SRV-ANN` | 120,000 km | Lo del básico + bujías, banda de distribución, anticongelante, líquido de frenos, filtros. | Annapurna | Nepal | 8,091 m |
| `SRV-MKL` | 130,000 km | Lo del básico + frenos completos, filtro de combustible, amortiguadores. | Makalu | Nepal/China | 8,485 m |
| `SRV-LHT` | 140,000 km | Lo del básico + prueba de compresión del motor, anticongelante, líquido de dirección. | Lhotse | Nepal/China | 8,516 m |
| `SRV-K2P` | 150,000 km | Lo del básico + alineación y balanceo, revisión de batería y amortiguadores. | K2 | Pakistán/China | 8,611 m |
| `SRV-EVR` | 160,000 km | Servicio mayor: aceite de transmisión y diferencial, suspensión completa, bujías, todos los filtros y revisión general. | Everest | Nepal/China | 8,849 m |

### Reglas para sugerir el siguiente servicio
- **Siguiente servicio:** el escalón de 10,000 km inmediatamente superior al último servicio realizado. Ejemplo: si el último fue el de 40,000 km (Etna), el siguiente es el de 50,000 km (Fuji).
- **Auto sin historial:** se sugiere el servicio correspondiente al múltiplo de 10,000 km más cercano por encima de su kilometraje actual.
- **Servicio vencido:** si el kilometraje actual ya superó el del siguiente servicio, la app lo marca como **vencido** para que el asesor lo priorice. En ese caso **ya no sugiere el escalón siguiente al último servicio**, sino el que corresponde al kilometraje actual: el múltiplo de 10,000 km inmediatamente superior, aplicando el ciclo de 160,000 km. Ejemplos:
  - Último servicio de 30,000 km (Olimpo) y 47,000 km actuales: el de 40,000 km ya pasó, así que está vencido y se sugiere el de 50,000 km (Fuji).
  - Último servicio de 40,000 km (Etna) y 188,888 km actuales: el de 50,000 km ya pasó, así que está vencido. El múltiplo superior es 190,000 km, que en el ciclo equivale a 30,000 km (Olimpo).
- **Después de 160,000 km:** el ciclo vuelve a empezar (170,000 km → paquete de 10,000 km / Arayat; 180,000 km → Vesubio, etc.). Para saber qué paquete corresponde a un kilometraje mayor, se le restan 160,000 km las veces necesarias (190,000 → 30,000).
- **Escalón real en el segundo ciclo:** para saber si un auto con más de 160,000 km está vencido, el último servicio se ubica en su vuelta real: al kilometraje del paquete se le suman 160,000 km las veces necesarias hasta quedar lo más cerca posible del kilometraje registrado en ese servicio (un Olimpo hecho a 190,200 km es el escalón 190,000, no el 30,000).
- **Kilometraje actual:** es el más reciente registrado para el auto en `historial.csv`, ya sea de un servicio o de una cita, o el que el cliente reporta al agendar.
- **Fuente del paquete:** con el kilometraje del escalón ya calculado, el ID, el nombre y la descripción del paquete siempre se buscan en `servicios.csv`.

---

## Estructura de los datos

La información está separada en siete archivos CSV dentro de la carpeta `datos/`. Seis tienen su propio ID, y el **prefijo del ID indica a qué tabla pertenece**; `precios_servicios.csv` no lleva ID propio (cada precio se identifica por servicio + clase + fecha).

### Identificadores

| Archivo | Prefijo | Formato | Ejemplo |
|---|---|---|---|
| `clientes.csv` | `CL-` | 5 caracteres alfanuméricos en mayúsculas | `CL-A7K3P` |
| `automoviles.csv` | `AUT-` | 3 caracteres alfanuméricos en mayúsculas | `AUT-F9D` |
| `modelos.csv` | `MD-` | 5 caracteres alfanuméricos en mayúsculas | `MD-R4N8G` |
| `servicios.csv` | `SRV-` | 3 caracteres alfanuméricos en mayúsculas tomados del nombre de la montaña | `SRV-EVR` |
| `historial.csv` | `HS-` | 5 caracteres alfanuméricos en mayúsculas | `HS-00Q7B` |
| `asesores.csv` | `AS-` | 5 caracteres alfanuméricos en mayúsculas | `AS-R7T2M` |
| `precios_servicios.csv` | — | Sin ID propio: usa el `id_servicio` (`SRV-`) de `servicios.csv` | `SRV-EVR` |

**ID de los servicios:** el prefijo `SRV-` indica que es un servicio y los 3 caracteres se toman del nombre de la montaña para reconocerla a simple vista (Everest → `SRV-EVR`, Mont Blanc → `SRV-MTB`). K2 se completa con la *P* de Pakistán (`SRV-K2P`).

### Relación entre las tablas

```
clientes (CL-)  1 ──── N  automoviles (AUT-)  N ──── 1  modelos (MD-)
                                 │
                                 1
                                 │
                                 N
                          historial (HS-)  N ──── 1  servicios (SRV-)  1 ──── N  precios_servicios
                                 N
                                 │
                                 1
                          asesores (AS-)
```

`precios_servicios` también se relaciona con `modelos` por la `clase_precio` (no por ID): cada modelo pertenece a una clase y cada clase tiene su precio por servicio.

- Un **cliente** puede tener **varios automóviles**.
- Un **automóvil** pertenece a **un solo cliente**.
- Un **modelo** puede estar en muchos automóviles.
- Un **automóvil** tiene **muchos registros** en su historial (citas y servicios realizados).
- Cada registro del historial corresponde a **un servicio** del catálogo.
- Cada registro del historial lo atiende **un asesor**; un asesor tiene **muchos registros**. Se relacionan siempre por `id_asesor`, nunca por el nombre en texto.

### `clientes.csv`
Datos del propietario.

| Columna | Descripción | Ejemplo |
|---|---|---|
| `id_cliente` | ID del cliente. | `CL-A7K3P` |
| `nombre` | Nombre(s). | `María Fernanda` |
| `apellido_paterno` | Apellido paterno. | `López` |
| `apellido_materno` | Apellido materno. | `Ramírez` |
| `telefono_celular` | Celular, 10 dígitos. | `5512345678` |
| `correo` | Correo electrónico (ficticio). | `maria.lopez@ejemplo.com` |
| `fecha_alta` | Fecha de registro como cliente (AAAA-MM-DD). | `2021-05-14` |

### `automoviles.csv`
Vehículos registrados, cada uno ligado a su propietario y a su modelo.

| Columna | Descripción | Ejemplo |
|---|---|---|
| `id_automovil` | ID del automóvil. | `AUT-F9D` |
| `id_cliente` | Propietario (relación con `clientes.csv`). Siempre es un ID `CL-`, nunca el nombre en texto. | `CL-A7K3P` |
| `id_modelo` | Modelo (relación con `modelos.csv`). | `MD-R4N8G` |
| `anio` | Año del vehículo. | `2022` |
| `placas` | Placas (ficticias). | `ABC-123-D` |
| `color` | Color. | `Gris` |
| `numero_serie` | Número de serie / VIN (ficticio). | `3FTEX1234NPA00001` |
| `fecha_alta` | Fecha de registro del auto en la agencia. | `2022-02-03` |

### `modelos.csv`
Catálogo de modelos Ford. Es la lista desplegable de la que se elige el modelo al **registrar un auto nuevo**. No contiene autos de clientes: esos están en `automoviles.csv`.

| Columna | Descripción | Ejemplo |
|---|---|---|
| `id_modelo` | ID del modelo. | `MD-R4N8G` |
| `marca` | Marca. | `Ford` |
| `modelo` | Nombre del modelo. | `Ranger` |
| `segmento` | Tipo de vehículo: Pickup, SUV, Deportivo, etc. | `Pickup` |
| `cilindros` | Cilindros del motor de la versión más común (ficticio). `0` en los eléctricos. | `6` |
| `clase_precio` | Clase de precio del modelo: `COMPACTO`, `ESTANDAR`, `V6`, `V8` o `ELECTRICO` (ver [`precios_servicios.csv`](#precios_servicioscsv)). | `V6` |

Cada modelo tiene **un solo** valor de `cilindros` aunque en la vida real tenga varias versiones (una Lobo puede ser V6 o V8): se toma el de la versión más común. Los eléctricos van siempre en `ELECTRICO`.

Incluye 50 modelos reales, ordenados alfabéticamente, más un registro llamado **"Modelo de prueba"** (segmento `Prueba`) para hacer pruebas. Los modelos son de distintos segmentos (Pickup, SUV, Van, Minivan, Sedán, Compacto, Subcompacto, Deportivo y Eléctrico), por ejemplo Ranger, Lobo, F-250 Super Duty, Maverick, Bronco, Escape, Explorer, Territory, Transit, Mustang, Mustang Mach-E y F-150 Lightning. También están los que ya no se venden (Fiesta, Figo, Fusion, Focus, Ikon, Windstar, etc.), porque hay clientes que los tienen y siguen viniendo a servicio.

### `servicios.csv`
Catálogo fijo de los 16 paquetes de mantenimiento (10,000 a 160,000 km), uno por montaña, ordenados por kilometraje y altura (ver [tabla de servicios](#tabla-de-servicios-de-mantenimiento)). Es la **única fuente** para saber qué servicio toca: la app siempre lo busca aquí y nunca lo calcula ni lo inventa por su cuenta. El ciclo de mantenimiento es el kilometraje del último paquete (160,000 km).

| Columna | Descripción | Ejemplo |
|---|---|---|
| `id_servicio` | ID del servicio (montaña abreviada). | `SRV-ETN` |
| `kilometraje_servicio` | Kilometraje al que corresponde. | `40000` |
| `descripcion` | Trabajos que incluye. | `Lo del básico + bujías…` |
| `montana` | Nombre de la montaña. | `Etna` |
| `pais` | País donde se ubica. | `Italia` |
| `altura_m` | Altura en metros. | `3357` |

### `precios_servicios.csv`
Precio de cada paquete en **pesos mexicanos** (IVA incluido, ficticios), según la clase de precio del modelo y desde qué fecha rige. No lleva ID propio: cada fila se identifica por `id_servicio` + `clase_precio` + `vigente_desde`.

| Columna | Descripción | Ejemplo |
|---|---|---|
| `id_servicio` | Paquete (relación con `servicios.csv`). | `SRV-ARY` |
| `clase_precio` | Clase de precio del modelo (ver tabla de abajo). | `V6` |
| `precio_mxn` | Precio en pesos mexicanos, número entero. | `2290` |
| `vigente_desde` | Primer día (AAAA-MM-DD) en que rige ese precio. | `2026-01-01` |

**Clases de precio.** El precio depende del motor, porque una Lobo de 6 u 8 cilindros lleva más aceite, bujías y freno que una EcoSport de 4. Se usan 5 clases (y no un precio por modelo) para que un cambio de precios sean 5 filas por servicio y no 50:

| Clase | Qué agrupa | Factor sobre `ESTANDAR` |
|---|---|---|
| `COMPACTO` | Subcompactos y compactos de 3 o 4 cilindros (Figo, Fiesta, Focus, Ka…). | ×0.90 |
| `ESTANDAR` | 4 cilindros: EcoSport, Escape, Ranger, Maverick, Fusion… Es el precio base. | ×1.00 |
| `V6` | 6 cilindros: Lobo, Bronco, Explorer, Expedition, Transit… | ×1.20 |
| `V8` | 8 cilindros: Mustang, F-250/350/450, Excursion, E-Series… | ×1.50 |
| `ELECTRICO` | Mach-E, F-150 Lightning, E-Transit: no llevan aceite ni bujías. | ×0.70 |

**Cómo cambian los precios sin perder los anteriores.** Un cambio de precios **agrega** filas con una `vigente_desde` nueva; nunca se editan las anteriores. El precio que aplica en una fecha es el de la fila más reciente cuyo `vigente_desde` sea menor o igual a esa fecha. Así un servicio de 2025 conserva su precio de 2025. Los datos de demostración traen dos listas, `2025-01-01` y `2026-01-01` (la de 2026 es alrededor de 6 % más alta); cada una tiene los 16 servicios × 5 clases (160 filas).

**Dónde se usa el precio.** En la ficha, el de **hoy** para el paquete elegido; al agendar, el del **día de la cita**. Solo se muestra: no se guarda en `historial.csv`. Si el modelo no tiene clase o no hay un precio vigente en esa fecha, la app avisa «Sin precio registrado» en lugar de inventar uno.

### `historial.csv`
Citas y mantenimientos realizados. **Cada fila es un evento** (una cita o una confirmación de servicio), por lo que un mismo auto aparece en varias filas.

| Columna | Descripción | Ejemplo |
|---|---|---|
| `id_historial` | ID del registro. | `HS-00Q7B` |
| `id_automovil` | Auto atendido (relación con `automoviles.csv`). | `AUT-F9D` |
| `id_servicio` | Servicio aplicado o por aplicar (relación con `servicios.csv`). | `SRV-FJI` |
| `tipo_registro` | `CITA` o `SERVICIO_REALIZADO`. | `CITA` |
| `fecha_registro` | Fecha en que se capturó el registro. | `2026-03-10` |
| `kilometraje` | Kilometraje del auto al momento del registro. | `39850` |
| `fecha_cita` | Fecha programada (solo para `CITA`). | `2026-03-18` |
| `hora_cita` | Hora programada en formato 24 h (solo para `CITA`). | `09:30` |
| `telefono_contacto` | Celular de contacto para la cita (10 dígitos). | `5512345678` |
| `estado_cita` | `PROGRAMADA`, `CUMPLIDA`, `CANCELADA` o `NO_ASISTIO` (solo para `CITA`). | `CUMPLIDA` |
| `fecha_servicio` | Fecha en que se realizó el servicio (solo para `SERVICIO_REALIZADO`). | `2026-03-18` |
| `id_cita_origen` | `id_historial` de la cita que dio origen al servicio (vacío si llegó sin cita). | `HS-00Q7B` |
| `proxima_visita` | Fecha sugerida para la siguiente visita (solo para `SERVICIO_REALIZADO`). Es la única fecha que puede ser futura. | `2026-08-02` |
| `id_asesor` | Asesor de servicio que agendó la cita o atendió el servicio (relación con `asesores.csv`). | `AS-R7T2M` |
| `observaciones` | Notas libres. | `Cliente reporta ruido en frenos` |

### `asesores.csv`
Catálogo de los asesores de servicio de la agencia. Llena la lista desplegable del asesor al agendar una cita o confirmar un servicio.

| Columna | Descripción | Ejemplo |
|---|---|---|
| `id_asesor` | ID del asesor. | `AS-R7T2M` |
| `nombre` | Nombre(s). | `Ramón` |
| `apellido_paterno` | Apellido paterno. | `Treviño` |
| `apellido_materno` | Apellido materno. | `Garza` |
| `telefono_celular` | Celular, 10 dígitos (ficticio). | `5513427781` |
| `correo` | Correo electrónico (ficticio). | `ramon.trevino@ejemplo.com` |
| `fecha_alta` | Fecha de ingreso a la agencia (AAAA-MM-DD). | `2015-09-01` |
| `activo` | `SI` o `NO`. Solo los activos se pueden sugerir o asignar a registros nuevos; los inactivos se conservan para el historial. | `SI` |

**Notas sobre los datos de demostración:**
- 6 asesores, todos activos, que reparten las visitas del historial.
- 200 clientes y 246 autos: 164 clientes con un auto, 26 con dos y 10 con tres, para probar la selección del vehículo.
- 51 modelos en el catálogo (50 reales y 1 de prueba), cada uno con sus cilindros y su clase de precio, y alrededor de 3,300 registros de historial.
- 160 precios (16 servicios × 5 clases × 2 vigencias: 2025 y 2026).
- El historial de cada auto es coherente con su año: el kilometraje siempre crece con el tiempo y ninguna visita tiene fecha futura.
- 28 autos nunca han venido a servicio (algunos ya tienen su primera cita programada), para probar el registro de auto nuevo y la regla de auto sin historial.
- Se incluyen casos variados: autos al corriente, autos con servicio vencido, autos sin historial, citas pendientes, citas canceladas, clientes que no asistieron y servicios realizados sin cita previa.

---

## Validaciones

- **IDs:** prefijo correcto según la tabla y caracteres alfanuméricos en mayúsculas: 3 para `AUT-` y `SRV-`, y 5 para `CL-`, `MD-`, `HS-` y `AS-`.
- **Fechas de visita:** ninguna visita registrada (`fecha_registro`, `fecha_servicio`) puede ser futura; las únicas fechas futuras permitidas son las de la próxima visita: `proxima_visita` y la `fecha_cita` de una cita `PROGRAMADA`.
- **Unicidad:** ningún ID se repite dentro de su archivo.
- **Relaciones:** todo `id_cliente`, `id_modelo`, `id_automovil`, `id_servicio` e `id_asesor` usado en otra tabla debe existir en su archivo de origen.
- **Asesor:** los registros nuevos solo se asignan a asesores con `activo` = `SI`, y ningún registro puede tener `fecha_registro` anterior a la `fecha_alta` de su asesor.
- **Celular:** exactamente 10 dígitos numéricos. En los datos de demostración, los celulares de clientes, asesores y contactos de cita empiezan con `55`.
- **Fecha de cita:** no puede ser anterior a la fecha actual.
- **Hora de cita:** el taller trabaja de lunes a sábado, con jornada de 08:00 a 17:00 (8 horas de trabajo y 1 de comida). Las citas se dan en bloques de media hora (siempre en punto o y media, nunca 3:15): de **08:00 a 13:30** y de **15:00 a 16:30**. De 14:00 a 15:00 no hay citas por ser la hora de comida, y la última cita del día es a las 16:30. En cada bloque, un asesor solo puede tener una cita. Un auto que llega sin cita se agenda para hoy si queda un bloque libre, o para un día posterior.
- **Kilometraje:** número entero positivo y nunca menor al último registrado para ese auto.
- **Confirmación de servicio:** no se puede confirmar una cita cancelada ni confirmar dos veces la misma cita.
- **Precios:** todo `id_servicio` de `precios_servicios.csv` debe existir en `servicios.csv`; todo modelo debe tener una `clase_precio` válida (`COMPACTO`, `ESTANDAR`, `V6`, `V8` o `ELECTRICO`); `ELECTRICO` si y solo si el modelo tiene `cilindros` en `0`; el precio es un entero positivo; no se repite una misma combinación `id_servicio` + `clase_precio` + `vigente_desde`; y cada servicio tiene precio para las 5 clases en cada vigencia.

---

## Estructura del proyecto (propuesta)

```
servicio-autos/
├── datos/
│   ├── clientes.csv
│   ├── automoviles.csv
│   ├── modelos.csv
│   ├── servicios.csv
│   ├── historial.csv
│   ├── asesores.csv
│   └── precios_servicios.csv
├── datos_demo/          # Copia limpia de los 7 CSV (con las fechas del día en que se generó) para «Resetear datos»
├── .streamlit/
│   └── config.toml      # Tema visual «Azul acero» (colores, bordes, letra)
├── src/
│   ├── app.py           # Interfaz Streamlit (punto de entrada)
│   ├── estilos.py       # Diseño: tarjetas, encabezado, íconos y etiquetas de estado
│   ├── formato.py       # Formatos de presentación (celular 55-2826-1387)
│   ├── config.py        # Nombre de la app, carpeta de datos y horario del taller
│   ├── datos.py         # Lectura de los CSV
│   ├── busqueda.py      # Búsqueda por ID de auto, ID de cliente o nombre
│   ├── mantenimiento.py # Km actual, último servicio y servicio sugerido
│   ├── registro_servicio.py # «Registrar servicio»: reglas, validación y guardado (servicio nuevo + cita CUMPLIDA)
│   ├── precios.py       # Precio vigente de un paquete según la clase del modelo y la fecha
│   ├── recuperar.py     # Clientes a recuperar: quién entra, días de retraso y rangos
│   ├── demo.py          # «Resetear datos»: pone la demostración al día para la fecha de hoy
│   ├── estadisticas.py  # Cálculos de la sección Estadísticas (autos, ventas, asesores, clientes, citas)
│   ├── graficas.py      # Gráficas de Estadísticas (Altair)
│   └── static/          # Copias ligeras que sirve la app: fondo.jpg (fondo de pantalla) y logo.svg (silueta blanca del auto del encabezado), más favicon.png (ícono de la pestaña)
├── pruebas/             # Pruebas con pytest
├── herramientas/        # Revisor de consistencia de historial.csv
├── requirements.txt
└── README.md
```

## Cómo ejecutar

```
pip install -r requirements.txt
streamlit run src/app.py
python -m pytest pruebas
```

Para probar sin tocar `datos/`, la variable de entorno `SERVICIO_AUTOS_DATOS` puede apuntar a una copia de los CSV.

---

## Tecnologías

Python, [Streamlit](https://streamlit.io) y pandas. La búsqueda en tiempo real usa el campo nativo `st.text_input` con `live` (requiere Streamlit 1.67 o superior).

---

## Estado del proyecto

En desarrollo por fases:

1. **Búsqueda y ficha del auto** (por ID de auto, ID de cliente o nombre) — lista.
2. Agendar y cancelar citas, y citas sin atender — lista.
3. Registrar la visita (servicio realizado) — lista: «Registrar servicio» sobre una cita; la cita pasa a `CUMPLIDA`.
4. Altas — lista la de cliente nuevo con su auto y su cita. Falta: auto nuevo para un cliente que ya existe y alta de modelos.
5. Precios por servicio — lista: por clase de modelo y con vigencia; se muestran en la ficha, al agendar y en las ventas de Estadísticas.
6. Reportes: sección «Clientes a recuperar» y tablero de **Estadísticas** (autos atendidos, ventas, asesores, estado de clientes y citas no atendidas) — listos. Falta: autos que se atienden por fuera.
7. Pulido y publicación.

---

## Autor

**Luis Alberto Martinez Navarro**, proyecto de portafolio.
