"""El bot de punta a punta contra el ARCA de mentira. Abre el Chrome de la PC, oculto."""

from functools import partial

import pytest
from app.bots import portal_iva
from app.bots.comun import Cancelado, FalloBot, Pedido
from portal_falso import CUIT, OTRO, navegador_falso


def correr(monkeypatch, meses, clave="buena", ya=(), anotar=lambda t: None, **portal):
    monkeypatch.setattr(portal_iva, "navegador", partial(navegador_falso, **portal))
    r = {"bajadas": {}, "faltan": [], "avisos": []}
    r["pedido"] = p = Pedido(cuit=CUIT, meses=meses, usuario="20-11111111-2", clave=clave, anotar=anotar, avisar=r["avisos"].append, falta=r["faltan"].append,
                             guardar=lambda m, pdf, d: r["bajadas"].__setitem__(m, (pdf, d)), ya_esta=lambda m, d: m in ya)
    portal_iva.bajar(p)
    return r


def test_baja_el_archivo_en_las_dos_hojas_de_la_lista(monkeypatch):
    # Septiembre tiene una rectificativa y está en la primera hoja; julio, en la última; junio no se presentó.
    r = correr(monkeypatch, ["2025-07", "2025-09", "2026-05", "2026-06"], ya=["2026-05"])
    assert not r["pedido"].problemas
    assert list(r["bajadas"]) == ["2025-07", "2025-09"] and r["faltan"] == ["2026-06"]
    pdf, d = r["bajadas"]["2025-09"]
    assert b"Secuencia 1" in pdf
    assert (d["presentada"], d["presentaciones"], d["copia"], d["avisos"]) == ("2026-01-20", 2, False, [])


@pytest.mark.parametrize("modo, copia", [("pestana", False), ("pantalla_pdf", False), ("pantalla", True)])
def test_las_otras_formas_de_mostrar_el_formulario(monkeypatch, modo, copia):
    r = correr(monkeypatch, ["2025-08", "2026-04"], modo=modo, icono="file-pdf-o" if copia else "otro")
    assert not r["pedido"].problemas
    assert list(r["bajadas"]) == ["2025-08", "2026-04"]
    for pdf, d in r["bajadas"].values():
        assert pdf.startswith(b"%PDF-") and d["copia"] is copia
        if modo != "pestana":
            assert d["cifras"][0][0] == "Total del Débito Fiscal"


def test_un_pdf_de_otro_cuit_no_se_guarda(monkeypatch):
    r = correr(monkeypatch, ["2025-08"], cuit_pdf=OTRO)
    assert not r["bajadas"] and "no tiene el CUIT" in r["pedido"].problemas[0]


def test_un_velo_de_cargando_arriba_de_la_lista_no_lo_frena(monkeypatch):
    monkeypatch.setattr(portal_iva, "ESPERA_CLIC_MS", 1500)
    notas = []
    r = correr(monkeypatch, ["2025-12", "2026-01"], velo=True, anotar=notas.append)
    assert not r["pedido"].problemas and list(r["bajadas"]) == ["2025-12", "2026-01"]
    assert 'class="cargando"' in notas[0] and any("Rectificar" in n for n in notas)


def test_si_no_reconoce_el_boton_no_toca_nada_y_lo_anota(monkeypatch):
    notas = []
    # Solo hay meses viejos, sin nombre en los botones ni un ícono conocido.
    r = correr(monkeypatch, ["2025-10"], icono="rara", filas=[["DJ", "10/2025", "2051", "0", "14/11/2025"]], anotar=notas.append)
    assert "no se tocó nada" in r["pedido"].problemas[0] and "fa-rara" in notas[0]


def test_corta_despues_de_tres_fallas_seguidas(monkeypatch):
    with pytest.raises(FalloBot, match="tres meses seguidos"):
        correr(monkeypatch, ["2025-07", "2025-08", "2025-10", "2025-11"], cuit_pdf=OTRO)


def test_clave_mala(monkeypatch):
    with pytest.raises(FalloBot, match="ARCA no dejó entrar: «Clave o usuario incorrecto»"):
        correr(monkeypatch, ["2025-08"], clave="mala")


def test_frenar(monkeypatch):
    monkeypatch.setattr(portal_iva, "navegador", navegador_falso)
    p = Pedido(cuit=CUIT, meses=["2025-08"], usuario="2", clave="x", guardar=None, falta=None, ya_esta=None)
    p.cancelar.set()
    with pytest.raises(Cancelado):
        portal_iva.bajar(p)
