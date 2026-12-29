import pytest
from app import almacen, credenciales


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    """Cada prueba con su carpeta de datos y sin tocar las credenciales de Windows."""
    monkeypatch.setattr(almacen, "DATOS", tmp_path)
    guardadas: dict = {}
    monkeypatch.setattr(credenciales.keyring, "set_password", lambda s, u, p: guardadas.__setitem__((s, u), p))
    monkeypatch.setattr(credenciales.keyring, "get_password", lambda s, u: guardadas.get((s, u)))
    monkeypatch.setattr(credenciales.keyring, "delete_password", lambda s, u: guardadas.pop((s, u), None))
    return guardadas
