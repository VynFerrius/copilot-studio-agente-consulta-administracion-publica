import os
import re
import unicodedata
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query

from data import AVISO, LIFERAY_DOCUMENTS, LIFERAY_FOLDERS, LIFERAY_SITE_ID, PUBLICACIONES, TRAMITES

app = FastAPI(
    title="Mock APIs (SIAC, DOGV, Liferay)",
    description=AVISO,
    version="1.0.0",
)

STOPWORDS = {
    "de", "del", "la", "las", "el", "los", "y", "o", "en", "para", "por", "a", "al", "un", "una",
    "sobre", "que", "con", "se", "su", "sus", "lo", "como", "existen", "hay", "busca", "buscar",
    "informacion", "relacionada", "relacionadas", "relacionado", "relacionados", "tramites", "tramite",
    "publicaciones", "documentos", "documentacion",
}


def require_api_key(x_api_key: Optional[str] = Header(default=None)):
    expected = os.environ.get("API_KEY")
    if expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="API key inválida o ausente")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def tokens(q: str) -> list[str]:
    return [t for t in re.findall(r"\w+", normalize(q)) if len(t) > 2 and t not in STOPWORDS]


def score(item: dict, fields: list[str], q: Optional[str]) -> int:
    if not q:
        return 1
    haystack = normalize(" ".join(
        " ".join(v) if isinstance(v, list) else str(v or "") for v in (item.get(f) for f in fields)
    ))
    # Prefix match so "ayudas" matches "ayuda", "viviendas" matches "vivienda", etc.
    return sum(1 for t in tokens(q) if (t[:-1] if len(t) > 4 else t) in haystack)


def not_found(fuente: str, mensaje: str) -> dict:
    # 200 instead of 404: Copilot Studio surfaces connector 4xx as a raw error to the user.
    return {"fuente": fuente, "aviso": AVISO, "encontrado": False, "mensaje": mensaje}


def search(items, fields, q, top):
    if q and not tokens(q):
        q = None
    scored = [(score(i, fields, q), i) for i in items]
    return [i for s, i in sorted(scored, key=lambda x: -x[0]) if s > 0][:top]


@app.get("/", include_in_schema=False)
def root():
    return {"status": "ok", "aviso": AVISO}


# ---------------- SIAC ----------------
@app.get("/siac/tramites", dependencies=[Depends(require_api_key)], operation_id="BuscarTramitesSIAC")
def buscar_tramites(
    q: Optional[str] = Query(None, description="Texto libre, p.ej. 'ayudas vivienda'"),
    materia: Optional[str] = Query(None, description="Vivienda, Educación, Servicios sociales, Familia, Medio ambiente"),
    estado: Optional[str] = Query(None, description="Abierto o Cerrado"),
    top: int = Query(10, ge=1, le=50),
):
    items = TRAMITES
    if materia:
        items = [t for t in items if normalize(t["materia"]) == normalize(materia)]
    if estado:
        items = [t for t in items if normalize(t["estado"]) == normalize(estado)]
    res = search(items, ["titulo", "descripcion", "materia", "palabras_clave"], q, top)
    return {"fuente": "SIAC (simulado)", "aviso": AVISO, "total": len(res), "tramites": res}


@app.get("/siac/tramites/{id}", dependencies=[Depends(require_api_key)], operation_id="ObtenerTramiteSIAC")
def obtener_tramite(id: str):
    for t in TRAMITES:
        if t["id"].lower() == id.lower():
            return {"fuente": "SIAC (simulado)", "aviso": AVISO, "encontrado": True, **t}
    return not_found("SIAC (simulado)", f"No existe ningún trámite con id {id}.")


