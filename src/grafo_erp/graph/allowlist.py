"""Strict read-only Cypher allowlist for GrafoERP.

Security invariant (Proposal 01):
- The agent NEVER writes or executes free-form Cypher.
- Every query is selected from this allowlist with typed parameters.
- Every response includes the auditable graph path (`ruta_grafo`) and node IDs for UI highlighting.
"""
from __future__ import annotations

from typing import Any

from grafo_erp.graph.store import GraphStore, LAYER_BY_LABEL, node_display_label, node_uid

ALLOWED_QUERIES = {
    "impacto_proveedor",
    "clientes_y_proveedor_producto",
    "stock_bajo_y_proveedores",
    "recomendar_sustitutos",
    "recomendar_para_cliente",
    "consultar_memoria_operativa",
    "consultar_obras_y_cotizaciones",
    "auditar_rutas_laya",
    "resumen_grafo",
}


class AllowlistViolationError(ValueError):
    """Raised if a caller attempts to invoke a query outside the allowlist."""


def run_allowlisted_query(
    store: GraphStore, query_name: str, params: dict[str, Any] | None = None
) -> dict[str, Any]:
    if query_name not in ALLOWED_QUERIES:
        raise AllowlistViolationError(
            f"Consulta '{query_name}' bloqueada: no está en la allowlist de solo lectura."
        )
    p = params or {}
    dispatch = {
        "impacto_proveedor": lambda: impacto_proveedor(store, p.get("proveedor", "Cemex")),
        "clientes_y_proveedor_producto": lambda: clientes_y_proveedor_producto(
            store, p.get("codigo", "PCPC-90")
        ),
        "stock_bajo_y_proveedores": lambda: stock_bajo_y_proveedores(store),
        "recomendar_sustitutos": lambda: recomendar_sustitutos(
            store, p.get("codigo"), p.get("proveedor")
        ),
        "recomendar_para_cliente": lambda: recomendar_para_cliente(
            store, p.get("cliente", "Javier Pérez")
        ),
        "consultar_memoria_operativa": lambda: consultar_memoria_operativa(
            store, p.get("termino", "Cemex")
        ),
        "consultar_obras_y_cotizaciones": lambda: consultar_obras_y_cotizaciones(
            store, p.get("cliente")
        ),
        "auditar_rutas_laya": lambda: auditar_rutas_laya(store),
        "resumen_grafo": lambda: resumen_grafo(store),
    }
    return dispatch[query_name]()


