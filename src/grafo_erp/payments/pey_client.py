"""Python port of Pey / CoDi client from hackaton/backend/internal/pey/client.go.

Features preserved from Pey:
- Enforces Banxico CoDi maximum of $8,000.00 MXN (800,000 cents) per single QR operation.
- `split_codi_chunks()` splits any amount > $8,000 MXN into balanced tranches without losing a centavo.
- Works 100% offline in `demo` mode (generates local QR PNG base64) with ZERO API keys.
- Supports optional `live` mode against `POST {PEY_BASE_URL}/codi/qr` if `PEY_API_KEY` is provided.
"""
from __future__ import annotations

import base64
import io
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import qrcode

from grafo_erp.config import get_settings

MAX_CODI_AMOUNT_CENTS = 800_000  # $8,000.00 MXN Banxico CoDi cap
DEFAULT_EXPIRATION_SEC = 600


def pesos_to_cents(amount_mxn: float) -> int:
    return int(round(float(amount_mxn) * 100))


def cents_to_pesos(cents: int) -> float:
    return round(cents / 100.0, 2)


def split_codi_chunks(total_cents: int) -> list[int]:
    """Split any positive amount into balanced CoDi chunks each <= $8,000.00 MXN."""
    if total_cents <= 0:
        raise ValueError("El monto debe ser mayor a $0.00 MXN.")
    if total_cents <= MAX_CODI_AMOUNT_CENTS:
        return [total_cents]
    count = (total_cents + MAX_CODI_AMOUNT_CENTS - 1) // MAX_CODI_AMOUNT_CENTS
    base = total_cents // count
    rem = total_cents % count
    return [base + (1 if i < rem else 0) for i in range(count)]


def _render_qr_data_url(payload: str) -> str:
    img = qrcode.make(payload)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def prepare_codi_payment(
    amount_mxn: float,
    concept: str,
    customer_name: str,
    num_ref: str | None = None,
    expiration_sec: int = DEFAULT_EXPIRATION_SEC,
) -> dict[str, Any]:
    """Prepare one or more CoDi QR tranches (auto-splitting if amount > $8,000 MXN)."""
    settings = get_settings()
    total_cents = pesos_to_cents(amount_mxn)
    chunks = split_codi_chunks(total_cents)
    base_ref = (num_ref or f"GERP-{uuid.uuid4().hex[:6].upper()}")[:20]
    batch_id = f"BATCH-{uuid.uuid4().hex[:8].upper()}" if len(chunks) > 1 else None
    clean_concept = (concept.strip() or "Pago GrafoERP")[:40]
    expires_at = (datetime.now(timezone.utc) + timedelta(seconds=expiration_sec)).isoformat()

    live_enabled = settings.pey_mode == "live" and bool(settings.pey_api_key)
    tranches: list[dict[str, Any]] = []

    for idx, chunk_cents in enumerate(chunks, start=1):
        chunk_mxn = cents_to_pesos(chunk_cents)
        chunk_ref = f"{base_ref}-{idx}" if len(chunks) > 1 else base_ref
        chunk_concept = f"{clean_concept[:32]} ({idx}/{len(chunks)})" if len(chunks) > 1 else clean_concept

        if live_enabled:
            resp_data = _call_pey_live_qr(
                base_url=settings.pey_base_url,
                api_key=settings.pey_api_key,
                amount_mxn=chunk_mxn,
                concept=chunk_concept,
                num_ref=chunk_ref,
                expiration_sec=expiration_sec,
            )
            qr_id = resp_data["codi_qr_id"]
            qr_payload = resp_data["qr_payload"]
            mode_used = "live"
        else:
            qr_id = f"DEMO-CODI-{uuid.uuid4().hex[:8].upper()}"
            qr_payload = (
                f"CODI://DEMO|PEY|REF={chunk_ref}|AMT={chunk_mxn:.2f}|MXN|"
                f"CLIENT={customer_name[:24]}|CONCEPT={chunk_concept}"
            )
            mode_used = "demo"

        tranches.append(
            {
                "tramo": idx,
                "total_tramos": len(chunks),
                "codi_qr_id": qr_id,
                "num_ref": chunk_ref,
                "monto_mxn": chunk_mxn,
                "concepto": chunk_concept,
                "expira_en": expires_at,
                "modo": mode_used,
                "qr_payload": qr_payload,
                "qr_image_data_url": _render_qr_data_url(qr_payload),
            }
        )

    return {
        "modo": "live" if live_enabled else "demo",
        "nota_modo": (
            "Cobro CoDi real emitido vía Pey API."
            if live_enabled
            else "MODO DEMO offline sin API keys (misma lógica de tramos CoDi Banxico de Pey)."
        ),
        "cliente": customer_name,
        "monto_total_mxn": cents_to_pesos(total_cents),
        "dividido_automaticamente": len(chunks) > 1,
        "tope_banxico_mxn": 8000.0,
        "batch_id": batch_id,
        "tramos": tranches,
    }


def _call_pey_live_qr(
    base_url: str,
    api_key: str,
    amount_mxn: float,
    concept: str,
    num_ref: str,
    expiration_sec: int,
) -> dict[str, str]:
    payload = {
        "amount": amount_mxn,
        "concept": concept,
        "expiration": expiration_sec,
        "numRef": num_ref,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(f"{base_url}/codi/qr", json=payload, headers=headers)
        resp.raise_for_status()
        body = resp.json()
    node = body.get("data", body) if isinstance(body, dict) else {}
    qr_id = str(node.get("codiQrId") or node.get("id") or node.get("qrId") or num_ref)
    qr_payload = str(
        node.get("qrString")
        or node.get("qr")
        or node.get("qrCode")
        or node.get("payload")
        or body
    )
    return {"codi_qr_id": qr_id, "qr_payload": qr_payload}