# ---------------- DOGV ----------------
@app.get("/dogv/publicaciones", dependencies=[Depends(require_api_key)], operation_id="BuscarPublicacionesDOGV")
def buscar_publicaciones(
    q: Optional[str] = Query(None, description="Palabras clave, p.ej. 'ayudas públicas'"),
    categoria: Optional[str] = Query(None, description="Disposiciones generales, Otras disposiciones, Oposiciones y empleo público"),
    desde: Optional[str] = Query(None, description="Fecha mínima YYYY-MM-DD"),
    hasta: Optional[str] = Query(None, description="Fecha máxima YYYY-MM-DD"),
    top: int = Query(10, ge=1, le=50),
):
    items = PUBLICACIONES
    if categoria:
        items = [p for p in items if normalize(categoria) in normalize(p["categoria"])]
    if desde:
        items = [p for p in items if p["fecha"] >= desde]
    if hasta:
        items = [p for p in items if p["fecha"] <= hasta]
    res = search(items, ["titulo", "resumen", "tipo", "categoria", "palabras_clave"], q, top)
    res = sorted(res, key=lambda p: p["fecha"], reverse=True)
    return {"fuente": "DOGV (simulado)", "aviso": AVISO, "total": len(res), "publicaciones": res}


@app.get("/dogv/publicaciones/{id}", dependencies=[Depends(require_api_key)], operation_id="ObtenerPublicacionDOGV")
def obtener_publicacion(id: str):
    for p in PUBLICACIONES:
        if p["id"].lower() == id.lower():
            return {"fuente": "DOGV (simulado)", "aviso": AVISO, "encontrado": True, **p}
    return not_found("DOGV (simulado)", f"No existe ninguna publicación con id {id}.")


# ---------------- Liferay (forma tipo Headless Delivery) ----------------
def _doc_out(d: dict, with_content: bool = False) -> dict:
    out = {k: v for k, v in d.items() if k != "content" or with_content}
    folder = next((f for f in LIFERAY_FOLDERS if f["id"] == d["documentFolderId"]), None)
    out["folderName"] = folder["name"] if folder else None
    out["siteId"] = LIFERAY_SITE_ID
    out["contentUrl"] = f"/documents/{LIFERAY_SITE_ID}/{d['documentFolderId']}/{d['id']}.{d['fileExtension']}"
    return out


@app.get("/liferay/documents", dependencies=[Depends(require_api_key)], operation_id="BuscarDocumentosLiferay")
def buscar_documentos(
    search_text: Optional[str] = Query(None, alias="search", description="Texto a buscar en título, descripción y palabras clave"),
    documentFolderId: Optional[int] = Query(None, description="ID de carpeta"),
    page: int = Query(1, ge=1),
    pageSize: int = Query(10, ge=1, le=50),
):
    items = LIFERAY_DOCUMENTS
    if documentFolderId:
        items = [d for d in items if d["documentFolderId"] == documentFolderId]
    res = search(items, ["title", "description", "keywords", "content"], search_text, 100)
    start = (page - 1) * pageSize
    return {
        "fuente": "Liferay (simulado)",
        "aviso": AVISO,
        "items": [_doc_out(d) for d in res[start:start + pageSize]],
        "page": page,
        "pageSize": pageSize,
        "totalCount": len(res),
    }


@app.get("/liferay/documents/{documentId}", dependencies=[Depends(require_api_key)], operation_id="ObtenerDocumentoLiferay")
def obtener_documento(documentId: int):
    for d in LIFERAY_DOCUMENTS:
        if d["id"] == documentId:
            return {"fuente": "Liferay (simulado)", "aviso": AVISO, "encontrado": True, **_doc_out(d, with_content=True)}
    return not_found("Liferay (simulado)", f"No existe ningún documento con id {documentId}.")


@app.get("/liferay/document-folders", dependencies=[Depends(require_api_key)], operation_id="ListarCarpetasLiferay")
def listar_carpetas():
    return {"fuente": "Liferay (simulado)", "aviso": AVISO, "items": LIFERAY_FOLDERS, "totalCount": len(LIFERAY_FOLDERS)}
