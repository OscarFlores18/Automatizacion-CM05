"""Cuentas con meses escritos como AAAA-MM."""

from __future__ import annotations

import re
from datetime import date


def validar(periodo: str) -> str:
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", periodo or ""):
        raise ValueError("El mes tiene que ser como 2025-07.")
    return periodo


def sumar(periodo: str, meses: int) -> str:
    anio, mes = map(int, periodo.split("-"))
    total = anio * 12 + mes - 1 + meses
    return f"{total // 12}-{total % 12 + 1:02d}"


def ejercicio(desde: str) -> list[str]:
    """Los doce meses de un ejercicio: de enero a diciembre, de julio a junio o desde el mes que sea."""
    validar(desde)
    return [sumar(desde, i) for i in range(12)]


def termino(periodo: str) -> bool:
    """Un mes que no terminó todavía no puede tener declaración."""
    return periodo < date.today().strftime("%Y-%m")


def con_barra(periodo: str) -> str:
    """Como lo escribe ARCA: 2025-07 → 07/2025."""
    return f"{periodo[5:]}/{periodo[:4]}"
