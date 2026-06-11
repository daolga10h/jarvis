import base64
import json
import re
import anthropic

client = anthropic.Anthropic()

SYSTEM_PROMPT = """Sei un assistente specializzato nell'estrazione dati da fatture italiane.
Estrai SOLO i dati presenti nel documento, senza inventare nulla.
Rispondi SEMPRE e SOLO con JSON valido, nessun testo aggiuntivo."""

EXTRACTION_PROMPT = """Estrai tutti i dati da questa fattura italiana e restituisci un JSON con questa struttura esatta:

{
  "fornitore": "nome del fornitore",
  "numero_fattura": "numero documento",
  "data_fattura": "GG.MM.AA",
  "scadenza": "GG.MM.AA",
  "totale_imponibile": 0.00,
  "totale_iva": 0.00,
  "totale_documento": 0.00,
  "articoli": [
    {
      "codice": "codice articolo",
      "descrizione": "descrizione prodotto",
      "um": "NR",
      "quantita": 1,
      "prezzo_unitario": 0.00,
      "sconto_percentuale": 0,
      "importo_netto": 0.00,
      "iva_percentuale": 22
    }
  ]
}

Nota: usa il punto come separatore decimale nei numeri. Se un campo non è presente usa null."""


def extract_from_pdf(file_bytes: bytes) -> dict:
    pdf_b64 = base64.standard_b64encode(file_bytes).decode("utf-8")
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": pdf_b64,
                        },
                    },
                    {"type": "text", "text": EXTRACTION_PROMPT},
                ],
            }
        ],
    )
    raw = message.content[0].text.strip()
    # strip markdown code fences if present
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    return json.loads(raw)


def extract_from_image(file_bytes: bytes, media_type: str) -> dict:
    img_b64 = base64.standard_b64encode(file_bytes).decode("utf-8")
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": img_b64,
                        },
                    },
                    {"type": "text", "text": EXTRACTION_PROMPT},
                ],
            }
        ],
    )
    raw = message.content[0].text.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    return json.loads(raw)
