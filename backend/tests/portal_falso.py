"""Un ARCA de mentira: el ingreso, el buscador y Portal IVA, con la forma que tienen los de verdad.

Los datos son inventados. `modo` dice qué hace «Descargar formulario»:
archivo (baja el PDF), pestana (lo abre en otra), impresion (muestra el formulario), pantalla (lo muestra, pero al imprimir
sale incompleto) o pantalla_pdf (además tiene botón de PDF).
"""

from __future__ import annotations

import base64
import json
from contextlib import contextmanager

from playwright.sync_api import sync_playwright

from app.bots.comun import preparar

CUIT, OTRO = "30712345671", "20111111112"

INGRESO = """<body><div id=p><input id="F1:username" type=number><button id="F1:btnSiguiente" onclick="c()">Siguiente</button></div>
<script>function c(){p.innerHTML='<input id="F1:password" type=password><button id="F1:btnIngresar" onclick="e()">Ingresar</button><span id=msg></span>'}
function e(){ if(document.getElementById('F1:password').value==='mala'){msg.className='text-danger';msg.innerText='Clave o usuario incorrecto'} else location='https://portalcf.falso/'}</script>"""
PORTAL = """<body><input id=buscadorInput onkeydown="if(event.key==='Enter')window.open('https://portaliva.falso/')">"""
IVA = r"""<body style="font-family:Arial"><p id=quien></p><a href="#/changeRelation">Cambiar</a><main id=m></main><script>
const D=__DATOS__; let cuit=D.otro, hoja=0; const g=c=>c.slice(0,2)+'-'+c.slice(2,10)+'-'+c.slice(10);
const bin=b=>new Blob([Uint8Array.from(atob(b),c=>c.charCodeAt(0))],{type:'application/pdf'});
function ver(){ quien.innerText='REPRESENTANDO A: EMPRESA CUIT '+g(cuit); const h=location.hash||'#/';
 if(h==='#/changeRelation') m.innerHTML=[D.otro,D.cuit].map(c=>`<a class=panel href="#/" onclick="cuit='${c}'">Empresa ${g(c)}</a>`).join('<br>');
 else if(h==='#/anteriores') m.innerHTML='Libro IVA <button>Consultar</button> Declaracion <button onclick="location.hash=\'#/declaraciones.anteriores\'">Consultar</button>';
 else if(h==='#/declaraciones.anteriores') lista();
 else m.innerHTML='<button onclick="location.hash=\'#/anteriores\'">Consultar</button>';}
const PELIGRO="m.innerHTML='SE TOCO UN BOTON PROHIBIDO'";
// Como en ARCA: hasta mitad de 2025 no está «Descargar formulario»; en su lugar hay un acuse.
function botones(x,i){ const viejo=x[1].endsWith('2025')&&+x[1].slice(0,2)<=D.viejoHasta, b=(ico,t,f)=>`<button title="${t}" onclick="${f}"><i class="fa fa-${ico}"></i></button>`;
 return b('file','Descargar libro',PELIGRO)+b(D.ojo,'Ver',viejo&&D.ojoAnda?`abrir(${i})`:viejo?'':PELIGRO)+(viejo?b('file-pdf-o','Descargar acuse de recibo',D.ojoAnda?PELIGRO:`bajar(${i})`):b('file-pdf-o','Descargar formulario',`abrir(${i})`))+b('usd','Generar VEP',PELIGRO)+`<button onclick="${PELIGRO}">Rectificar</button>`;}
function velo(){ if(D.velo&&!document.querySelector('.cargando')) document.body.insertAdjacentHTML('beforeend','<div class=cargando style="position:fixed;inset:0;background:#fff8"></div>') }
function lista(){ velo(); const n=5, f=D.filas.slice(hoja*n,hoja*n+n);
 m.innerHTML='<table><tr><th>Tipo<th>Período<th>Form.<th>Sec.<th>Fecha<th></tr>'+f.map((x,i)=>`<tr><td>${x[0]}<td>${x[1]}<td>${x[2]}<td>${x[3]}<td>${x[4]}<td>${botones(x,hoja*n+i)}</tr>`).join('')+
 `</table><ul><li class="${hoja?'':'disabled'}"><a href="javascript:void(0)" onclick="if(hoja){hoja--;lista()}">Anterior</a></li><li class="${(hoja+1)*n<D.filas.length?'':'disabled'}"><a href="javascript:void(0)" onclick="hoja++;lista()">Siguiente</a></li></ul>`;}
function bajar(i){const a=document.createElement('a');a.href=URL.createObjectURL(bin(D.pdfs[i]));a.download='f2051.pdf';a.click()}
function abrir(i){ if(D.modo==='archivo') bajar(i); else if(D.modo==='pestana') window.open(URL.createObjectURL(bin(D.pdfs[i]))); else location='https://f2051.falso/#'+i;}
addEventListener('hashchange',ver); ver();</script>"""


