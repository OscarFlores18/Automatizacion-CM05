"""Corre el bot en segundo plano, de a uno por vez, y guarda cada mes apenas lo baja."""

from __future__ import annotations

import threading
from datetime import datetime

from . import almacen, credenciales
from .bots import portal_iva
from .bots.comun import Cancelado, Pedido, correr, explicar
from .periodos import ejercicio, termino

_candado = threading.Lock()
_cancelar = threading.Event()
_captura: bytes | None = None  # Solo en memoria: la pantalla puede mostrar datos del cliente.
_NADA = {"activa": False, "cliente_id": None, "desde": None, "fin": "", "meses": {}, "registro": [], "problemas": [], "captura": False}
_estado: dict = dict(_NADA)


def estado() -> dict:
    with _candado:
        return {**_estado, "meses": dict(_estado["meses"]), "registro": _estado["registro"][-100:], "problemas": list(_estado["problemas"])}


def captura() -> bytes | None:
    return _captura


def cancelar() -> None:
    _cancelar.set()


def activa(cliente_id: str) -> bool:
    with _candado:
        return _estado["activa"] and _estado["cliente_id"] == cliente_id


def _anotar(texto: str) -> None:
    with _candado:
        _estado["registro"].append({"hora": datetime.now().strftime("%H:%M:%S"), "texto": texto})


def _diagnostico(texto: str) -> None:
    almacen.DATOS.mkdir(parents=True, exist_ok=True)
    with open(almacen.DATOS / "diagnostico.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} {texto}\n")


def _marcar(periodo: str, situacion: str) -> None:
    with _candado:
        _estado["meses"][periodo] = situacion


def iniciar(cliente_id: str, desde: str, solo: list[str], visible: bool = False, de_nuevo: bool = False) -> None:
    """Baja solo los meses elegidos. Con `de_nuevo`, aunque ya estén."""
    global _captura
    cliente = almacen.cliente(cliente_id)
    meses = [m for m in ejercicio(desde) if termino(m) and m in solo]
    if not meses:
        raise ValueError("Ninguno de esos meses terminó todavía: no puede haber declaraciones.")
    cuenta = credenciales.leer(cliente_id)
    if not cuenta:
        raise ValueError("Falta cargar el usuario y la clave de ARCA de este cliente.")
    with _candado:
        if _estado["activa"]:
            raise ValueError("Ya hay una descarga en curso: esperá a que termine o frenala.")
        _cancelar.clear()
        _captura = None
        _estado.update(_NADA, activa=True, cliente_id=cliente_id, desde=desde, meses={m: "pendiente" for m in meses}, registro=[], problemas=[])
    threading.Thread(target=_correr, args=(cliente, meses, cuenta, de_nuevo, visible), daemon=True).start()


def _correr(cliente: dict, meses: list[str], cuenta: tuple[str, str], de_nuevo: bool, visible: bool) -> None:
    global _captura
    id_, hechos = cliente["id"], set()

    def guardar(periodo: str, pdf: bytes, datos: dict) -> None:
        almacen.guardar_declaracion(id_, periodo, pdf, datos)
        hechos.add(periodo)
        _marcar(periodo, "ok")

    def falta(periodo: str) -> None:
        if almacen.marcar_no_presentada(id_, periodo):
            _marcar(periodo, "no_presentada")
        else:
            _marcar(periodo, "ok")
            pedido.problemas.append(f"{periodo[5:]}/{periodo[:4]}: ARCA ya no la muestra, pero estaba bajada de antes: se dejó. Revisala.")

    def ya_esta(periodo: str, dato: dict) -> bool:
        if periodo in hechos:
            return True
        d = almacen.declaracion(id_, periodo) or {}
        # Si después se presentó una rectificativa, cambia la fecha o la cantidad: se baja de nuevo.
        return not de_nuevo and bool(d.get("bajada")) and (d["presentada"], d["presentaciones"]) == (dato["presentada"], dato["presentaciones"])

    pedido = Pedido(cuit=cliente["cuit"], meses=meses, usuario=cuenta[0], clave=cuenta[1], guardar=guardar, falta=falta, ya_esta=ya_esta,
                    marcar=_marcar, visible=visible, avisar=_anotar, cancelar=_cancelar, anotar=_diagnostico)
    fin = "ok"
    try:
        correr(pedido, portal_iva.bajar)
    except Cancelado:
        fin = "cancelado"
    except Exception as e:
        fin = "error"
        pedido.problemas.append(explicar(e, pedido.ultimo_paso))
    _captura = pedido.captura
    with _candado:
        # Lo que quedó por la mitad vuelve a estar sin bajar.
        quedan = {"cancelado": "frenado", "error": "error"}.get(fin, "error")
        for m, s in _estado["meses"].items():
            if s in ("pendiente", "procesando"):
                _estado["meses"][m] = quedan
        _estado.update(activa=False, fin="parcial" if fin == "ok" and pedido.problemas else fin, problemas=pedido.problemas, captura=bool(_captura))
