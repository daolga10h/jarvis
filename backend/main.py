import io
import csv
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional
import openpyxl

from database import init_db, get_conn
from extractor import extract_from_pdf, extract_from_image

app = FastAPI(title="Jarvis - Gestione Articoli")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"


@app.on_event("startup")
def startup():
    init_db()


@app.get("/", include_in_schema=False)
def root():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/", StaticFiles(directory=STATIC_DIR), name="static")


# ── Upload & Extract ──────────────────────────────────────────────────────────

@app.post("/api/extract")
async def extract(file: UploadFile = File(...)):
    data = await file.read()
    ct = file.content_type or ""
    try:
        if "pdf" in ct or file.filename.lower().endswith(".pdf"):
            result = extract_from_pdf(data)
        elif ct.startswith("image/"):
            result = extract_from_image(data, ct)
        else:
            raise HTTPException(400, "Formato non supportato. Usa PDF o immagine.")
    except Exception as e:
        raise HTTPException(422, f"Errore estrazione: {str(e)}")
    return result


# ── Save confirmed invoice ────────────────────────────────────────────────────

class ArticleIn(BaseModel):
    codice: Optional[str] = None
    descrizione: Optional[str] = None
    um: Optional[str] = None
    quantita: Optional[float] = None
    prezzo_unitario: Optional[float] = None
    sconto_percentuale: Optional[float] = None
    importo_netto: Optional[float] = None
    iva_percentuale: Optional[float] = None


class InvoiceIn(BaseModel):
    fornitore: Optional[str] = None
    numero_fattura: Optional[str] = None
    data_fattura: Optional[str] = None
    scadenza: Optional[str] = None
    totale_imponibile: Optional[float] = None
    totale_iva: Optional[float] = None
    totale_documento: Optional[float] = None
    articoli: list[ArticleIn] = []


@app.post("/api/invoices")
def save_invoice(invoice: InvoiceIn):
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO invoices
               (fornitore, numero_fattura, data_fattura, scadenza,
                totale_imponibile, totale_iva, totale_documento)
               VALUES (?,?,?,?,?,?,?)""",
            (invoice.fornitore, invoice.numero_fattura, invoice.data_fattura,
             invoice.scadenza, invoice.totale_imponibile, invoice.totale_iva,
             invoice.totale_documento),
        )
        inv_id = cur.lastrowid
        for a in invoice.articoli:
            conn.execute(
                """INSERT INTO articles
                   (invoice_id, codice, descrizione, um, quantita,
                    prezzo_unitario, sconto_percentuale, importo_netto, iva_percentuale)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (inv_id, a.codice, a.descrizione, a.um, a.quantita,
                 a.prezzo_unitario, a.sconto_percentuale, a.importo_netto,
                 a.iva_percentuale),
            )
    return {"id": inv_id, "message": "Fattura salvata"}


# ── List invoices ─────────────────────────────────────────────────────────────

@app.get("/api/invoices")
def list_invoices():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM invoices ORDER BY created_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


@app.delete("/api/invoices/{invoice_id}")
def delete_invoice(invoice_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM invoices WHERE id=?", (invoice_id,))
    return {"message": "Fattura eliminata"}


# ── List articles ─────────────────────────────────────────────────────────────

@app.get("/api/articles")
def list_articles(search: str = "", fornitore: str = ""):
    sql = """
        SELECT a.*, i.fornitore, i.numero_fattura, i.data_fattura
        FROM articles a
        JOIN invoices i ON i.id = a.invoice_id
        WHERE 1=1
    """
    params = []
    if search:
        sql += " AND (a.codice LIKE ? OR a.descrizione LIKE ?)"
        params += [f"%{search}%", f"%{search}%"]
    if fornitore:
        sql += " AND i.fornitore LIKE ?"
        params.append(f"%{fornitore}%")
    sql += " ORDER BY i.data_fattura DESC, a.id"
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


# ── Export ────────────────────────────────────────────────────────────────────

@app.get("/api/export/csv")
def export_csv(search: str = "", fornitore: str = ""):
    articles = list_articles(search=search, fornitore=fornitore)
    output = io.StringIO()
    writer = csv.DictWriter(
        output,
        fieldnames=["fornitore", "numero_fattura", "data_fattura", "codice",
                    "descrizione", "um", "quantita", "prezzo_unitario",
                    "sconto_percentuale", "importo_netto", "iva_percentuale"],
        extrasaction="ignore",
    )
    writer.writeheader()
    writer.writerows(articles)
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=articoli.csv"},
    )


@app.get("/api/export/excel")
def export_excel(search: str = "", fornitore: str = ""):
    articles = list_articles(search=search, fornitore=fornitore)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Articoli"
    headers = ["Fornitore", "Nr. Fattura", "Data", "Codice", "Descrizione",
               "U.M.", "Qtà", "Prezzo Unit.", "Sconto %", "Importo Netto", "IVA %"]
    ws.append(headers)
    for a in articles:
        ws.append([
            a.get("fornitore"), a.get("numero_fattura"), a.get("data_fattura"),
            a.get("codice"), a.get("descrizione"), a.get("um"),
            a.get("quantita"), a.get("prezzo_unitario"),
            a.get("sconto_percentuale"), a.get("importo_netto"),
            a.get("iva_percentuale"),
        ])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=articoli.xlsx"},
    )
