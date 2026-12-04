"""Las imágenes de src/static/ también deben cargar cuando la app está publicada en una subcarpeta."""

from pathlib import Path
from urllib.parse import urljoin

import pytest

import estilos

# Dirección donde Streamlit Community Cloud sirve la app por dentro
APP_PUBLICADA = "https://ejemplo.streamlit.app/~/+/"


@pytest.mark.parametrize("imagen", [estilos.IMAGEN_LOGO, estilos.IMAGEN_FONDO])
def test_las_imagenes_se_piden_dentro_de_la_carpeta_de_la_app(imagen):
    assert urljoin(APP_PUBLICADA, imagen).startswith(APP_PUBLICADA + "app/static/")
    assert (Path(estilos.__file__).parent / "static" / Path(imagen).name).is_file()