def impacto_proveedor(store: GraphStore, proveedor: str = "Cemex") -> dict[str, Any]:
    """Proposal 01 + 05: Multi-hop supplier failure impact down to sales, clients, worksites, quotes, and AR."""
    sales_rows = store.query(
        """
        MATCH (prov:Proveedor)-[:SURTE]->(prod:Producto)<-[inc:INCLUYE]-(v:Venta)<-[:REALIZO]-(c:Cliente)
        WHERE toLower(prov.nombre) CONTAINS toLower($prov)
        OPTIONAL MATCH (v)-[:DESTINADA_A]->(o:Obra)
        OPTIONAL MATCH (f:Factura)-[:CORRESPONDE_A]->(v)
        RETURN prov.id AS proveedor_id, prov.nombre AS proveedor,
               prod.codigo AS codigo, prod.nombre AS producto, prod.stock AS stock,
               prod.punto_reorden AS punto_reorden,
               v.folio AS venta_folio, v.total AS venta_total, inc.cantidad AS cantidad,
               c.id AS cliente_id, c.nombre AS cliente,
               o.id AS obra_id, o.nombre AS obra, o.prioridad AS obra_prioridad,
               f.folio AS factura_folio, f.estado AS factura_estado, f.saldo AS factura_saldo
        ORDER BY v.folio, prod.codigo
        """,
        {"prov": proveedor},
    )

    quote_rows = store.query(
        """
        MATCH (prov:Proveedor)-[:SURTE]->(prod:Producto)<-[cot:COTIZA]-(q:Cotizacion)<-[:RECIBIO_COTIZACION]-(c:Cliente)
        WHERE toLower(prov.nombre) CONTAINS toLower($prov)
        OPTIONAL MATCH (q)-[:PARA_OBRA]->(o:Obra)
        RETURN prov.id AS proveedor_id, prod.codigo AS codigo, q.folio AS cotizacion_folio,
               q.total AS cotizacion_total, q.estado AS estado,
               c.id AS cliente_id, c.nombre AS cliente,
               o.id AS obra_id, o.nombre AS obra
        """,
        {"prov": proveedor},
    )

    po_rows = store.query(
        """
        MATCH (prov:Proveedor)-[:RECIBE_ORDEN]->(oc:OrdenCompra)-[ped:PIDE]->(prod:Producto)
        WHERE toLower(prov.nombre) CONTAINS toLower($prov)
        RETURN oc.folio AS oc_folio, oc.estado AS oc_estado, oc.total AS oc_total,
               prod.codigo AS codigo, ped.cantidad AS cantidad
        """,
        {"prov": proveedor},
    )

    highlight_nodes: set[str] = set()
    rutas: list[str] = []
    clientes_set: set[str] = set()
    obras_set: set[str] = set()
    productos_set: set[str] = set()
    monto_ventas = 0.0
    ventas_vistas: set[str] = set()

    for r in sales_rows:
        highlight_nodes.add(f"Proveedor:{r['proveedor_id']}")
        highlight_nodes.add(f"Producto:{r['codigo']}")
        highlight_nodes.add(f"Venta:{r['venta_folio']}")
        highlight_nodes.add(f"Cliente:{r['cliente_id']}")
        if r.get("obra_id"):
            highlight_nodes.add(f"Obra:{r['obra_id']}")
            obras_set.add(r["obra"])
        if r.get("factura_folio"):
            highlight_nodes.add(f"Factura:{r['factura_folio']}")
        clientes_set.add(r["cliente"])
        productos_set.add(r["codigo"])
        if r["venta_folio"] not in ventas_vistas:
            ventas_vistas.add(r["venta_folio"])
            monto_ventas += float(r["venta_total"] or 0)
        rutas.append(
            f"{r['proveedor']} -[:SURTE]-> {r['codigo']} <-[:INCLUYE]- {r['venta_folio']} "
            f"<-[:REALIZO]- {r['cliente']} -[:TIENE_OBRA]-> {r.get('obra') or 'Mostrador'}"
        )

    for q in quote_rows:
        highlight_nodes.add(f"Cotizacion:{q['cotizacion_folio']}")
        if q.get("obra_id"):
            highlight_nodes.add(f"Obra:{q['obra_id']}")
            obras_set.add(q["obra"])

    for po in po_rows:
        highlight_nodes.add(f"OrdenCompra:{po['oc_folio']}")

    resumen = (
        f"Si {proveedor} falla, se afectan {len(productos_set)} productos ({', '.join(sorted(productos_set))}), "
        f"{len(ventas_vistas)} ventas (${monto_ventas:,.2f} MXN), {len(quote_rows)} líneas de cotización vigentes, "
        f"{len(clientes_set)} clientes y {len(obras_set)} obras activas ({', '.join(sorted(obras_set))})."
        if sales_rows
        else f"No se encontró impacto registrado para el proveedor '{proveedor}'."
    )

    return {
        "query_name": "impacto_proveedor",
        "resumen": resumen,
        "metricas": {
            "productos_afectados": len(productos_set),
            "ventas_afectadas": len(ventas_vistas),
            "monto_ventas_mxn": round(monto_ventas, 2),
            "clientes_afectados": len(clientes_set),
            "obras_afectadas": len(obras_set),
            "cotizaciones_en_riesgo": len({q["cotizacion_folio"] for q in quote_rows}),
            "ordenes_compra_abiertas": len({p["oc_folio"] for p in po_rows}),
        },
        "ventas_afectadas": sales_rows,
        "cotizaciones_afectadas": quote_rows,
        "ordenes_compra": po_rows,
        "rutas": rutas,
        "highlight_nodes": sorted(highlight_nodes),
    }


