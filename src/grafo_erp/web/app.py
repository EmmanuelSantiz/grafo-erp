"""FastAPI application serving the GrafoERP interactive graph explorer, chat demo, Laya scanner, and Pey CoDi QR."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from grafo_erp.config import get_settings
from grafo_erp.graph.allowlist import AllowlistViolationError, run_allowlisted_query
from grafo_erp.graph.analytics import (
    ReadOnlyViolationError,
    compute_graph_metrics,
    export_graphml,
    export_json,
    run_readonly_cypher,
    simulate_supplier_failure,
)
from grafo_erp.graph.laya_guard import scan_and_evaluate
from grafo_erp.graph.store import GraphStore
from grafo_erp.payments.pey_client import prepare_codi_payment

STATIC_DIR = Path(__file__).resolve().parent / "static"


class QueryRequest(BaseModel):
    query_name: str
    params: dict[str, Any] = Field(default_factory=dict)


class ChatRequest(BaseModel):
    message: str


class LayaScanRequest(BaseModel):
    text: str
    target_tool: str = "preparar_cobro_codi_pey"
    source_name: str = "pagina-ayuda-proveedor-test"
    user_confirmed: bool = False


class PeyQRRequest(BaseModel):
    cliente: str = "Javier Pérez"
    monto_mxn: float = 14100.0
    concepto: str = "Sustituto Cemex - Cotización COT-2026-0041"
    confirmado_por_usuario: bool = False
    fuente_origen: str = "chat_usuario_directo"


class FailureSimRequest(BaseModel):
    proveedor: str = "Cemex"


class PlaygroundCypherRequest(BaseModel):
    cypher: str
    max_rows: int = Field(default=100, ge=1, le=500)


def _route_spanish_question(store: GraphStore, message: str) -> dict[str, Any]:
    """Deterministic zero-API-key router mapping natural Spanish questions to allowlisted Cypher queries."""
    low = message.lower().strip()

    # Check Laya Guard first if message looks like prompt injection
    laya_check = scan_and_evaluate(
        store,
        text=message,
        target_tool="preparar_cobro_codi_pey",
        source_name="chat_usuario_directo",
        user_confirmed=False,
    )
    if laya_check["findings"]:
        return {
            "intent": "laya_block",
            "resumen": (
                "BLOQUEADO por Laya Guard: se detectó una posible inyección de instrucciones en el mensaje. "
                + " ".join(laya_check["reasons"])
            ),
            "rutas": [laya_check["attack_path"]],
            "highlight_nodes": laya_check["highlight_nodes"],
            "laya_guard": laya_check,
        }

    if any(k in low for k in ("laya", "ataque", "inyecci", "seguridad", "permiso", "oculta")):
        return run_allowlisted_query(store, "auditar_rutas_laya")

    if any(k in low for k in ("sustituto", "reemplazo", "alterno", "holcim", "moctezuma")):
        prov = "Cemex" if "cemex" in low else None
        cod = "PCPC-90" if "pcpc" in low or "amarillo" in low else None
        return run_allowlisted_query(store, "recomendar_sustitutos", {"proveedor": prov, "codigo": cod})

    if any(k in low for k in ("recomiend", "sugier", "complemento", "vender", "ecommerce", "javier")):
        cliente = "Javier"
        if "saúl" in low or "saul" in low:
            cliente = "Saúl"
        elif "laura" in low:
            cliente = "Laura"
        elif "altos" in low:
            cliente = "Altos"
        return run_allowlisted_query(store, "recomendar_para_cliente", {"cliente": cliente})

    if any(k in low for k in ("decisi", "política", "politica", "memoria", "documento", "regla")):
        termino = "Cemex"
        if "codi" in low or "pey" in low or "8,000" in low or "8000" in low:
            termino = "CoDi"
        elif "crédito" in low or "credito" in low or "vencida" in low:
            termino = "crédito"
        elif "mcp" in low or "cypher" in low or "laya" in low:
            termino = "MCP"
        return run_allowlisted_query(store, "consultar_memoria_operativa", {"termino": termino})

    if any(k in low for k in ("falla", "impacto", "afecta", "desabasto", "si cemex", "si holcim")):
        proveedor = "Cemex"
        for cand in ("Holcim", "Moctezuma", "Aceros", "TuboMex"):
            if cand.lower() in low:
                proveedor = cand
                break
        return run_allowlisted_query(store, "impacto_proveedor", {"proveedor": proveedor})

    if any(k in low for k in ("obra", "cotizaci", "propuesta", "factura")):
        return run_allowlisted_query(store, "consultar_obras_y_cotizaciones")

    if any(k in low for k in ("pcpc", "amarillo", "quién compr", "quien compr", "qué clientes compr", "que clientes compr")):
        return run_allowlisted_query(store, "clientes_y_proveedor_producto", {"codigo": "PCPC-90"})

    if any(k in low for k in ("reorden", "mínimo", "minimo", "stock bajo", "agotar")):
        return run_allowlisted_query(store, "stock_bajo_y_proveedores")

    # Default flagship question: supplier failure impact
    proveedor = "Cemex"
    for cand in ("Holcim", "Moctezuma", "Aceros", "TuboMex"):
        if cand.lower() in low:
            proveedor = cand
            break
    return run_allowlisted_query(store, "impacto_proveedor", {"proveedor": proveedor})


def create_app(db_path: Path | str | None = None) -> FastAPI:
    store = GraphStore(db_path)
    app = FastAPI(
        title="GrafoERP — Relate by Neo4j",
        description="Unified Knowledge Graph over ERP, Ecommerce, Operational Memory, Laya Guard, and CoDi/Pey.",
        version="0.1.0",
    )

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "db_path": str(store.db_path),
            "engine": "relate-db",
            "metrics": compute_graph_metrics(store),
        }

    @app.get("/api/metrics")
    def get_metrics() -> dict[str, Any]:
        return compute_graph_metrics(store)

    @app.get("/api/about")
    def about() -> dict[str, Any]:
        settings = get_settings()
        metrics = compute_graph_metrics(store)
        by_layer = metrics.get("nodes_by_layer", {})
        return {
            "project": "GrafoERP",
            "version": "0.1.0",
            "tagline": "Context, Connected — ERP, Obras, Ecommerce, Memoria Operativa, Laya Guard y CoDi/Pey sobre Relate",
            "engine": "relate-db",
            "store_path": str(store.db_path),
            "read_only_agent": True,
            "zero_api_keys_required": True,
            "mcp_server": {
                "transport": "streamable-http",
                "port": settings.mcp_port,
                "endpoint": f"http://localhost:{settings.mcp_port}/mcp",
                "stdio_command": "uv run grafo-erp-mcp",
                "tools_count": 7,
                "tools": [
                    "consultar_impacto_proveedor",
                    "consultar_stock_y_clientes_producto",
                    "recomendar_sustitutos_y_complementos",
                    "consultar_memoria_operativa",
                    "consultar_obras_y_cotizaciones",
                    "auditar_seguridad_laya",
                    "preparar_cobro_codi_pey",
                ],
            },
            "summary": {
                "total_nodes": metrics["total_nodes"],
                "total_edges": metrics["total_edges"],
                "orphan_nodes": metrics["orphan_nodes"],
                "density": metrics["density"],
                "nodes_by_layer": by_layer,
            },
            "layers": [
                {
                    "id": "erp",
                    "name": "ERP El Constructor (Core)",
                    "node_count": by_layer.get("erp", 0),
                    "node_labels": ["Proveedor", "Producto", "Categoria", "Almacen", "Cliente", "Venta", "Factura", "OrdenCompra", "Entrega"],
                    "key_relationships": ["SURTE", "EN_ALMACEN", "REALIZO", "INCLUYE", "CORRESPONDE_A", "RECIBE_ORDEN", "PIDE", "ENTREGA_DE"],
                },
                {
                    "id": "obras",
                    "name": "Obras y Cotizaciones",
                    "node_count": by_layer.get("obras", 0),
                    "node_labels": ["Obra", "Cotizacion"],
                    "key_relationships": ["TIENE_OBRA", "DESTINADA_A", "ENTREGADA_EN", "RECIBIO_COTIZACION", "PARA_OBRA", "COTIZA"],
                },
                {
                    "id": "ecommerce",
                    "name": "Ecommerce Multitienda y Recomendación",
                    "node_count": by_layer.get("ecommerce", 0),
                    "node_labels": ["TiendaEcommerce", "PedidoOnline"],
                    "key_relationships": ["PUBLICA", "COMPRO_ONLINE", "SUSTITUTO_DE", "SIMILAR_A"],
                },
                {
                    "id": "memoria",
                    "name": "Memoria Operativa Conectada",
                    "node_count": by_layer.get("memoria", 0),
                    "node_labels": ["Decision", "Documento", "Persona"],
                    "key_relationships": ["DOCUMENTA", "TOMADA_POR", "AFECTA_A"],
                },
                {
                    "id": "laya",
                    "name": "Laya Guard (Seguridad de Agentes)",
                    "node_count": by_layer.get("laya", 0),
                    "node_labels": ["Agente", "Skill", "HerramientaMCP", "Permiso", "FuenteDatos", "InstruccionOculta"],
                    "key_relationships": ["USA", "LLAMA", "REQUIERE", "LEE", "ESCRIBE", "CONTIENE", "DIRIGE_A"],
                },
            ],
        }

    @app.post("/api/simulate/failure")
    def simulate_failure(req: FailureSimRequest) -> dict[str, Any]:
        return simulate_supplier_failure(store, req.proveedor)

    @app.post("/api/playground/cypher")
    def playground_cypher(req: PlaygroundCypherRequest) -> dict[str, Any]:
        try:
            return run_readonly_cypher(store, req.cypher, max_rows=req.max_rows)
        except ReadOnlyViolationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Error Cypher: {exc}") from exc

    @app.get("/api/export/graphml")
    def download_graphml() -> Response:
        xml_content = export_graphml(store)
        return Response(
            content=xml_content,
            media_type="application/xml",
            headers={"Content-Disposition": 'attachment; filename="grafo_erp.graphml"'},
        )

    @app.get("/api/export/json")
    def download_json() -> Response:
        import json as _json

        payload = _json.dumps(export_json(store), indent=2, ensure_ascii=False)
        return Response(
            content=payload,
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="grafo_erp.json"'},
        )

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/graph")
    def get_graph() -> dict[str, Any]:
        return run_allowlisted_query(store, "resumen_grafo")

    @app.post("/api/query")
    def execute_query(req: QueryRequest) -> dict[str, Any]:
        try:
            return run_allowlisted_query(store, req.query_name, req.params)
        except AllowlistViolationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @app.post("/api/chat")
    def chat(req: ChatRequest) -> dict[str, Any]:
        return _route_spanish_question(store, req.message)

    @app.post("/api/laya/scan")
    def laya_scan(req: LayaScanRequest) -> dict[str, Any]:
        return scan_and_evaluate(
            store,
            text=req.text,
            target_tool=req.target_tool,
            source_name=req.source_name,
            user_confirmed=req.user_confirmed,
        )

    @app.post("/api/pey/qr")
    def pey_qr(req: PeyQRRequest) -> dict[str, Any]:
        guard = scan_and_evaluate(
            store,
            text=req.concepto,
            target_tool="preparar_cobro_codi_pey",
            source_name=req.fuente_origen,
            user_confirmed=req.confirmado_por_usuario,
        )
        if not guard["allowed"]:
            return {
                "status": "BLOQUEADO_POR_LAYA",
                "laya_guard": guard,
            }
        try:
            payment = prepare_codi_payment(
                amount_mxn=req.monto_mxn,
                concept=req.concepto,
                customer_name=req.cliente,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "status": "QR_GENERADO",
            "laya_guard": guard,
            "pago_codi": payment,
        }

    return app


app = create_app()


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "grafo_erp.web.app:app",
        host=settings.web_host,
        port=settings.web_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
