# Automatización CM05

Baja de **ARCA (Portal IVA)** las declaraciones juradas de IVA de los doce meses de un ejercicio y las muestra
en una vista previa. Es el primer paso para armar el CM05.

- El ejercicio siempre tiene 12 meses: de enero a diciembre, de julio a junio o desde el mes que se elija.
- Cada declaración queda en PDF. Si hay rectificativas, se baja la última; si después se presenta otra, se baja de nuevo.
- El bot **solo consulta y descarga**: no presenta ni modifica nada en ARCA.

## Usarlo

Hace falta Python 3.11 o superior, Node y Google Chrome.

```powershell
.\iniciar.ps1
```

Abre la página en http://localhost:4230. El backend queda en el puerto 8030.

1. En **Clientes**, cargá el nombre, el CUIT y la credencial de ARCA.
2. En **DDJJ de IVA**, elegí el cliente, tocá **Bajar de ARCA** e indicá desde qué mes. Vienen marcados los 12: se pueden sacar los que no hagan falta.
3. Con **Ver** se abre la vista previa de cada mes. También se pueden guardar todas en un ZIP.

El bot trabaja con Chrome oculto. Si ARCA pide un captcha o un código, se abre Chrome para que lo completes.
Con «Ver Chrome mientras el bot trabaja» se ve todo el recorrido.

## Dónde queda cada cosa

| Qué | Dónde |
|---|---|
| Clientes y PDF | `backend/datos/` (no va a git) |
| Clave fiscal | Administrador de credenciales de Windows |
| Bot de Portal IVA | `backend/app/bots/portal_iva.py` |
| API | `backend/app/main.py` (FastAPI) |
| Página | `frontend/` (Angular) |

## Pruebas

Usan un ARCA de mentira con datos inventados: no entran a ninguna cuenta.

```powershell
cd backend; ..\.venv\Scripts\python.exe -m pytest
```
