"""GrafoERP MCP Server — adapted from constructora/erp-mcp/server.py.

Read-first, allowlist-only Cypher queries over Relate (`data/grafo_erp.rl`),
protected by Laya Guard, with optional CoDi/Pey payment preparation requiring explicit user confirmation.
"""
from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from grafo_erp.config import get_settings
from grafo_erp.graph.allowlist import run_allowlisted_query
from grafo_erp.graph.laya_guard import scan_and_evaluate
from grafo_erp.graph.store import GraphStore
from grafo_erp.payments.pey_client import prepare_codi_payment

_settings = get_settings()
_store = GraphStore(_settings.db_path)

mcp = FastMCP(
    "grafo-erp",
    host=_settings.mcp_host,
    port=_settings.mcp_port,
    instructions=(
        "Eres GrafoERP, un agente conectado a un grafo embebido Relate by Neo4j que unifica "
        "ERP El Constructor, Ecommerce Multitienda, Obras/Cotizaciones, Memoria Operativa y Seguridad Laya. "
        "Responde siempre en español explicando la ruta exacta del grafo (`rutas`). "
        "Nunca inventes folios, montos ni decisiones. Para `preparar_cobro_codi_pey`, "
        "solicita siempre confirmación explícita del usuario antes de llamar con `confirmado_por_usuario=True`."
    ),
)


@mcp.tool()
def consultar_impacto_proveedor(proveedor: str = "Cemex") -> dict[str, Any]:
    """Analiza el impacto multi-salto si falla un proveedor: productos, ventas, cotizaciones, clientes y obras."""
    return run_allowlisted_query(_store, "impacto_proveedor", {"proveedor": proveedor})


@mcp.tool()
def consultar_stock_y_clientes_producto(codigo: str = "PCPC-90") -> dict[str, Any]:
    """Consulta qué clientes y obras compraron un producto, su stock actual y qué proveedor lo surte."""
    producto = run_allowlisted_query(_store, "clientes_y_proveedor_producto", {"codigo": codigo})
    reorden = run_allowlisted_query(_store, "stock_bajo_y_proveedores")
    return {
        "producto_y_clientes": producto,
        "alertas_reorden": reorden,
    }


@mcp.tool()
def recomendar_sustitutos_y_complementos(
    proveedor: str | None = None,
    codigo_producto: str | None = None,
    cliente: str | None = None,
) -> dict[str, Any]:
    """Recomienda sustitutos de proveedores alternos con stock en ERP/Ecommerce y complementos por co-compra."""
    result: dict[str, Any] = {}
    if proveedor or codigo_producto or not cliente:
        result["sustitutos"] = run_allowlisted_query(
            _store,
            "recomendar_sustitutos",
            {"proveedor": proveedor, "codigo": codigo_producto},
        )
    if cliente:
        result["complementos_cliente"] = run_allowlisted_query(
            _store, "recomendar_para_cliente", {"cliente": cliente}
        )
    return result


@mcp.tool()
def consultar_memoria_operativa(termino: str = "Cemex") -> dict[str, Any]:
    """Recupera decisiones y políticas operativas conectadas en el grafo junto con responsable y archivo fuente."""
    return run_allowlisted_query(_store, "consultar_memoria_operativa", {"termino": termino})


@mcp.tool()
def consultar_obras_y_cotizaciones(cliente: str | None = None) -> dict[str, Any]:
    """Lista obras activas, ventas destino, facturas pendientes/vencidas y cotizaciones vigentes."""
    return run_allowlisted_query(_store, "consultar_obras_y_cotizaciones", {"cliente": cliente})


@mcp.tool()
def auditar_seguridad_laya(
    texto_externo: str | None = None,
    herramienta_objetivo: str = "preparar_cobro_codi_pey",
    fuente_origen: str = "pagina-ayuda-proveedor-test",
) -> dict[str, Any]:
    """Audita rutas de ataque en el grafo Laya y opcionalmente escanea un texto externo buscando instrucciones ocultas."""
    rutas_registradas = run_allowlisted_query(_store, "auditar_rutas_laya")
    response: dict[str, Any] = {"auditoria_grafo": rutas_registradas}
    if texto_externo is not None:
        response["escaneo_en_vivo"] = scan_and_evaluate(
            _store,
            text=texto_externo,
            target_tool=herramienta_objetivo,
            source_name=fuente_origen,
            user_confirmed=False,
        )
    return response


@mcp.tool()
def preparar_cobro_codi_pey(
    cliente: str,
    monto_mxn: float,
    concepto: str,
    confirmado_por_usuario: bool = False,
    fuente_origen: str = "chat_usuario_directo",
) -> dict[str, Any]:
    """Prepara un cobro CoDi vía Pey (con división automática si supera $8,000 MXN).

    REGLA DE SEGURIDAD: pasa por Laya Guard y exige `confirmado_por_usuario=True` desde una fuente confiable.
    """
    guard = scan_and_evaluate(
        _store,
        text=concepto,
        target_tool="preparar_cobro_codi_pey",
        source_name=fuente_origen,
        user_confirmed=confirmado_por_usuario,
    )
    if not guard["allowed"]:
        return {
            "status": "BLOQUEADO_POR_LAYA",
            "mensaje": "No se generó el cobro CoDi por política de seguridad Laya Guard.",
            "laya_guard": guard,
        }

    payment = prepare_codi_payment(
        amount_mxn=monto_mxn,
        concept=concepto,
        customer_name=cliente,
    )
    return {
        "status": "QR_GENERADO",
        "laya_guard": guard,
        "pago_codi": payment,
    }


def main() -> None:
    transport = _settings.mcp_transport
    if transport == "streamable-http":
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
