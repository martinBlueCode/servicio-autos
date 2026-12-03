"""Precios de los paquetes de servicio (lógica pura, solo lee).

El precio depende del paquete (`servicios.csv`) y de la clase de precio del modelo (`modelos.csv`:
COMPACTO, ESTANDAR, V6, V8 o ELECTRICO). `precios_servicios.csv` guarda todas las vigencias: el precio
que aplica en una fecha es el de la fila más reciente cuyo `vigente_desde` sea menor o igual a esa fecha,
así un cambio de precios agrega filas y nunca pisa las anteriores.
"""

from dataclasses import dataclass

# Nombre de cada clase como se muestra en pantalla
NOMBRE_CLASE = {
    "COMPACTO": "Compacto",
    "ESTANDAR": "Estándar",
    "V6": "V6",
    "V8": "V8",
    "ELECTRICO": "Eléctrico",
}


@dataclass
class Precio:
    """Precio vigente de un paquete para un modelo."""

    monto: int           # pesos mexicanos, IVA incluido
    clase: str           # clase de precio del modelo (ver NOMBRE_CLASE)
    vigente_desde: str   # fecha ISO desde la que rige este precio
    cilindros: int | None  # motor del modelo (0 = eléctrico); None si el CSV no lo trae

    @property
    def nombre_clase(self):
        return NOMBRE_CLASE.get(self.clase, self.clase)

    @property
    def descripcion_clase(self):
        """'Clase V6 · 6 cilindros'; los eléctricos no llevan cilindros."""
        texto = f"Clase {self.nombre_clase}"
        if self.cilindros:
            texto += f" · {self.cilindros} cilindros"
        return texto


def precio_vigente(precios, id_servicio, clase, fecha):
    """Precio (monto, vigente_desde) del paquete para esa clase en esa fecha, o None si no hay uno vigente.

    precios: DataFrame de precios_servicios.csv. fecha: un `date`.
    """
    filas = precios[
        (precios["id_servicio"] == id_servicio)
        & (precios["clase_precio"] == clase)
        & (precios["vigente_desde"] <= fecha.isoformat())  # fechas ISO: se comparan como texto
    ]
    if filas.empty:
        return None
    fila = filas.sort_values("vigente_desde", ascending=False).iloc[0]
    return int(fila["precio_mxn"]), fila["vigente_desde"]


def precio_del_servicio(modelos, precios, id_modelo, id_servicio, fecha):
    """Precio del paquete para el modelo del auto en esa fecha, o None si no se puede determinar.

    None cuando el modelo no existe, no tiene clase de precio, o no hay un precio vigente en esa fecha
    (por ejemplo, la fecha es anterior a la primera lista de precios).
    """
    if id_servicio is None or "clase_precio" not in modelos.columns:
        return None
    modelo = modelos[modelos["id_modelo"] == id_modelo]
    if modelo.empty or not modelo.iloc[0]["clase_precio"]:
        return None
    clase = modelo.iloc[0]["clase_precio"]
    encontrado = precio_vigente(precios, id_servicio, clase, fecha)
    if encontrado is None:
        return None
    monto, vigente_desde = encontrado
    cilindros = modelo.iloc[0].get("cilindros", "")
    return Precio(
        monto=monto,
        clase=clase,
        vigente_desde=vigente_desde,
        cilindros=int(cilindros) if str(cilindros).isdigit() else None,
    )
