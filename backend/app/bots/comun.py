"""El navegador, el avance y el botón «Frenar».

El bot solo entra, mira y descarga: no presenta, no envía ni paga nada.
Usa el Chrome instalado en la PC, oculto; si ARCA pide un captcha o un código,
se vuelve a abrir a la vista para que lo complete una persona.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from playwright.sync_api import BrowserContext, Error, Locator, Page, sync_playwright

ESPERA_PERSONA_S = 5 * 60
# Para ver trabajar siempre al bot: CM05_BOT_VISIBLE=1.
_VISIBLE = os.environ.get("CM05_BOT_VISIBLE") == "1"


class Cancelado(Exception):
    pass


class FalloBot(Exception):
    """Un problema con explicación: el mensaje va tal cual a la pantalla."""


class PidePersona(FalloBot):
    """ARCA pide algo que tiene que completar una persona y Chrome está oculto: se vuelve a correr a la vista."""


@dataclass
class Pedido:
    """Qué cliente y qué meses hay que bajar, y con qué cuenta."""

    cuit: str
    meses: list[str]  # AAAA-MM
    usuario: str
    clave: str = field(repr=False)
    # guardar(mes, pdf, datos), falta(mes) y ya_esta(mes, fila): los pone descargas.py.
    guardar: Callable[[str, bytes, dict], None] = field(repr=False)
    falta: Callable[[str], None] = field(repr=False)
    ya_esta: Callable[[str, dict], bool] = field(repr=False)
    marcar: Callable[[str, str], None] = field(default=lambda mes, estado: None, repr=False)
    visible: bool = False
    avisar: Callable[[str], None] = print
    # Lo técnico, para corregir el bot: va a un archivo de esta PC y nunca a la página.
    anotar: Callable[[str], None] = field(default=lambda texto: None, repr=False)
    cancelar: threading.Event = field(default_factory=threading.Event)
    problemas: list[str] = field(default_factory=list)
    # Ya se probó y la pantalla de ARCA no da un PDF: no se vuelve a probar en cada mes.
    sin_pdf: bool = False
    ultimo_paso: str = ""
    captura: bytes | None = None

    def seguir(self) -> None:
        """Frena ahí si se apretó «Frenar»."""
        if self.cancelar.is_set():
            raise Cancelado

    def paso(self, texto: str) -> None:
        self.seguir()
        self.ultimo_paso = texto
        self.avisar(texto)

    def fotografiar(self, page: Page) -> None:
        """La pantalla donde frenó. La clave se ve como puntos: ARCA la tapa."""
        try:
            self.captura = page.context.pages[-1].screenshot(type="jpeg", quality=60, timeout=5000)
        except Exception:
            pass


def ventana_cerrada(e: Exception) -> bool:
    return type(e).__name__ == "TargetClosedError" or "has been closed" in str(e)


def explicar(e: Exception, paso: str) -> str:
    """El error en castellano. Nunca el texto técnico: puede traer lo que se escribió en un campo."""
    if isinstance(e, FalloBot):
        return str(e.args[0])
    if ventana_cerrada(e):
        return "Se cerró la ventana de Chrome antes de terminar. Probá de nuevo y dejala abierta hasta que el bot la cierre."
    donde = f" en el paso «{paso}»" if paso else ""
    if type(e).__name__ == "TimeoutError":
        return f"ARCA no respondió{donde}: puede estar lenta o caída, pedir algo en pantalla o haber cambiado."
    if "net::ERR" in str(e):
        return f"No se pudo abrir ARCA{donde}: revisá la conexión a internet."
    if "Executable doesn't exist" in str(e) or "is not found at" in str(e):
        return "No se encontró Google Chrome en esta PC: instalalo y probá de nuevo."
    return f"ARCA no respondió como se esperaba{donde} ({type(e).__name__})."


def mostrar_ventana(page: Page, pedido: Pedido) -> None:
    """Hace falta que alguien complete algo: si Chrome está oculto, se corta para volver a abrirlo a la vista."""
    if not (pedido.visible or _VISIBLE):
        raise PidePersona("ARCA pide algo que tiene que completar una persona.")
    try:
        page.bring_to_front()
    except Exception:
        pass


def correr(pedido: Pedido, tarea: Callable[[Pedido], object]) -> None:
    """Corre el bot oculto; si ARCA pide una persona, lo corre de nuevo con Chrome a la vista."""
    try:
        tarea(pedido)
    except PidePersona:
        pedido.visible, pedido.captura = True, None
        pedido.paso("ARCA pide algo que tiene que completar una persona: se abre Chrome para que lo hagas")
        tarea(pedido)


def preparar(contexto: BrowserContext) -> None:
    # Si una página manda a imprimir, el cuadro de Windows dejaría trabado al bot.
    contexto.add_init_script("window.print = () => {}")


@contextmanager
def navegador(pedido: Pedido) -> Iterator[Page]:
    visible = pedido.visible or _VISIBLE
    with sync_playwright() as p:
        chrome = p.chromium.launch(
            headless=not visible, channel="chrome",
            args=["--start-maximized" if visible else "--window-size=1400,900", "--disable-extensions", "--password-store=basic"])
        # Oculto, Chrome se presenta como «HeadlessChrome»: se le pone el nombre de siempre.
        opciones = {"no_viewport": True} if visible else {
            "user_agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{chrome.version} Safari/537.36",
            "viewport": {"width": 1400, "height": 900}}
        try:
            contexto = chrome.new_context(**opciones, accept_downloads=True)
            preparar(contexto)
            try:
                yield contexto.new_page()
            except Cancelado:
                raise
            except Exception:
                if contexto.pages:
                    pedido.fotografiar(contexto.pages[-1])
                raise
        finally:
            chrome.close()


def ir(page: Page, pedido: Pedido, url: str) -> None:
    """Abre una dirección. ARCA a veces no contesta un momento: se vuelve a probar."""
    for intento in (1, 2, 3):
        pedido.seguir()
        try:
            page.goto(url, timeout=60000)
            return
        except Error as e:
            if ventana_cerrada(e) or intento == 3:
                raise
            pedido.avisar("ARCA no contestó: se prueba de nuevo")
            page.wait_for_timeout(3000)


def esperar_alguno(page: Page, pedido: Pedido, *opciones: Locator, segundos: int = 60) -> int | None:
    """Espera a que se vea alguno y dice cuál (None si ninguno)."""
    for _ in range(segundos * 2):
        pedido.seguir()
        for i, opcion in enumerate(opciones):
            if opcion.is_visible():
                return i
        page.wait_for_timeout(500)
    return None


def esperar_red(page: Page, ms: int = 15000) -> None:
    """Espera a que la página se calme; si nunca se calma, se sigue igual."""
    try:
        page.wait_for_load_state("networkidle", timeout=ms)
    except Exception:
        pass