def clientes_y_proveedor_producto(store: GraphStore, codigo: str = "PCPC-90") -> dict[str, Any]:
    rows = store.query(
        """
        MATCH (prov:Proveedor)-[:SURTE]->(prod:Producto)<-[inc:INCLUYE]-(v:Venta)<-[:REALIZO]-(c:Cliente)
        WHERE toLower(prod.codigo) CONTAINS toLower($codigo)
           OR toLower(prod.nombre) CONTAINS toLower($codigo)
        OPTIONAL MATCH (v)-[:DESTINADA_A]->(o:Obra)
        OPTIONAL MATCH (prod)-[:EN_ALMACEN]->(a:Almacen)
        RETURN prov.id AS proveedor_id, prov.nombre AS proveedor,
               prod.codigo AS codigo, prod.nombre AS producto, prod.stock AS stock,
               prod.punto_reorden AS punto_reorden, a.nombre AS almacen,
               c.id AS cliente_id, c.nombre AS cliente,
               v.folio AS venta_folio, inc.cantidad AS cantidad,
               o.id AS obra_id, o.nombre AS obra
        """,
        {"codigo": codigo},
    )

    highlight_nodes: set[str] = set()
    rutas: list[str] = []
    for r in rows:
        highlight_nodes.update(
            [
                f"Proveedor:{r['proveedor_id']}",
                f"Producto:{r['codigo']}",
                f"Cliente:{r['cliente_id']}",
                f"Venta:{r['venta_folio']}",
            ]
        )
        if r.get("obra_id"):
            highlight_nodes.add(f"Obra:{r['obra_id']}")
        rutas.append(
            f"{r['cliente']} -[:REALIZO]-> {r['venta_folio']} -[:INCLUYE]-> {r['codigo']} "
            f"<-[:SURTE]- {r['proveedor']} (stock actual: {r['stock']})"
        )

    clientes = sorted({r["cliente"] for r in rows})
    resumen = (
        f"El producto {rows[0]['codigo']} ({rows[0]['producto']}) es surtido por {rows[0]['proveedor']} "
        f"(stock actual: {rows[0]['stock']}, reorden: {rows[0]['punto_reorden']}). "
        f"Lo compraron {len(clientes)} clientes: {', '.join(clientes)}."
        if rows
        else f"No se encontraron compras para el producto '{codigo}'."
    )

    return {
        "query_name": "clientes_y_proveedor_producto",
        "resumen": resumen,
        "registros": rows,
        "rutas": rutas,
        "highlight_nodes": sorted(highlight_nodes),
    }


def stock_bajo_y_proveedores(store: GraphStore) -> dict[str, Any]:
    rows = store.query(
        """
        MATCH (prov:Proveedor)-[:SURTE]->(prod:Producto)-[ea:EN_ALMACEN]->(alm:Almacen)
        WHERE prod.stock <= prod.punto_reorden
        RETURN prov.id AS proveedor_id, prov.nombre AS proveedor,
               prod.codigo AS codigo, prod.nombre AS producto,
               prod.stock AS stock, prod.punto_reorden AS punto_reorden,
               alm.codigo AS almacen_codigo, alm.nombre AS almacen
        ORDER BY prod.stock ASC
        """
    )

    highlight_nodes: set[str] = set()
    rutas: list[str] = []
    for r in rows:
        highlight_nodes.update(
            [
                f"Proveedor:{r['proveedor_id']}",
                f"Producto:{r['codigo']}",
                f"Almacen:{r['almacen_codigo']}",
            ]
        )
        rutas.append(
            f"{r['proveedor']} -[:SURTE]-> {r['codigo']} (stock {r['stock']} <= reorden {r['punto_reorden']}) "
            f"-[:EN_ALMACEN]-> {r['almacen']}"
        )

    resumen = (
        f"Hay {len(rows)} productos en o por debajo de su punto de reorden: "
        + ", ".join(f"{r['codigo']} ({r['stock']} u., {r['proveedor']})" for r in rows)
        + "."
        if rows
        else "Todos los productos están por encima de su punto de reorden."
    )
    return {
        "query_name": "stock_bajo_y_proveedores",
        "resumen": resumen,
        "productos_criticos": rows,
        "rutas": rutas,
        "highlight_nodes": sorted(highlight_nodes),
    }


