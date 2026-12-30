"""Portal IVA: las declaraciones juradas mensuales presentadas, una por mes.

Recorrido: Portal IVA → elegir la empresa → Consultar → Declaración Jurada de IVA → Consultar.
Ahí está la lista de presentadas, con un botón para descargar el formulario en cada renglón. Según el caso, ARCA
baja un archivo, abre otra pestaña o muestra el formulario en pantalla: se contemplan los tres.

Solo consulta. Los únicos botones que se tocan son los de consultar, pasar de hoja y descargar.
"""

from __future__ import annotations

import base64
import re
import time
from datetime import datetime

import pypdfium2
from playwright.sync_api import Download, Error, Locator, Page

from ..periodos import con_barra
from .arca import entrar, servicio
from .comun import Cancelado, FalloBot, Pedido, PidePersona, esperar_alguno, explicar, navegador, ventana_cerrada

ESPERA_PDF_S = 20
MAX_HOJAS = 40
# Solo los meses más nuevos traen el nombre «Descargar formulario»; en los viejos el botón se reconoce por el ícono,
# que es el mismo. Los que rectifican, presentan o pagan quedan afuera siempre.
_ELEGIR_BOTON = r"""(fila) => {
  const datos = (b) => [b, ...b.querySelectorAll('*')].flatMap((e) => [...e.attributes].filter((a) => a.name !== 'style').map((a) => a.value)).join(' ') + ' ' + b.innerText;
  const nombre = (b) => /descargar\s+(el\s+)?formulario/i.test(datos(b));
  const prohibido = (b) => /rectific|\bpresentar|\bpag(o|ar)|\bvep\b|elimin|borrar|anular|usd|dollar|money/i.test(datos(b));
  const visible = (b) => !!b.getClientRects().length;
  const icono = (b) => [...b.querySelectorAll('*')].map((e) => `${e.tagName}.${e.getAttribute('class') || ''}.${e.getAttribute('d') || e.getAttribute('href') || e.getAttribute('src') || ''}`).join('|');
  const todos = [...fila.querySelectorAll('button, a')], sirven = todos.filter((b) => visible(b) && !prohibido(b));
  const solo = (lista) => lista.length === 1 ? todos.indexOf(lista[0]) : -1;
  const modelo = [...document.querySelectorAll('tr button, tr a')].find((b) => nombre(b) && !prohibido(b) && icono(b));
  // El renglón con nombre puede estar en otra hoja de la lista: se recuerda el ícono.
  const buscado = window.__cm05Icono = modelo ? icono(modelo) : window.__cm05Icono || '';
  const pruebas = [['nombre', sirven.filter(nombre)], ['ícono', buscado ? sirven.filter((b) => icono(b) === buscado) : []],
                   ['pdf', sirven.filter((b) => /pdf/i.test(datos(b)))]];
  for (const [como, lista] of pruebas) if (solo(lista) >= 0) return { i: solo(lista), como, html: '' };
  return { i: -1, como: '', html: fila.outerHTML.replace(/\s+/g, ' ').slice(0, 5000) + '\nMODELO ' + (modelo ? modelo.outerHTML : 'ninguno') };
}"""
_TOTALES = ".panel-totals-item"
_LISTA = re.compile(r"#/declaraciones\.anteriores")
_FILAS = r"""() => [...document.querySelectorAll('tr')].map((f) => [...f.cells].map((c) => c.innerText.replace(/\s+/g, ' ').trim()))"""
_PARES = r"""() => [...document.querySelectorAll('.panel-totals-item')].map((e) => [...e.querySelectorAll('p')].map((p) => p.innerText.replace(/\s+/g, ' ').trim()))"""
_BLOB = """async (url) => {
  const datos = new Uint8Array(await (await fetch(url)).arrayBuffer());
  let texto = '';
  for (let i = 0; i < datos.length; i += 32768) texto += String.fromCharCode(...datos.subarray(i, i + 32768));
  return btoa(texto);
}"""


# --- Lo que se lee de la lista -----------------------------------------------------------


def _momento(texto: str) -> datetime | None:
    m = re.search(r"(\d\d)/(\d\d)/(\d{4})(?:\D+(\d\d):(\d\d)(?::(\d\d))?)?", texto)
    try:
        return datetime(int(m[3]), int(m[2]), int(m[1]), *(int(x or 0) for x in m.groups()[3:])) if m else None
    except ValueError:
        return None


