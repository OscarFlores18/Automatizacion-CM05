"""La clave fiscal de ARCA de cada cliente.

Va al Administrador de credenciales de Windows, nunca a `datos/` ni a los
registros. La API solo dice si está cargada: no la devuelve.
"""

from __future__ import annotations

import os

import keyring
from keyring.errors import PasswordDeleteError

SERVICIO = os.environ.get("CM05_CLAVES", "Automatizacion CM05")


def guardar(cliente_id: str, usuario: str, clave: str) -> None:
    keyring.set_password(SERVICIO, f"{cliente_id}:usuario", usuario)
    keyring.set_password(SERVICIO, f"{cliente_id}:clave", clave)


def leer(cliente_id: str) -> tuple[str, str] | None:
    """Para el bot. No se expone en la API."""
    usuario = keyring.get_password(SERVICIO, f"{cliente_id}:usuario")
    clave = keyring.get_password(SERVICIO, f"{cliente_id}:clave")
    return (usuario, clave) if usuario and clave else None


def estado(cliente_id: str) -> dict:
    datos = leer(cliente_id)
    return {"usuario": datos[0] if datos else "", "cargada": bool(datos)}


def borrar(cliente_id: str) -> None:
    for parte in ("usuario", "clave"):
        try:
            keyring.delete_password(SERVICIO, f"{cliente_id}:{parte}")
        except PasswordDeleteError:
            pass