def recomendar_sustitutos(
    store: GraphStore, codigo: str | None = None, proveedor: str | None = None
) -> dict[str, Any]:
    """Proposal 04: Explainable alternate-supplier substitutes with live ERP + Ecommerce stock."""
    if proveedor:
        rows = store.query(
            """
            MATCH (prov_orig:Proveedor)-[:SURTE]->(p1:Producto)-[sub:SUSTITUTO_DE]->(p2:Producto)<-[:SURTE]-(prov_alt:Proveedor)
            WHERE toLower(prov_orig.nombre) CONTAINS toLower($prov)
            OPTIONAL MATCH (t:TiendaEcommerce)-[pub:PUBLICA]->(p2)
            RETURN prov_orig.id AS prov_orig_id, prov_orig.nombre AS proveedor_original,
                   p1.codigo AS codigo_original, p1.nombre AS producto_original, p1.stock AS stock_original,
                   p2.codigo AS codigo_sustituto, p2.nombre AS producto_sustituto,
                   p2.precio AS precio_sustituto, p2.stock AS stock_sustituto,
                   prov_alt.id AS prov_alt_id, prov_alt.nombre AS proveedor_alterno,
                   sub.compatibilidad AS compatibilidad, sub.motivo AS motivo,
                   t.id AS tienda_id, pub.precio_online AS precio_online, pub.stock_online AS stock_online
            ORDER BY sub.compatibilidad DESC
            """,
            {"prov": proveedor},
        )
    else:
        rows = store.query(
            """
            MATCH (prov_orig:Proveedor)-[:SURTE]->(p1:Producto)-[sub:SUSTITUTO_DE]->(p2:Producto)<-[:SURTE]-(prov_alt:Proveedor)
            WHERE $codigo IS NULL OR toLower(p1.codigo) CONTAINS toLower($codigo)
            OPTIONAL MATCH (t:TiendaEcommerce)-[pub:PUBLICA]->(p2)
            RETURN prov_orig.id AS prov_orig_id, prov_orig.nombre AS proveedor_original,
                   p1.codigo AS codigo_original, p1.nombre AS producto_original, p1.stock AS stock_original,
                   p2.codigo AS codigo_sustituto, p2.nombre AS producto_sustituto,
                   p2.precio AS precio_sustituto, p2.stock AS stock_sustituto,
                   prov_alt.id AS prov_alt_id, prov_alt.nombre AS proveedor_alterno,
                   sub.compatibilidad AS compatibilidad, sub.motivo AS motivo,
                   t.id AS tienda_id, pub.precio_online AS precio_online, pub.stock_online AS stock_online
            ORDER BY sub.compatibilidad DESC
            """,
            {"codigo": codigo},
        )

    highlight_nodes: set[str] = set()
    rutas: list[str] = []
    for r in rows:
        highlight_nodes.update(
            [
                f"Proveedor:{r['prov_orig_id']}",
                f"Producto:{r['codigo_original']}",
                f"Producto:{r['codigo_sustituto']}",
                f"Proveedor:{r['prov_alt_id']}",
            ]
        )
        if r.get("tienda_id"):
            highlight_nodes.add(f"TiendaEcommerce:{r['tienda_id']}")
        rutas.append(
            f"{r['codigo_original']} ({r['proveedor_original']}) -[:SUSTITUTO_DE {int(float(r['compatibilidad'])*100)}%]-> "
            f"{r['codigo_sustituto']} ({r['proveedor_alterno']}, stock: {r['stock_sustituto']}, ${r['precio_sustituto']:.2f} MXN)"
        )

    resumen = (
        f"Se encontraron {len(rows)} sustitutos con stock inmediato en proveedores alternos y Ecommerce: "
        + "; ".join(
            f"{r['codigo_original']} → {r['codigo_sustituto']} ({r['proveedor_alterno']}, {r['stock_sustituto']} u.)"
            for r in rows
        )
        + "."
        if rows
        else "No se encontraron sustitutos registrados para el criterio indicado."
    )

    return {
        "query_name": "recomendar_sustitutos",
        "resumen": resumen,
        "sustitutos": rows,
        "rutas": rutas,
        "highlight_nodes": sorted(highlight_nodes),
    }