def es_presentacion(fila: list[str]) -> bool:
    """Los renglones de la lista: el segundo dato es el mes, el tercero el formulario y el quinto la fecha."""
    return len(fila) >= 5 and bool(re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", fila[1]))


def elegir(filas: list[list[str]], periodo: str) -> dict | None:
    """La declaración vigente de un mes. Si hay rectificativas, vale la última."""
    suyas = [f for f in filas if f[1] == con_barra(periodo)]
    if not suyas:
        return None
    fechas = [_momento(f[4]) or datetime.min for f in suyas]
    ultima = max(fechas)
    fila = suyas[fechas.index(ultima)]
    avisos = []
    if ultima == datetime.min:
        avisos.append("ARCA no mostró la fecha de presentación como siempre.")
    if fechas.count(ultima) > 1:
        avisos.append("Hay más de una presentación con la misma fecha: revisá en ARCA que esta sea la última.")
    return {"fila": fila, "presentada": ultima.date().isoformat() if ultima != datetime.min else "", "formulario": fila[2],
            "presentaciones": len(suyas), "avisos": avisos}


# --- El PDF ------------------------------------------------------------------------------


def es_pdf(datos: bytes) -> bool:
    return datos[:1024].lstrip().startswith(b"%PDF-")


def comprobar_pdf(datos: bytes, cuit: str, periodo: str) -> list[str]:
    """Que el PDF sea de este cliente. El mes, si no se encuentra escrito, se avisa."""
    try:
        documento = pypdfium2.PdfDocument(datos)
        try:
            texto = " ".join(documento[i].get_textpage().get_text_range() for i in range(len(documento)))
        finally:
            documento.close()
    except pypdfium2.PdfiumError:
        raise FalloBot("ARCA bajó un PDF dañado.") from None
    if len(texto.strip()) < 50:
        return ["El PDF no trae texto: no se pudo comprobar solo que sea de este cliente y este mes."]
    if cuit not in re.sub(r"[-\s.]", "", texto):
        raise FalloBot("El PDF que bajó ARCA no tiene el CUIT del cliente: no se guardó.")
    if re.search(r"acuse\s+de\s+(recibo|presentaci)", texto, re.I):
        return ["Parece ser el acuse de presentación y no el formulario: revisalo."]
    if not _menciona(texto, periodo):
        return ["No se encontró el mes escrito en el PDF: fijate que sea el correcto."]
    return []


def _menciona(texto: str, periodo: str) -> bool:
    anio, mes = periodo.split("-")
    return bool(re.search(rf"(?<!\d){anio}[-/ ]?{mes}(?!\d)|(?<![\d/]){mes}\s*[-/]\s*{anio}(?!\d)", texto))


# --- La página ---------------------------------------------------------------------------


def _primera(hoja: Page) -> Locator:
    """El primer renglón de la lista: cuando se ve, la lista ya cargó."""
    return hoja.locator("tr").filter(has_text=re.compile(r"(0[1-9]|1[0-2])/\d{4}")).filter(has=hoja.locator("button, a")).first


def _boton(hoja: Page, texto: str) -> Locator:
    return hoja.locator("button").filter(has_text=re.compile(rf"^\s*{texto}\s*$", re.I))


def _representando(hoja: Page) -> str:
    texto = hoja.evaluate("() => document.body.innerText")
    hallado = re.search(r"REPRESENTANDO A:.*?CUIT\s*([\d-]{11,13})", texto, re.S | re.I)
    return re.sub(r"\D", "", hallado[1]) if hallado else ""


def _abrir_lista(page: Page, pedido: Pedido) -> Page:
    pedido.paso("Abriendo Portal IVA")
    hoja = servicio(page, "Portal IVA")
    cambiar, consultar = hoja.locator('a[href="#/changeRelation"]').first, _boton(hoja, "consultar")
    if esperar_alguno(hoja, pedido, consultar.first) is None:
        raise FalloBot("Portal IVA no terminó de abrir. Puede estar lento: probá de nuevo.")
    hoja.wait_for_timeout(1500)
    if _representando(hoja) != pedido.cuit:
        pedido.paso("Eligiendo la empresa en Portal IVA")
        cambiar.click()
        guiones = f"{pedido.cuit[:2]}-{pedido.cuit[2:10]}-{pedido.cuit[10:]}"
        empresa = hoja.locator("a.panel").filter(has_text=guiones).first
        if esperar_alguno(hoja, pedido, empresa, segundos=20) is None:
            raise FalloBot(f"El usuario de ARCA no tiene al CUIT {guiones} en Portal IVA. Revisá que tenga delegado el servicio.")
        empresa.click()
        esperar_alguno(hoja, pedido, consultar.first)
        hoja.wait_for_timeout(1500)
        if _representando(hoja) != pedido.cuit:
            raise FalloBot("Portal IVA no cambió a la empresa del cliente: no se bajó nada.")
    pedido.paso("Buscando las declaraciones presentadas")
    consultar.first.click()
    # Primero está Libro IVA y después Declaración Jurada de IVA.
    hoja.wait_for_url(re.compile(r"#/anteriores"), timeout=30000)
    consultar.nth(1).wait_for(timeout=30000)
    consultar.nth(1).click()
    hoja.wait_for_url(_LISTA, timeout=30000)
    if esperar_alguno(hoja, pedido, _primera(hoja)) is None:
        raise FalloBot("Portal IVA no mostró declaraciones de IVA presentadas.")
    hoja.wait_for_timeout(1000)
    return hoja


def _pasar(hoja: Page, pedido: Pedido, texto: str) -> bool:
    """Pasa de hoja en la lista. False si no hay más o si no cambió nada."""
    botones = hoja.locator("a, button").filter(has_text=re.compile(rf"^\s*(?:{texto})\s*$", re.I))
    for i in range(botones.count()):
        b = botones.nth(i)
        if b.is_visible() and not b.evaluate("e => !!e.disabled || !!e.closest('.disabled, [aria-disabled=true]')"):
            antes = hoja.evaluate(_FILAS)
            _tocar(b, pedido)
            for _ in range(20):
                hoja.wait_for_timeout(250)
                ahora = hoja.evaluate(_FILAS)
                if ahora != antes and any(map(es_presentacion, ahora)):
                    return True
            return False
    return False


_SIGUIENTE, _ANTERIOR = "siguiente|próxima|›|>|»", "anterior|previa|‹|<|«"


def _leer_lista(hoja: Page, pedido: Pedido) -> list[list[str]]:
    filas: list[list[str]] = []
    for _ in range(MAX_HOJAS):
        pedido.seguir()
        filas += [f for f in hoja.evaluate(_FILAS) if es_presentacion(f)]
        if _primera(hoja).count():
            _primera(hoja).evaluate(_ELEGIR_BOTON)  # Para que recuerde el ícono: acá no se toca nada.
        if not _pasar(hoja, pedido, _SIGUIENTE):
            return filas
    return filas


def _ubicar(hoja: Page, pedido: Pedido, fila: list[str]) -> Locator:
    """El renglón de una declaración, esté en la hoja de la lista que esté."""
    for sentido in (_ANTERIOR, _SIGUIENTE):
        for _ in range(MAX_HOJAS):
            pedido.seguir()
            filas = hoja.evaluate(_FILAS)
            if fila in filas:
                return hoja.locator("tr").nth(filas.index(fila))
            if not _pasar(hoja, pedido, sentido):
                break
    raise FalloBot("ARCA dejó de mostrar esa declaración en la lista. Probá de nuevo.")


def _volver(hoja: Page, pedido: Pedido) -> None:
    if _LISTA.search(hoja.url) and _primera(hoja).is_visible():
        return
    hoja.go_back()
    if esperar_alguno(hoja, pedido, _primera(hoja), segundos=20) is None or not _LISTA.search(hoja.url):
        raise FalloBot("ARCA no volvió a la lista de declaraciones.")
    hoja.wait_for_timeout(500)


class _Oido:
    """Escucha si, después de un clic, ARCA baja un archivo o abre una pestaña."""

    def __init__(self, hoja: Page):
        self.hoja, self.archivos, self.pestanas = hoja, [], []

    def __enter__(self) -> "_Oido":
        self.hoja.on("download", self._archivo)
        self.hoja.context.on("page", self._pestana)
        return self

    def __exit__(self, *_) -> None:
        self.hoja.remove_listener("download", self._archivo)
        self.hoja.context.remove_listener("page", self._pestana)
        for p in self.pestanas:
            if not p.is_closed():
                p.close()

    def _archivo(self, d: Download) -> None:
        self.archivos.append(d)

    def _pestana(self, p: Page) -> None:
        self.pestanas.append(p)
        p.on("download", self._archivo)

    def pdf(self) -> bytes | None:
        """El PDF si ya llegó."""
        for d in list(self.archivos):
            self.archivos.remove(d)
            with open(d.path(), "rb") as f:
                datos = f.read()
            if es_pdf(datos):
                return datos
        for p in self.pestanas:
            if p.is_closed() or p.url in ("", "about:blank"):
                continue
            try:
                if p.url.startswith("blob:"):
                    datos = base64.b64decode(self.hoja.evaluate(_BLOB, p.url))
                else:
                    datos = self.hoja.context.request.get(p.url, timeout=20000).body()
            except Error:
                continue
            if es_pdf(datos):
                return datos
        return None


# Qué hay arriba del botón y qué botones tiene el renglón: sirve para saber qué cambió ARCA si vuelve a fallar.
_QUE_LO_TAPA = r"""(b) => {
  const c = b.getBoundingClientRect(), e = document.elementFromPoint(c.x + c.width / 2, c.y + c.height / 2);
  const ver = (x) => x ? `<${x.tagName.toLowerCase()} id="${x.id}" class="${x.getAttribute('class') || ''}">` : 'nada';
  const velos = []; for (let x = b; x; x = x.parentElement) if (getComputedStyle(x).opacity < 1) velos.push(ver(x));
  return `arriba: ${b.contains(e) ? 'el botón' : ver(e)}; transparentes: ${velos.join(' ') || 'ninguno'}; apagado: ${!!b.disabled}; ` +
    `botones: ${[...(b.closest('tr') || b).querySelectorAll('button')].map((x) => x.title || x.innerText.trim()).join(' | ')}`;
}"""
ESPERA_CLIC_MS = 10000


def _tocar(boton: Locator, pedido: Pedido) -> None:
    """Portal IVA a veces deja un velo de «cargando» sobre la lista, y con él un clic común no llega nunca al botón."""
    try:
        boton.click(timeout=ESPERA_CLIC_MS)
        return
    except Error as e:
        if ventana_cerrada(e):
            raise
        pedido.seguir()
        pedido.anotar(f"El clic no llegó. {boton.evaluate(_QUE_LO_TAPA)}\n{str(e)[:1500]}")
    # Solo se usa con el botón del formulario y para pasar de hoja: se lo acciona directo, sin pasar por lo que tenga arriba.
    boton.dispatch_event("click")


def _comprobar_pantalla(hoja: Page, pedido: Pedido, periodo: str) -> None:
    texto = hoja.evaluate("() => document.body.innerText")
    if not _menciona(texto, periodo) or _representando(hoja) != pedido.cuit:
        raise FalloBot("ARCA abrió otra declaración: no se guardó.")


def _pdf_de_la_pantalla(hoja: Page, pedido: Pedido) -> bytes | None:
    """El botón que da el PDF desde el formulario abierto, si lo tiene."""
    botones = hoja.locator("button:visible, a:visible").evaluate_all(
        "els => els.map((e, i) => [i, `${e.innerText} ${e.title} ${e.getAttribute('aria-label') || ''}`.replace(/\\s+/g, ' ').trim()])")
    for patron in (r"\bpdf\b", r"^\s*descargar", r"^\s*imprimir"):
        for i, texto in botones:
            if len(texto) > 60 or not re.search(patron, texto, re.I) or re.search(r"present|envi|confirm|libro", texto, re.I):
                continue
            with _Oido(hoja) as oido:
                hoja.locator("button:visible, a:visible").nth(i).click()
                limite = time.monotonic() + ESPERA_PDF_S
                while time.monotonic() < limite:
                    pedido.seguir()
                    hoja.wait_for_timeout(500)
                    if datos := oido.pdf():
                        return datos
            return None  # Uno solo: si no dio un PDF, se copia la pantalla.
    return None


def _copiar_pantalla(hoja: Page) -> bytes:
    hoja.emulate_media(media="screen")
    try:
        return hoja.pdf(format="A4", scale=0.6, print_background=True, margin={k: "10mm" for k in ("top", "bottom", "left", "right")})
    finally:
        hoja.emulate_media(media="null")


def _bajar_una(hoja: Page, pedido: Pedido, periodo: str, dato: dict) -> None:
    renglon = _ubicar(hoja, pedido, dato["fila"])
    elegido = renglon.evaluate(_ELEGIR_BOTON)
    if elegido["i"] < 0:
        pedido.anotar(f"{periodo}: no se reconoció el botón del formulario\n{elegido['html']}")
        raise FalloBot("No se reconoció el botón para descargar el formulario: no se tocó nada. Quedó anotado para corregirlo.")
    boton = renglon.locator("button, a").nth(elegido["i"])
    cifras: list[list[str]] = []
    copia = False
    with _Oido(hoja) as oido:
        _tocar(boton, pedido)
        datos, limite = None, time.monotonic() + 60
        while time.monotonic() < limite:
            pedido.seguir()
            hoja.wait_for_timeout(500)
            if (datos := oido.pdf()) or hoja.locator(_TOTALES).first.is_visible():
                break
        else:
            pedido.anotar(f"{periodo}: no pasó nada tras el clic (reconocido por {elegido['como']}): {boton.evaluate('b => b.outerHTML') if boton.count() else 'el renglón ya no está'}; {hoja.url.split('?')[0]}")
            raise FalloBot("ARCA no terminó de mostrar la declaración.")
    if hoja.locator(_TOTALES).first.is_visible():
        hoja.wait_for_timeout(1500)
        _comprobar_pantalla(hoja, pedido, periodo)
        cifras = [p for p in hoja.evaluate(_PARES) if len(p) == 2 and p[0] and re.search(r"\d", p[1])]
        if not datos and not pedido.sin_pdf:
            datos = _pdf_de_la_pantalla(hoja, pedido)
            pedido.sin_pdf = datos is None
        if not datos:
            if not hoja.locator(_TOTALES).first.is_visible():
                raise FalloBot("ARCA cerró la declaración antes de poder guardarla. Probá de nuevo.")
            _comprobar_pantalla(hoja, pedido, periodo)
            datos, copia = _copiar_pantalla(hoja), True
    avisos = dato["avisos"] + ([] if copia else comprobar_pdf(datos, pedido.cuit, periodo))
    pedido.guardar(periodo, datos, {"presentada": dato["presentada"], "formulario": dato["formulario"], "presentaciones": dato["presentaciones"],
                                    "copia": copia, "avisos": avisos, "cifras": cifras})


def bajar(pedido: Pedido) -> None:
    with navegador(pedido) as page:
        entrar(page, pedido)
        hoja = _abrir_lista(page, pedido)
        filas = _leer_lista(hoja, pedido)
        if not filas:
            raise FalloBot("No se pudo leer la lista de declaraciones de Portal IVA: ARCA pudo haberla cambiado.")
        seguidas = 0
        for periodo in pedido.meses:
            pedido.seguir()
            mes, dato = con_barra(periodo), elegir(filas, periodo)
            if not dato:
                pedido.falta(periodo)
                pedido.avisar(f"{mes}: no figura presentada")
                continue
            if pedido.ya_esta(periodo, dato):
                pedido.marcar(periodo, "ok")
                pedido.avisar(f"{mes}: ya estaba bajada")
                continue
            pedido.marcar(periodo, "procesando")
            pedido.paso(f"Bajando la declaración de {mes}")
            try:
                _volver(hoja, pedido)
                _bajar_una(hoja, pedido, periodo, dato)
                seguidas = 0
            except (Cancelado, PidePersona):
                raise
            except Exception as e:
                if ventana_cerrada(e):
                    raise
                # Un mes que falla no frena a los demás.
                pedido.fotografiar(hoja)
                pedido.problemas.append(f"{mes}: {explicar(e, pedido.ultimo_paso)}")
                pedido.marcar(periodo, "error")
                pedido.anotar(f"{mes}: {type(e).__name__} en {hoja.url.split('?')[0]}\n{str(e)[:1500]}")
                seguidas += 1
                if seguidas == 3:
                    raise FalloBot("Fallaron tres meses seguidos: se cortó para no insistir. Los demás quedaron sin bajar.") from e
                pedido.avisar(f"{mes}: falló, se sigue con los demás")
