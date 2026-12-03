-- Agrega la columna `orden` a las 7 tablas ya creadas con schema.sql.
-- La app la usa para leer las filas siempre en el mismo orden (como en los CSV).
-- Se pega completo en el SQL Editor de Supabase y se ejecuta una vez. No borra ni cambia datos.
--
-- Las filas que ya existían se numeran como la base las tiene guardadas, que puede no ser el orden de los CSV.
-- «Resetear datos» en la app las vuelve a cargar en orden (reemplaza lo que haya por la demostración).

begin;  -- todo o nada

alter table public.clientes          add column orden bigint generated always as identity;
alter table public.asesores          add column orden bigint generated always as identity;
alter table public.modelos           add column orden bigint generated always as identity;
alter table public.servicios         add column orden bigint generated always as identity;
alter table public.precios_servicios add column orden bigint generated always as identity;
alter table public.automoviles       add column orden bigint generated always as identity;
alter table public.historial         add column orden bigint generated always as identity;

commit;