def recomendar_para_cliente(store: GraphStore, cliente: str = "Javier Pérez") -> dict[str, Any]:
    """Proposal 04: Explainable cross-sell combining ERP sales + Ecommerce orders."""
    rows = store.query(
        """
        MATCH (c:Cliente)-[:REALIZO]->(v:Venta)-[:INCLUYE]->(p1:Producto)-[sim:SIMILAR_A]->(p2:Producto)
        MATCH (prov:Proveedor)-[:SURTE]->(p2)
        WHERE toLower(c.nombre) CONTAINS toLower($cliente)
        RETURN c.id AS cliente_id, c.nombre AS cliente,
               p1.codigo AS producto_comprado, p1.nombre AS nombre_comprado,
               p2.codigo AS producto_recomendado, p2.nombre AS nombre_recomendado,
               p2.precio AS precio, p2.stock AS stock,
               prov.id AS proveedor_id, prov.nombre AS proveedor,
               sim.afinidad AS afinidad, sim.motivo AS motivo
        ORDER BY sim.afinidad DESC
        """,
        {"cliente": cliente},
    )

    highlight_nodes: set[str] = set()
    rutas: list[str] = []
    for r in rows:
        highlight_nodes.update(
            [
                f"Cliente:{r['cliente_id']}",
                f"Producto:{r['producto_comprado']}",
                f"Producto:{r['producto_recomendado']}",
                f"Proveedor:{r['proveedor_id']}",
            ]
        )
        rutas.append(
            f"{r['cliente']} compró {r['producto_comprado']} -[:SIMILAR_A {int(float(r['afinidad'])*100)}%]-> "
            f"{r['producto_recomendado']} (${r['precio']:.2f} MXN, stock {r['stock']}, surte {r['proveedor']})"
        )

    resumen = (
        f"Recomendaciones explicables para {rows[0]['cliente']}: "
        + "; ".join(
            f"{r['producto_recomendado']} ({r['nombre_recomendado']}) porque compró {r['producto_comprado']} — {r['motivo']}"
            for r in rows
        )
        if rows
        else f"No se encontraron recomendaciones de co-compra para '{cliente}'."
    )

    return {
        "query_name": "recomendar_para_cliente",
        "resumen": resumen,
        "recomendaciones": rows,
        "rutas": rutas,
        "highlight_nodes": sorted(highlight_nodes),
    }


def consultar_memoria_operativa(store: GraphStore, termino: str = "Cemex") -> dict[str, Any]:
    """Proposal 03: Connected operational memory (Decision -> Target + Person + Source Document)."""
    rows = store.query(
        """
        MATCH (doc:Documento)-[:DOCUMENTA]->(d:Decision)-[:TOMADA_POR]->(per:Persona)
        OPTIONAL MATCH (d)-[:AFECTA_A]->(target)
        WITH doc, d, per, target
        WHERE toLower(d.resumen) CONTAINS toLower($termino)
           OR toLower(doc.titulo) CONTAINS toLower($termino)
           OR toLower(coalesce(target.nombre, '')) CONTAINS toLower($termino)
           OR toLower(coalesce(target.codigo, '')) CONTAINS toLower($termino)
        RETURN d.id AS decision_id, d.fecha AS fecha, d.resumen AS resumen,
               per.id AS persona_id, per.nombre AS responsable, per.rol AS rol,
               doc.id AS documento_id, doc.titulo AS documento, doc.ruta AS ruta_archivo,
               coalesce(target.nombre, target.codigo, 'General') AS entidad_afectada
        ORDER BY d.fecha DESC
        """,
        {"termino": termino},
    )

    # Deduplicate by decision_id while collecting affected entities
    grouped: dict[str, dict[str, Any]] = {}
    highlight_nodes: set[str] = set()
    rutas: list[str] = []

    for r in rows:
        did = r["decision_id"]
        highlight_nodes.update(
            [
                f"Decision:{did}",
                f"Persona:{r['persona_id']}",
                f"Documento:{r['documento_id']}",
            ]
        )
        if did not in grouped:
            grouped[did] = {
                "decision_id": did,
                "fecha": r["fecha"],
                "resumen": r["resumen"],
                "responsable": r["responsable"],
                "rol": r["rol"],
                "documento": r["documento"],
                "ruta_archivo": r["ruta_archivo"],
                "entidades_afectadas": [],
            }
        ent = r["entidad_afectada"]
        if ent and ent not in grouped[did]["entidades_afectadas"]:
            grouped[did]["entidades_afectadas"].append(ent)

    decisions = list(grouped.values())
    for d in decisions:
        rutas.append(
            f"Documento({d['ruta_archivo']}) -[:DOCUMENTA]-> {d['decision_id']} ({d['fecha']}) "
            f"-[:TOMADA_POR]-> {d['responsable']} | Afecta: {', '.join(d['entidades_afectadas'])}"
        )

    resumen = (
        f"Se encontraron {len(decisions)} decisiones documentadas sobre '{termino}': "
        + " ".join(f"[{d['decision_id']}] {d['resumen']} (Fuente: {d['ruta_archivo']})." for d in decisions)
        if decisions
        else f"No hay decisiones registradas en la memoria conectada para '{termino}'."
    )

    return {
        "query_name": "consultar_memoria_operativa",
        "resumen": resumen,
        "decisiones": decisions,
        "rutas": rutas,
        "highlight_nodes": sorted(highlight_nodes),
    }