# El formulario está en otro sitio. Volver a Portal IVA lo carga de nuevo, con el dueño de la clave.
F2051 = r"""<body style="font-family:Arial"><style>@media print{.no{display:none}}</style><p class=no>REPRESENTANDO A: EMPRESA [CUIT __GUIONES__]</p><main id=m></main><script>
const D=__DATOS__, i=+location.hash.slice(1), x=D.filas[i], [mm,aa]=x[1].split('/');
function bajar(){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([Uint8Array.from(atob(D.pdfs[i]),c=>c.charCodeAt(0))],{type:'application/pdf'}));a.download='f2051.pdf';a.click()}
m.innerHTML=`<h2>F.2051 Declaracion Jurada</h2><p>CUIT __GUIONES__</p><p>Período ${aa}${mm}</p>`+[['Total del débito fiscal del período','$ 1.00'+i+'.000,50'],['Total del crédito fiscal del período','$ 700.000,00']].map(p=>`<div class="panel-totals-item ${D.modo==='pantalla'?'no':''}"><p>${p[0]}</p><p>${p[1]}</p></div>`).join('')+
 '<button class=no onclick="history.back()">Volver</button>'+(D.modo==='pantalla_pdf'?'<button onclick="bajar()">Descargar PDF</button>':'');</script>"""


def pdf_de_prueba(texto: str) -> bytes:
    """Un PDF de una hoja, con ese texto."""
    dibujo = ("BT /F1 12 Tf 40 780 Td 18 TL " + " ".join(f"({r}) Tj T*" for r in texto.split("\n")) + " ET").encode("latin-1")
    partes = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
              b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
              b"<</Length %d>>stream\n%s\nendstream" % (len(dibujo), dibujo), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    salida, lugares = b"%PDF-1.4\n", []
    for i, p in enumerate(partes, 1):
        lugares.append(len(salida))
        salida += b"%d 0 obj%s endobj\n" % (i, p)
    inicio = len(salida)
    salida += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % x for x in lugares)
    return salida + b"trailer<</Size 6/Root 1 0 R>>startxref\n%d\n%%%%EOF" % inicio


def formulario(cuit: str, mes: str, extra: str = "") -> bytes:
    return pdf_de_prueba(f"F. 2051 - Declaracion Jurada de IVA (PRUEBA)\nCUIT {cuit[:2]}-{cuit[2:10]}-{cuit[10:]}\nPeriodo {mes}\n{extra}")


def presentadas() -> list[list[str]]:
    """De julio de 2025 a mayo de 2026, con una rectificativa en septiembre. Falta junio."""
    meses = [f"{(6 + i) % 12 + 1:02d}/{2025 + (6 + i) // 12}" for i in range(11)]
    filas = [["DJ", m, "2051", "0", f"18/{m}"] for m in meses]
    return [["DJ", "09/2025", "2051", "1", "20/01/2026 10:30"], *reversed(filas)]


@contextmanager
def navegador_falso(pedido, modo: str = "archivo", filas=None, cuit_pdf: str = CUIT, velo: bool = False, ojo: str = "eye", ojo_anda: bool = True, viejo_hasta: int = 9):
    filas = filas or presentadas()
    datos = {"cuit": CUIT, "otro": OTRO, "modo": modo, "velo": velo, "ojo": ojo, "ojoAnda": ojo_anda, "viejoHasta": viejo_hasta, "filas": filas,
             "pdfs": [base64.b64encode(formulario(cuit_pdf, f[1], f"Secuencia {f[3]}")).decode() for f in filas]}
    paginas = {"auth.afip.gob.ar": INGRESO, "portalcf.falso": PORTAL, "portaliva.falso": IVA.replace("__DATOS__", json.dumps(datos)),
               "f2051.falso": F2051.replace("__DATOS__", json.dumps(datos)).replace("__GUIONES__", f"{CUIT[:2]}-{CUIT[2:10]}-{CUIT[10:]}")}
    with sync_playwright() as p:
        chrome = p.chromium.launch(headless=not pedido.visible, channel="chrome")
        contexto = chrome.new_context(viewport={"width": 1400, "height": 900})
        preparar(contexto)

        def contestar(ruta):
            cuerpo = next((h for sitio, h in paginas.items() if f"//{sitio}/" in ruta.request.url), None)
            # Nada de lo que se prueba sale de esta PC.
            ruta.fulfill(body=cuerpo, content_type="text/html; charset=utf-8") if cuerpo else ruta.abort()

        contexto.route("**/*", contestar)
        try:
            yield contexto.new_page()
        except Exception:
            pedido.fotografiar(contexto.pages[-1])
            raise
        finally:
            chrome.close()
