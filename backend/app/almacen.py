"""Clientes y declaraciones en archivos, dentro de `backend/datos/`.

Las declaraciones se guardan por cliente y mes, no por ejercicio: el mismo mes
sirve para un año calendario y para un ejercicio de julio a junio.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import threading
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from .periodos import ejercicio, termino, validar

DATOS = Path(os.environ.get("CM05_DATOS") or Path(__file__).resolve().parents[1] / "datos")
# El bot escribe desde otro hilo: leer, cambiar y guardar va siempre con el candado.
candado = threading.RLock()


class NoExiste(KeyError):
    pass


def _leer(ruta: Path, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return defecto


def _escribir(ruta: Path, datos: bytes) -> None:
    """Primero a un temporal: si se corta la luz, queda el archivo anterior entero."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(ruta.name + ".tmp")
    temporal.write_bytes(datos)
    temporal.replace(ruta)


def _json(datos) -> bytes:
    return json.dumps(datos, ensure_ascii=False, indent=1).encode("utf-8")


# --- Clientes ------------------------------------------------------------------------


def clientes() -> list[dict]:
    return sorted(_leer(DATOS / "clientes.json", []), key=lambda c: c["nombre"].casefold())


def cliente(id_: str) -> dict:
    hallado = next((c for c in clientes() if c["id"] == id_), None)
    if not hallado:
        raise NoExiste("El cliente no existe.")
    return hallado


def guardar_cliente(datos: dict, id_: str | None = None) -> dict:
    with candado:
        lista = clientes()
        if any(c["cuit"] == datos["cuit"] and c["id"] != id_ for c in lista):
            raise ValueError("Ya hay un cliente con ese CUIT.")
        if id_:
            anterior = cliente(id_)
            if anterior["cuit"] != datos["cuit"] and _carpeta(id_).exists():
                raise ValueError("Este cliente ya tiene declaraciones bajadas: para otro CUIT, creá un cliente nuevo.")
        nuevo = {**datos, "id": id_ or uuid.uuid4().hex[:10]}
        _escribir(DATOS / "clientes.json", _json([c for c in lista if c["id"] != nuevo["id"]] + [nuevo]))
        return nuevo


def borrar_cliente(id_: str) -> None:
    with candado:
        cliente(id_)
        _escribir(DATOS / "clientes.json", _json([c for c in clientes() if c["id"] != id_]))
        shutil.rmtree(_carpeta(id_), ignore_errors=True)


# --- Declaraciones -------------------------------------------------------------------


def _carpeta(cliente_id: str) -> Path:
    return DATOS / "declaraciones" / cliente_id


def _ficha(cliente_id: str, periodo: str) -> Path:
    return _carpeta(cliente_id) / f"{validar(periodo)}.json"


def declaracion(cliente_id: str, periodo: str) -> dict | None:
    cliente(cliente_id)
    return _leer(_ficha(cliente_id, periodo), None)


def guardar_declaracion(cliente_id: str, periodo: str, pdf: bytes, datos: dict) -> None:
    with candado:
        cliente(cliente_id)  # Pudieron borrarlo mientras el bot trabajaba.
        _escribir(_carpeta(cliente_id) / f"{validar(periodo)}.pdf", pdf)
        _escribir(_ficha(cliente_id, periodo), _json({**datos, "bajada": datetime.now().isoformat(timespec="seconds")}))


def marcar_no_presentada(cliente_id: str, periodo: str) -> bool:
    """Devuelve False si ya había una bajada: no se borra porque ARCA un día no la muestre."""
    with candado:
        cliente(cliente_id)
        if (_leer(_ficha(cliente_id, periodo), None) or {}).get("bajada"):
            return False
        _escribir(_ficha(cliente_id, periodo), _json({"no_presentada": datetime.now().isoformat(timespec="seconds")}))
        return True


def pdf(cliente_id: str, periodo: str) -> bytes:
    cliente(cliente_id)
    try:
        return (_carpeta(cliente_id) / f"{validar(periodo)}.pdf").read_bytes()
    except FileNotFoundError:
        raise NoExiste("La declaración de ese mes todavía no se bajó.") from None


def nombre_pdf(cliente_: dict, periodo: str) -> str:
    limpio = "".join(c for c in cliente_["nombre"] if c.isalnum() or c in "&.-_ ").strip(" .")
    return f"{periodo} - DDJJ IVA - {limpio}.pdf"


def del_ejercicio(cliente_id: str, desde: str) -> list[dict]:
    """Los doce meses, con lo que haya de cada uno."""
    salida = []
    for periodo in ejercicio(desde):
        d = declaracion(cliente_id, periodo) or {}
        estado = "bajada" if d.get("bajada") else "futuro" if not termino(periodo) else "no_presentada" if d.get("no_presentada") else "sin_bajar"
        salida.append({"periodo": periodo, "estado": estado, "consultada": d.get("no_presentada"),
                       **{k: d.get(k) for k in ("presentada", "formulario", "presentaciones", "copia", "avisos", "cifras", "bajada")}})
    return salida


def zip_del_ejercicio(cliente_id: str, desde: str) -> bytes:
    quien, salida, cuantos = cliente(cliente_id), io.BytesIO(), 0
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for m in del_ejercicio(cliente_id, desde):
            if m["estado"] == "bajada":
                z.writestr(nombre_pdf(quien, m["periodo"]), pdf(cliente_id, m["periodo"]))
                cuantos += 1
    if not cuantos:
        raise NoExiste("Todavía no hay declaraciones bajadas de ese ejercicio.")
    return salida.getvalue()