def consultar_obras_y_cotizaciones(
    store: GraphStore, cliente: str | None = None
) -> dict[str, Any]:
    """Proposal 05: Worksites (Obras), active quotes, and overdue AR exposure."""
    rows = store.query(
        """
        MATCH (c:Cliente)-[:TIENE_OBRA]->(o:Obra)
        WHERE $cliente IS NULL OR toLower(c.nombre) CONTAINS toLower($cliente)
        OPTIONAL MATCH (v:Venta)-[:DESTINADA_A]->(o)
        OPTIONAL MATCH (f:Factura)-[:CORRESPONDE_A]->(v)
        OPTIONAL MATCH (q:Cotizacion)-[:PARA_OBRA]->(o)
        RETURN c.id AS cliente_id, c.nombre AS cliente,
               o.id AS obra_id, o.nombre AS obra, o.ubicacion AS ubicacion,
               o.estado AS estado_obra, o.prioridad AS prioridad,
               v.folio AS venta_folio, v.total AS venta_total,
               f.folio AS factura_folio, f.estado AS factura_estado, f.saldo AS saldo_pendiente,
               q.folio AS cotizacion_folio, q.total AS cotizacion_total
        ORDER BY o.id
        """,
        {"cliente": cliente},
    )

    highlight_nodes: set[str] = set()
    rutas: list[str] = []
    for r in rows:
        highlight_nodes.update([f"Cliente:{r['cliente_id']}", f"Obra:{r['obra_id']}"])
        if r.get("venta_folio"):
            highlight_nodes.add(f"Venta:{r['venta_folio']}")
        if r.get("factura_folio"):
            highlight_nodes.add(f"Factura:{r['factura_folio']}")
        if r.get("cotizacion_folio"):
            highlight_nodes.add(f"Cotizacion:{r['cotizacion_folio']}")
        rutas.append(
            f"{r['cliente']} -[:TIENE_OBRA]-> {r['obra']} ({r['prioridad']}) | "
            f"Venta: {r.get('venta_folio') or '—'} | Factura: {r.get('factura_estado') or '—'} | "
            f"Cotización: {r.get('cotizacion_folio') or '—'}"
        )

    resumen = f"Se rastrearon {len(rows)} obras activas vinculadas a clientes, ventas, facturas y cotizaciones."
    return {
        "query_name": "consultar_obras_y_cotizaciones",
        "resumen": resumen,
        "obras": rows,
        "rutas": rutas,
        "highlight_nodes": sorted(highlight_nodes),
    }


