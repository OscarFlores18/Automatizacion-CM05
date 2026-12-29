"""API de la automatización CM05. Solo atiende a esta PC (127.0.0.1)."""

from __future__ import annotations

import re
from typing import Annotated
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import almacen, credenciales, descargas
from .periodos import validar

app = FastAPI(title="Automatización CM05", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def solo_esta_pagina(request: Request, seguir):
    """Otra página abierta en el navegador no puede mandar cambios a esta API."""
    origen = request.headers.get("origin")
    if origen and not re.fullmatch(r"http://(localhost|127\.0\.0\.1)(:\d+)?", origen):
        return JSONResponse({"detail": "Origen no permitido."}, status_code=403)
    return await seguir(request)


@app.exception_handler(almacen.NoExiste)
async def _no_existe(_: Request, e: almacen.NoExiste):
    return JSONResponse({"detail": e.args[0]}, status_code=404)


@app.exception_handler(RequestValidationError)
async def _mal_pedido(_: Request, e: RequestValidationError):
    # Los mensajes propios ya están en castellano; los de pydantic, no.
    error = e.errors()[0]
    texto = error["msg"].removeprefix("Value error, ") if error["type"] == "value_error" else f"Revisá el dato «{error['loc'][-1]}»: no es válido."
    return JSONResponse({"detail": texto}, status_code=400)


@app.exception_handler(ValueError)
async def _invalido(_: Request, e: ValueError):
    return JSONResponse({"detail": str(e)}, status_code=400)


# --- Modelos ---------------------------------------------------------------------------


def limpiar_cuit(texto: str) -> str:
    n = re.sub(r"\D", "", texto)
    if len(n) != 11:
        raise ValueError("El CUIT tiene que tener 11 números.")
    verificador = 11 - sum(int(a) * b for a, b in zip(n, (5, 4, 3, 2, 7, 6, 5, 4, 3, 2))) % 11
    if {11: 0}.get(verificador, verificador) != int(n[10]):
        raise ValueError("Ese CUIT no es válido: revisá los números.")
    return n


class Cliente(BaseModel):
    nombre: Annotated[str, Field(max_length=120)]
    cuit: str
    # El mes en que arranca el ejercicio: 1 si es de enero a diciembre, 7 si es de julio a junio.
    mes_inicio: Annotated[int, Field(ge=1, le=12)] = 1

    @field_validator("nombre")
    @classmethod
    def _nombre(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Falta el nombre del cliente.")
        return " ".join(v.split())

    @field_validator("cuit")
    @classmethod
    def _cuit(cls, v: str) -> str:
        return limpiar_cuit(v)


class Clave(BaseModel):
    usuario: str
    clave: Annotated[str, Field(min_length=1, max_length=200)]

    @field_validator("usuario")
    @classmethod
    def _usuario(cls, v: str) -> str:
        return limpiar_cuit(v)


class Bajar(BaseModel):
    desde: str
    solo: list[str] | None = None
    visible: bool = False


# --- Clientes --------------------------------------------------------------------------


def _con_clave(c: dict) -> dict:
    return {**c, "clave": credenciales.estado(c["id"])}


def _sin_descarga(id_: str) -> None:
    if descargas.activa(id_):
        raise HTTPException(409, "Se están bajando las declaraciones de este cliente: esperá a que termine o frenalo.")


@app.get("/api/clientes")
def ver_clientes():
    return [_con_clave(c) for c in almacen.clientes()]


@app.post("/api/clientes")
def crear_cliente(datos: Cliente):
    return _con_clave(almacen.guardar_cliente(datos.model_dump()))


@app.put("/api/clientes/{id_}")
def cambiar_cliente(id_: str, datos: Cliente):
    _sin_descarga(id_)
    return _con_clave(almacen.guardar_cliente(datos.model_dump(), id_))


@app.delete("/api/clientes/{id_}", status_code=204)
def borrar_cliente(id_: str):
    _sin_descarga(id_)
    almacen.borrar_cliente(id_)
    credenciales.borrar(id_)


@app.put("/api/clientes/{id_}/clave", status_code=204)
def guardar_clave(id_: str, datos: Clave):
    almacen.cliente(id_)
    credenciales.guardar(id_, datos.usuario, datos.clave)


# --- Declaraciones ---------------------------------------------------------------------


def _archivo(datos: bytes, nombre: str, tipo: str, bajar: bool) -> Response:
    modo = "attachment" if bajar else "inline"
    return Response(datos, media_type=tipo, headers={"Content-Disposition": f"{modo}; filename*=UTF-8''{quote(nombre)}", "Cache-Control": "no-store"})


@app.get("/api/clientes/{id_}/declaraciones")
def ver_declaraciones(id_: str, desde: str):
    return almacen.del_ejercicio(id_, desde)


@app.get("/api/clientes/{id_}/declaraciones/{periodo}/pdf")
def ver_pdf(id_: str, periodo: str, bajar: bool = False):
    return _archivo(almacen.pdf(id_, periodo), almacen.nombre_pdf(almacen.cliente(id_), periodo), "application/pdf", bajar)


@app.get("/api/clientes/{id_}/zip")
def bajar_zip(id_: str, desde: str):
    datos = almacen.zip_del_ejercicio(id_, desde)
    return _archivo(datos, f"DDJJ IVA desde {validar(desde)}.zip", "application/zip", True)


@app.post("/api/clientes/{id_}/bajar")
def bajar(id_: str, datos: Bajar):
    descargas.iniciar(id_, datos.desde, datos.solo, datos.visible)
    return descargas.estado()


@app.get("/api/descarga")
def ver_descarga():
    return descargas.estado()


@app.post("/api/descarga/cancelar")
def cancelar_descarga():
    descargas.cancelar()
    return descargas.estado()


@app.get("/api/descarga/captura")
def ver_captura():
    foto = descargas.captura()
    if not foto:
        raise HTTPException(404, "No hay captura.")
    return Response(foto, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
