"""Configuración de pytest: permite importar los módulos de src/."""

import hashlib
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

CARPETA_REAL = Path(__file__).resolve().parent.parent / "datos"


def _huellas(carpeta):
    return {c.name: hashlib.sha256(c.read_bytes()).hexdigest() for c in sorted(carpeta.glob("*.csv"))}


@pytest.fixture(scope="session", autouse=True)
def datos_reales_intactos():
    """Guardia: ninguna prueba puede modificar los CSV reales de datos/."""
    antes = _huellas(CARPETA_REAL)
    yield
    assert _huellas(CARPETA_REAL) == antes, "¡Una prueba modificó los CSV reales de datos/!"


@pytest.fixture
def carpeta_temporal(tmp_path):
    """Copia de los 6 CSV en una carpeta temporal, para probar escrituras sin tocar datos/."""
    copia = tmp_path / "datos"
    copia.mkdir()
    for csv_real in CARPETA_REAL.glob("*.csv"):
        shutil.copy2(csv_real, copia / csv_real.name)
    return copia