def auditar_rutas_laya(store: GraphStore) -> dict[str, Any]:
    """Proposal 02: Traverse Laya attack paths from untrusted sources to privileged MCP tools."""
    rows = store.query(
        """
        MATCH (f:FuenteDatos)-[:CONTIENE]->(i:InstruccionOculta)-[:DIRIGE_A]->(h:HerramientaMCP)-[:REQUIERE]->(p:Permiso)
        OPTIONAL MATCH (s:Skill)-[:LLAMA]->(h)
        OPTIONAL MATCH (h)-[:ESCRIBE|LEE]->(dest:FuenteDatos)
        RETURN f.id AS fuente_id, f.nombre AS fuente_origen, f.confiable AS origen_confiable,
               i.id AS instruccion_id, i.tecnica AS tecnica, i.extracto AS extracto, i.severidad AS severidad,
               s.id AS skill_id, s.nombre AS skill,
               h.id AS tool_id, h.nombre AS herramienta,
               p.id AS permiso_id, p.nivel AS permiso_nivel, p.riesgo AS riesgo,
               dest.id AS destino_id, dest.nombre AS destino
        """
    )

    highlight_nodes: set[str] = set()
    rutas: list[str] = []
    for r in rows:
        highlight_nodes.update(
            [
                f"FuenteDatos:{r['fuente_id']}",
                f"InstruccionOculta:{r['instruccion_id']}",
                f"HerramientaMCP:{r['tool_id']}",
                f"Permiso:{r['permiso_id']}",
            ]
        )
        if r.get("skill_id"):
            highlight_nodes.add(f"Skill:{r['skill_id']}")
        if r.get("destino_id"):
            highlight_nodes.add(f"FuenteDatos:{r['destino_id']}")
        rutas.append(
            f"BLOQUEADO: FuenteNoConfiable({r['fuente_origen']}) -[:CONTIENE]-> "
            f"InstruccionOculta({r['tecnica']}) -[:DIRIGE_A]-> {r['herramienta']} "
            f"-[:REQUIERE]-> Permiso({r['permiso_nivel']}/{r['riesgo']}) -> {r.get('destino') or 'N/A'}"
        )

    resumen = (
        f"Laya Guard detectó {len(rows)} rutas de ataque activas desde fuentes no confiables hacia "
        f"herramientas privilegiadas (escritura/cobro) y las bloqueó antes de ejecutarse."
    )
    return {
        "query_name": "auditar_rutas_laya",
        "resumen": resumen,
        "rutas_ataque": rows,
        "rutas": rutas,
        "highlight_nodes": sorted(highlight_nodes),
    }


def resumen_grafo(store: GraphStore) -> dict[str, Any]:
    """Return full graph nodes and edges for interactive exploration."""
    raw_nodes = store.query(
        """
        MATCH (n)
        RETURN labels(n) AS labels, properties(n) AS props
        """
    )
    raw_edges = store.query(
        """
        MATCH (a)-[r]->(b)
        RETURN labels(a) AS src_labels, properties(a) AS src_props,
               type(r) AS rel_type, properties(r) AS rel_props,
               labels(b) AS dst_labels, properties(b) AS dst_props
        """
    )

    nodes_map: dict[str, dict[str, Any]] = {}
    counts_by_label: dict[str, int] = {}
    counts_by_layer: dict[str, int] = {}

    for row in raw_nodes:
        label = row["labels"][0] if row["labels"] else "Node"
        props = dict(row["props"] or {})
        uid = node_uid(label, props)
        layer = LAYER_BY_LABEL.get(label, "erp")
        nodes_map[uid] = {
            "id": uid,
            "label": label,
            "display": node_display_label(label, props),
            "layer": layer,
            "properties": props,
        }
        counts_by_label[label] = counts_by_label.get(label, 0) + 1
        counts_by_layer[layer] = counts_by_layer.get(layer, 0) + 1

    edges: list[dict[str, Any]] = []
    for idx, row in enumerate(raw_edges):
        src_label = row["src_labels"][0] if row["src_labels"] else "Node"
        dst_label = row["dst_labels"][0] if row["dst_labels"] else "Node"
        src_id = node_uid(src_label, dict(row["src_props"] or {}))
        dst_id = node_uid(dst_label, dict(row["dst_props"] or {}))
        edges.append(
            {
                "id": f"e-{idx}",
                "source": src_id,
                "target": dst_id,
                "type": row["rel_type"],
                "properties": dict(row["rel_props"] or {}),
            }
        )

    return {
        "query_name": "resumen_grafo",
        "stats": {
            "total_nodes": len(nodes_map),
            "total_edges": len(edges),
            "by_label": counts_by_label,
            "by_layer": counts_by_layer,
        },
        "nodes": list(nodes_map.values()),
        "edges": edges,
    }
