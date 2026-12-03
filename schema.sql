-- Esquema para Supabase (PostgreSQL): una tabla por cada CSV de datos/.
-- Las columnas tienen el mismo nombre y orden que en los CSV, más `orden` al final
-- (se llena sola; la app la usa para leer las filas siempre en el mismo orden).
-- Este archivo solo crea tablas vacías: no carga datos ni borra nada.
-- Se pega completo en el SQL Editor de Supabase y se ejecuta una vez.
--
-- Orden para importar los CSV:
--   1. clientes.csv
--   2. asesores.csv
--   3. modelos.csv
--   4. servicios.csv
--   5. precios_servicios.csv   (necesita servicios)
--   6. automoviles.csv         (necesita clientes y modelos)
--   7. historial.csv           (necesita automoviles, servicios y asesores)

begin;  -- todo o nada: si algo falla, no queda ninguna tabla a medias

-- 1. Clientes
create table public.clientes (
    id_cliente        text primary key check (id_cliente ~ '^CL-[A-Z0-9]{5}$'),
    nombre            text not null,
    apellido_paterno  text not null,
    apellido_materno  text not null,
    telefono_celular  text not null unique check (telefono_celular ~ '^[0-9]{10}$'),
    correo            text not null,
    fecha_alta        date not null,
    orden             bigint generated always as identity
);

-- 2. Asesores de servicio
create table public.asesores (
    id_asesor         text primary key check (id_asesor ~ '^AS-[A-Z0-9]{5}$'),
    nombre            text not null,
    apellido_paterno  text not null,
    apellido_materno  text not null,
    telefono_celular  text not null check (telefono_celular ~ '^[0-9]{10}$'),
    correo            text not null,
    fecha_alta        date not null,
    activo            text not null check (activo in ('SI', 'NO')),
    orden             bigint generated always as identity
);

-- 3. Catálogo de modelos
create table public.modelos (
    id_modelo     text primary key check (id_modelo ~ '^MD-[A-Z0-9]{5}$'),
    marca         text not null,
    modelo        text not null,
    segmento      text not null,
    cilindros     smallint not null check (cilindros >= 0),
    clase_precio  text not null
        check (clase_precio in ('COMPACTO', 'ESTANDAR', 'V6', 'V8', 'ELECTRICO')),
    -- ELECTRICO si y solo si no tiene cilindros
    constraint modelos_electrico_sin_cilindros
        check ((clase_precio = 'ELECTRICO') = (cilindros = 0)),
    orden         bigint generated always as identity
);

-- 4. Catálogo de paquetes de mantenimiento (montañas)
create table public.servicios (
    id_servicio           text primary key check (id_servicio ~ '^SRV-[A-Z0-9]{3}$'),
    kilometraje_servicio  integer not null unique check (kilometraje_servicio > 0),
    descripcion           text not null,
    montana               text not null,
    pais                  text not null,
    altura_m              integer not null check (altura_m > 0),
    orden                 bigint generated always as identity
);

-- 5. Precios (sin ID propio: servicio + clase + fecha de vigencia)
create table public.precios_servicios (
    id_servicio    text not null references public.servicios (id_servicio),
    clase_precio   text not null
        check (clase_precio in ('COMPACTO', 'ESTANDAR', 'V6', 'V8', 'ELECTRICO')),
    precio_mxn     integer not null check (precio_mxn > 0),
    vigente_desde  date not null,
    orden          bigint generated always as identity,
    primary key (id_servicio, clase_precio, vigente_desde)
);

-- 6. Automóviles de clientes
create table public.automoviles (
    id_automovil  text primary key check (id_automovil ~ '^AUT-[A-Z0-9]{3}$'),
    -- Un auto no puede apuntar a un cliente que no existe
    id_cliente    text not null references public.clientes (id_cliente),
    id_modelo     text not null references public.modelos (id_modelo),
    anio          smallint not null check (anio > 1900),
    placas        text not null unique,
    color         text not null,
    -- Sin prohibir I, O ni Q: hay autos anteriores a esa regla que las llevan
    numero_serie  text not null unique check (numero_serie ~ '^[A-Z0-9]{17}$'),
    fecha_alta    date not null,
    orden         bigint generated always as identity
);

-- 7. Historial: citas y servicios realizados
create table public.historial (
    id_historial       text primary key check (id_historial ~ '^HS-[A-Z0-9]{5}$'),
    id_automovil       text not null references public.automoviles (id_automovil),
    id_servicio        text not null references public.servicios (id_servicio),
    tipo_registro      text not null check (tipo_registro in ('CITA', 'SERVICIO_REALIZADO')),
    fecha_registro     date not null,
    -- Kilometraje nunca negativo
    kilometraje        integer not null check (kilometraje >= 0),
    fecha_cita         date,
    hora_cita          time,
    telefono_contacto  text check (telefono_contacto ~ '^[0-9]{10}$'),
    estado_cita        text
        check (estado_cita in ('PROGRAMADA', 'CUMPLIDA', 'CANCELADA', 'NO_ASISTIO')),
    fecha_servicio     date,
    -- unique: una cita se cumple una sola vez
    id_cita_origen     text unique references public.historial (id_historial),
    proxima_visita     date,
    id_asesor          text not null references public.asesores (id_asesor),
    observaciones      text check (char_length(observaciones) <= 120),
    orden              bigint generated always as identity,

    -- Cada tipo de registro usa sus columnas; las demás van vacías.
    -- Además impide una cita sin fecha u hora, que se saltaría la regla
    -- de "un asesor, una cita por horario".
    constraint historial_columnas_segun_tipo check (
        (tipo_registro = 'CITA'
            and fecha_cita is not null
            and hora_cita is not null
            and estado_cita is not null
            and fecha_servicio is null
            and id_cita_origen is null
            and proxima_visita is null)
        or
        (tipo_registro = 'SERVICIO_REALIZADO'
            and fecha_servicio is not null
            and fecha_cita is null
            and hora_cita is null
            and telefono_contacto is null
            and estado_cita is null)
    )
);

-- Un asesor no puede tener dos citas PROGRAMADAS a la misma fecha y hora
create unique index historial_asesor_sin_doble_cita
    on public.historial (id_asesor, fecha_cita, hora_cita)
    where estado_cita = 'PROGRAMADA';

-- Un auto solo puede tener una cita PROGRAMADA
create unique index historial_una_cita_programada_por_auto
    on public.historial (id_automovil)
    where estado_cita = 'PROGRAMADA';

-- Índices para las búsquedas por relación
create index automoviles_por_cliente on public.automoviles (id_cliente);
create index historial_por_auto on public.historial (id_automovil);

-- Seguridad: en Supabase, una tabla de "public" sin RLS se puede leer y
-- modificar con la llave pública (anon). Con RLS activado y sin políticas,
-- esa llave no ve nada. Las políticas se definen cuando se conecte la app.
alter table public.clientes          enable row level security;
alter table public.asesores          enable row level security;
alter table public.modelos           enable row level security;
alter table public.servicios         enable row level security;
alter table public.precios_servicios enable row level security;
alter table public.automoviles       enable row level security;
alter table public.historial         enable row level security;

commit;
