"""Entrar a ARCA con clave fiscal y abrir un servicio del portal."""

from __future__ import annotations

import re
import time

from playwright.sync_api import Error, Page

from .comun import ESPERA_PERSONA_S, FalloBot, Pedido, esperar_red, ir, mostrar_ventana

INGRESO = "https://auth.afip.gob.ar/contribuyente_/login.xhtml"
ESPERA_INGRESO_S = 60
_ERROR_INGRESO = re.compile(
    r"incorrect|inv[aá]lid|no existe|no es v[aá]lid|bloquead|inhabilitad|vencid|no se pudo|error|intent[aeá]", re.I)
_PIDE_PERSONA = re.compile(
    r"robot|captcha|verific[aá]|c[oó]digo de|segundo factor|token|cambi(?:ar|o) (?:tu|de|la) (?:clave|contrase)|"
    r"nueva clave|modificar clave|t[eé]rminos y condiciones|datos de contacto", re.I)
# Lo que se ve en la pantalla de ingreso. Nunca lee el valor de un campo: ahí está la clave.
_PANTALLA = r"""() => {
  const visible = (e) => !!e.getClientRects().length;
  const limpio = (t) => (t || '').replace(/\s+/g, ' ').trim();
  return {
    avisos: [...document.querySelectorAll('[role=alert], .alert, [class*=error], [class*=mensaje], [id*=msg i], .text-danger')]
      .filter(visible).map((e) => limpio(e.innerText)).filter((t) => t && t.length < 300),
    captcha: [...document.querySelectorAll('iframe, img')].some((e) => visible(e) && /captcha|challenges\.cloudflare/i.test(e.src + e.id)),
    texto: limpio(document.body && document.body.innerText).slice(0, 600),
    ingreso: location.host.startsWith('auth.'),
  };
}"""


def _esperar(page: Page, pedido: Pedido, selector: str) -> None:
    """Espera la próxima pantalla del ingreso y, si no llega, dice qué mostraba ARCA."""
    inicio, avisado = time.monotonic(), False
    while True:
        pedido.seguir()
        try:
            page.locator(selector).first.wait_for(timeout=2000)
            return
        except Error:
            if page.is_closed():
                raise
        try:
            pantalla = page.evaluate(_PANTALLA)
        except Error:  # Justo está cambiando de página.
            if page.is_closed():
                raise
            continue
        malo = next((a for a in pantalla["avisos"] if _ERROR_INGRESO.search(a)), None)
        pide = pantalla["captcha"] or bool(_PIDE_PERSONA.search(pantalla["texto"]))
        if malo and pantalla["ingreso"] and not pide:
            raise FalloBot(f"ARCA no dejó entrar: «{malo}». Revisá el usuario y la clave fiscal.")
        if pide and not avisado:
            avisado = True
            que = "un captcha" if pantalla["captcha"] else "un paso extra"
            mostrar_ventana(page, pedido)
            pedido.paso(f"ARCA pide {que}: completalo en la ventana de Chrome, sin cerrarla. El bot espera 5 minutos y sigue solo")
        if time.monotonic() - inicio > (ESPERA_PERSONA_S if pide else ESPERA_INGRESO_S):
            raise FalloBot(f"No se pudo entrar a ARCA. La pantalla decía: «{pantalla['texto'][:200]}».")


def entrar(page: Page, pedido: Pedido) -> None:
    pedido.paso("Entrando a ARCA")
    ir(page, pedido, INGRESO)
    # El campo es numérico: con los guiones del CUIT, Chrome no deja escribir.
    page.fill("id=F1:username", re.sub(r"\D", "", pedido.usuario))
    page.click("id=F1:btnSiguiente")
    _esperar(page, pedido, "id=F1:password")
    page.fill("id=F1:password", pedido.clave)
    page.click("id=F1:btnIngresar")
    _esperar(page, pedido, "#buscadorInput")
    page.wait_for_timeout(1000)


def servicio(page: Page, nombre: str) -> Page:
    """Abre un servicio desde el buscador del portal, en otra pestaña."""
    buscador = page.locator("#buscadorInput")
    buscador.click()
    buscador.fill("")
    page.keyboard.type(nombre, delay=50)
    page.wait_for_timeout(1500)
    page.keyboard.press("ArrowDown")
    page.wait_for_timeout(300)
    with page.context.expect_page() as nueva:
        page.keyboard.press("Enter")
    esperar_red(nueva.value)
    return nueva.value
