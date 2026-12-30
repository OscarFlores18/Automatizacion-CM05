import io
import time
import zipfile

import pytest
from app import almacen, descargas
from app.bots import portal_iva
from app.bots.comun import FalloBot
from app.main import app
from app.periodos import ejercicio
from fastapi.testclient import TestClient
from portal_falso import CUIT, formulario

api = TestClient(app)
FILA = {"presentada": "2025-08-18", "formulario": "2051", "presentaciones": 1, "copia": False, "avisos": [], "cifras": [["Total", "$ 1,00"]]}


@pytest.fixture
def cliente():
    return api.post("/api/clientes", json={"nombre": " Prueba  SRL ", "cuit": "30-71234567-1"}).json()


def bajar(id_, **datos):
    r = api.post(f"/api/clientes/{id_}/bajar", json={"desde": "2025-07", "solo": ejercicio("2025-07"), **datos})
    for _ in range(100):
        if not descargas.estado()["activa"]:
            break
        time.sleep(0.02)
    return r


def con_clave(id_):
    assert api.put(f"/api/clientes/{id_}/clave", json={"usuario": "20-11111111-2", "clave": "secreta"}).status_code == 204


def test_el_ejercicio_siempre_tiene_doce_meses():
    assert ejercicio("2025-07")[0] == "2025-07" and ejercicio("2025-07")[-1] == "2026-06" and len(ejercicio("2025-07")) == 12
    assert ejercicio("2025-01")[-1] == "2025-12"


def test_cliente_y_clave(cliente, aislado):
    assert cliente["nombre"] == "Prueba SRL" and cliente["cuit"] == CUIT and not cliente["clave"]["cargada"]
    assert "Falta cargar" in bajar(cliente["id"]).json()["detail"]
    con_clave(cliente["id"])
    r = api.get("/api/clientes")
    assert r.json()[0]["clave"] == {"usuario": "20111111112", "cargada": True} and "secreta" not in r.text
    assert not any("secreta" in f.read_text(encoding="utf-8") for f in almacen.DATOS.rglob("*.json"))
    assert api.post("/api/clientes", json={"nombre": "Otra", "cuit": CUIT}).json()["detail"] == "Ya hay un cliente con ese CUIT."
    assert "no es válido" in api.post("/api/clientes", json={"nombre": "Otra", "cuit": "30712345672"}).json()["detail"]
    assert api.delete(f"/api/clientes/{cliente['id']}").status_code == 204 and not aislado


def test_descarga_vista_y_zip(cliente, monkeypatch):
    id_ = cliente["id"]
    con_clave(id_)
    vistas = []

    def bot(p):
        for m in p.meses:
            vistas.append((m, p.ya_esta(m, FILA)))
            if m == "2025-09":
                p.falta(m)
            elif m == "2025-10":
                p.problemas.append("10/2025: falló")
                p.marcar(m, "error")
            elif not vistas[-1][1]:
                p.guardar(m, formulario(CUIT, m), FILA)

    monkeypatch.setattr(portal_iva, "bajar", bot)
    assert bajar(id_).status_code == 200
    fin = descargas.estado()
    assert fin["fin"] == "parcial" and fin["meses"]["2025-09"] == "no_presentada" and fin["meses"]["2025-10"] == "error"
    meses = api.get(f"/api/clientes/{id_}/declaraciones?desde=2025-07").json()
    assert [m["estado"] for m in meses[:4]] == ["bajada", "bajada", "no_presentada", "sin_bajar"]
    # El mismo mes sirve para el año calendario.
    assert [m["estado"] for m in api.get(f"/api/clientes/{id_}/declaraciones?desde=2025-01").json()].count("bajada") == 4
    pdf = api.get(f"/api/clientes/{id_}/declaraciones/2025-07/pdf")
    assert pdf.content.startswith(b"%PDF-") and pdf.headers["content-disposition"].startswith("inline")
    assert api.get(f"/api/clientes/{id_}/declaraciones/2025-10/pdf").status_code == 404
    nombres = zipfile.ZipFile(io.BytesIO(api.get(f"/api/clientes/{id_}/zip?desde=2025-07").content)).namelist()
    assert nombres[0] == "2025-07 - DDJJ IVA - Prueba SRL.pdf" and len(nombres) == 10
    # Otra vez: lo que ya está no se baja de nuevo, salvo que se pida ese mes.
    vistas.clear()
    bajar(id_)
    assert dict(vistas)["2025-07"] is True
    vistas.clear()
    bajar(id_, solo=["2025-07"])
    assert vistas == [("2025-07", True)]
    vistas.clear()
    bajar(id_, solo=["2025-07"], de_nuevo=True)
    assert vistas == [("2025-07", False)]


def test_una_rectificativa_se_baja_de_nuevo(cliente, monkeypatch):
    id_ = cliente["id"]
    con_clave(id_)
    almacen.guardar_declaracion(id_, "2025-07", b"%PDF-", FILA)
    vistas = []
    monkeypatch.setattr(portal_iva, "bajar", lambda p: vistas.append(p.ya_esta("2025-07", {**FILA, "presentada": "2025-09-01", "presentaciones": 2})))
    bajar(id_)
    assert vistas == [False]


def test_si_el_bot_falla_lo_dice_sin_mostrar_nada_tecnico(cliente, monkeypatch):
    con_clave(cliente["id"])

    def romper(error):
        def bot(p):
            raise error
        monkeypatch.setattr(portal_iva, "bajar", bot)
        bajar(cliente["id"])
        return descargas.estado()

    assert romper(FalloBot("ARCA no dejó entrar."))["problemas"] == ["ARCA no dejó entrar."]
    fin = romper(RuntimeError("secreta"))
    assert fin["fin"] == "error" and "secreta" not in str(fin) and set(fin["meses"].values()) == {"error"}


def test_solo_atiende_a_esta_pc():
    assert api.get("/api/clientes", headers={"origin": "https://otra.com"}).status_code == 403
    assert api.get("/api/clientes", headers={"host": "otra.com"}).status_code == 400
    assert api.get("/api/clientes/../x/declaraciones?desde=2025-07").status_code == 404


def test_datos_mal_escritos(cliente):
    con_clave(cliente["id"])
    assert bajar(cliente["id"], solo=[]).status_code == 400
    assert api.get(f"/api/clientes/{cliente['id']}/declaraciones?desde=2025-13").status_code == 400
    assert api.post("/api/clientes", json={"nombre": "", "cuit": CUIT}).json()["detail"] == "Falta el nombre del cliente."
