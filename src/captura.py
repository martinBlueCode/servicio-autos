"""Captura en los campos de texto: mayúsculas, celular con el formato 56-5487-8963 y kilometraje con comas.

Streamlit no trae máscaras de captura, así que un guion corto en el navegador cambia el texto con cada tecla, antes
de que Streamlit lo reciba. Aplica a todos los campos de texto (st.text_input) y al color de «Cliente nuevo».
- Celular (campos cuya llave termina en «_telefono», y el buscador cuando solo se escriben números): quita lo que
  no sea dígito, se bloquea al llegar a 10 y pone los guiones conforme se escribe. Al pegar, se queda con 10.
- Kilometraje (campos cuya llave termina en «_km»): solo dígitos, con comas de 3 en 3 conforme se escribe.
- Número de serie (llave terminada en «_serie»): mayúsculas, solo letras y números; se bloquea en 17.
- Lo demás: mayúsculas.
Es comodidad para quien captura: la app vuelve a convertir y a validar todo en Python.
"""

import streamlit as st

# Texto fijo: nunca se le agrega nada escrito por el usuario ni leído de los CSV
_GUION = r"""
<script>
(() => {
  const DIGITOS_CELULAR = 10;
  const LARGO_SERIE = 17;
  const CAMPOS = '[data-testid="stTextInput"], [class*="st-key-alta"][class*="_color"]';

  const pideCelular = (campo) =>
    campo.closest('[class*="st-key-"][class*="_telefono"]') !== null ||
    (campo.closest('.st-key-busqueda') !== null && /^[\d\s-]*\d[\d\s-]*$/.test(campo.value));

  const conGuiones = (digitos) =>
    [digitos.slice(0, 2), digitos.slice(2, 6), digitos.slice(6)].filter(Boolean).join('-');

  // Kilometraje y número de serie: los campos cuya llave termina en «_km» y «_serie»
  const llaveTermina = (campo, final) =>
    new RegExp(`(^|\\s)st-key-\\S*${final}(\\s|$)`).test(campo.closest('[class*="st-key-"]')?.className ?? '');
  const pideKilometraje = (campo) => llaveTermina(campo, '_km');
  const pideSerie = (campo) => llaveTermina(campo, '_serie');
  const soloLetrasYNumeros = (texto) => texto.toUpperCase().replace(/[^A-Z0-9]/g, '');

  const conComas = (digitos) => digitos.replace(/\B(?=(\d{3})+(?!\d))/g, ',');

  // Posición en `texto` justo después de su dígito número `cuantos`
  const despuesDelDigito = (texto, cuantos) => {
    let posicion = 0;
    for (let vistos = 0; posicion < texto.length && vistos < cuantos; posicion++) {
      if (/\d/.test(texto[posicion])) vistos++;
    }
    return posicion;
  };

  // Cambia el texto del campo y regresa true si hubo cambio
  const transformar = (campo) => {
    if (!(campo instanceof HTMLInputElement) || campo.closest(CAMPOS) === null) return false;
    const antes = campo.value;
    let cursor = campo.selectionStart ?? antes.length;
    let despues;
    if (pideCelular(campo)) {
      const digitos = antes.replace(/\D/g, '').slice(0, DIGITOS_CELULAR);
      despues = conGuiones(digitos);
      // El cursor queda después del mismo dígito que antes, contando los guiones
      const previos = Math.min(antes.slice(0, cursor).replace(/\D/g, '').length, digitos.length);
      cursor = previos + (previos > 2 ? 1 : 0) + (previos > 6 ? 1 : 0);
    } else if (pideKilometraje(campo)) {
      const todos = antes.replace(/\D/g, '');
      const digitos = todos.replace(/^0+(?=\d)/, '');  // sin ceros a la izquierda
      despues = conComas(digitos);
      const previos = antes.slice(0, cursor).replace(/\D/g, '').length - (todos.length - digitos.length);
      cursor = despuesDelDigito(despues, Math.max(previos, 0));
    } else if (pideSerie(campo)) {
      despues = soloLetrasYNumeros(antes).slice(0, LARGO_SERIE);  // al pegar de más se queda con los primeros 17
      cursor = Math.min(soloLetrasYNumeros(antes.slice(0, cursor)).length, despues.length);
    } else {
      despues = antes.toLocaleUpperCase('es-MX');
    }
    if (despues === antes) return false;
    // Con el «setter» nativo, React nota el cambio y recibe el texto ya transformado
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(campo, despues);
    if (document.activeElement === campo) campo.setSelectionRange(cursor, cursor);
    return true;
  };

  // El celular se bloquea con 10 dígitos y el número de serie con 17 caracteres: la tecla de uno más no entra,
  // ni al final ni en medio. (Si hay texto seleccionado sí se puede escribir encima.)
  const antesDeEscribir = (evento) => {
    const campo = evento.target;
    if (!(campo instanceof HTMLInputElement) || campo.closest(CAMPOS) === null) return;
    const dato = evento.data ?? '';
    const queda = campo.value.slice(0, campo.selectionStart) + campo.value.slice(campo.selectionEnd);
    const celularLleno = /\d/.test(dato) && pideCelular(campo) && queda.replace(/\D/g, '').length >= DIGITOS_CELULAR;
    const serieLlena = /[a-z0-9]/i.test(dato) && pideSerie(campo) && soloLetrasYNumeros(queda).length >= LARGO_SERIE;
    if (celularLleno || serieLlena) evento.preventDefault();
  };

  // «Supr» justo antes de una coma o un guion: salta el separador y borra el dígito (si no, volvería a aparecer)
  const alPulsar = (evento) => {
    const campo = evento.target;
    if (evento.key !== 'Delete' || !(campo instanceof HTMLInputElement) || campo.closest(CAMPOS) === null) return;
    if (!pideCelular(campo) && !pideKilometraje(campo)) return;
    const inicio = campo.selectionStart;
    if (inicio === campo.selectionEnd && /[,-]/.test(campo.value[inicio] ?? '')) {
      campo.setSelectionRange(inicio + 1, inicio + 1);
    }
  };

  // Mientras se compone un carácter (acentos en algunos teclados, teclado del celular) no se toca el texto
  const alEscribir = (evento) => { if (!evento.isComposing) transformar(evento.target); };
  const alTerminarDeComponer = (evento) => {
    if (transformar(evento.target)) evento.target.dispatchEvent(new Event('input', { bubbles: true }));
  };

  // Si el guion se vuelve a ejecutar, se reemplazan los escuchas en vez de acumularlos
  const previo = window.capturaServicio;
  if (previo) {
    document.removeEventListener('beforeinput', previo.antesDeEscribir, true);
    document.removeEventListener('input', previo.alEscribir, true);
    document.removeEventListener('compositionend', previo.alTerminarDeComponer, true);
    document.removeEventListener('keydown', previo.alPulsar, true);
  }
  window.capturaServicio = { antesDeEscribir, alPulsar, alEscribir, alTerminarDeComponer };
  // En fase de captura: corre antes de que Streamlit lea el campo
  document.addEventListener('keydown', alPulsar, true);
  document.addEventListener('beforeinput', antesDeEscribir, true);
  document.addEventListener('input', alEscribir, true);
  document.addEventListener('compositionend', alTerminarDeComponer, true);
})();
</script>
"""


def activar():
    """Activa las mayúsculas y el formato del celular y del kilometraje (una vez por ejecución de la página)."""
    with st.container(key="captura"):  # oculto (ver estilos.py): solo lleva el guion
        st.html(_GUION, unsafe_allow_javascript=True)
