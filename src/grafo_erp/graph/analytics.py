"""Advanced graph analytics, failure-cascade simulation, read-only Cypher playground, and GraphML/JSON export."""
from __future__ import annotations

import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

from grafo_erp.graph.allowlist import resumen_grafo
from grafo_erp.graph.store import GraphStore

WRITE_CYPHER_RE = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|CALL|FOREACH|LOAD|ALTER|INSERT)\b",
    re.I,
)


class ReadOnlyViolationError(ValueError):
    """Raised when a Playground Cypher query attempts a write or mutation."""


def compute_graph_metrics(store: GraphStore) -> dict[str, Any]:
    """Compute structural metrics directly from the persistent Relate `.rl` store."""
    summary = resumen_grafo(store)
    nodes = summary["nodes"]
    edges = summary["edges"]

    n = len(nodes)
    e = len(edges)
    density = round(e / (n * (n - 1)), 4) if n > 1 else 0.0
    avg_degree = round((2 * e) / n, 2) if n > 0 else 0.0

    # Degree per node & orphan detection
    degree: dict[str, int] = {node["id"]: 0 for node in nodes}
    edges_by_type: dict[str, int] = {}
    for edge in edges:
        rel_type = edge["type"]
        edges_by_type[rel_type] = edges_by_type.get(rel_type, 0) + 1
        if edge["source"] in degree:
            degree[edge["source"]] += 1
        if edge["target"] in degree:
            degree[edge["target"]] += 1

    orphan_ids = [nid for nid, deg in degree.items() if deg == 0]

    top_hub = None
    if nodes:
        best_id = max(degree, key=lambda k: degree[k])
        best_node = next((nd for nd in nodes if nd["id"] == best_id), None)
        if best_node:
            top_hub = {
                "id": best_node["id"],
                "label": best_node["label"],
                "display": best_node["display"],
                "degree": degree[best_id],
            }

    return {
        "total_nodes": n,
        "total_edges": e,
        "orphan_nodes": len(orphan_ids),
        "orphan_node_ids": orphan_ids,
        "density": density,
        "avg_degree": avg_degree,
        "nodes_by_label": dict(sorted(summary["stats"]["by_label"].items(), key=lambda kv: -kv[1])),
        "edges_by_type": dict(sorted(edges_by_type.items(), key=lambda kv: -kv[1])),
        "nodes_by_layer": summary["stats"]["by_layer"],
        "top_hub": top_hub,
    }


def simulate_supplier_failure(store: GraphStore, proveedor: str = "Cemex") -> dict[str, Any]:
    """Simulate removing/failing a supplier and compute multi-hop cascade waves + substitute mitigation."""
    all_suppliers = [
        r["nombre"]
        for r in store.query("MATCH (p:Proveedor) RETURN p.nombre AS nombre ORDER BY p.nombre")
    ]

    prov_rows = store.query(
        """
        MATCH (prov:Proveedor)
        WHERE toLower(prov.nombre) CONTAINS toLower($prov)
        RETURN prov.id AS id, prov.nombre AS nombre, prov.razon_social AS razon_social
        """,
        {"prov": proveedor},
    )
    if not prov_rows:
        return {
            "found": False,
            "proveedor": proveedor,
            "available_suppliers": all_suppliers,
            "resumen": f"No se encontró el proveedor '{proveedor}' en el grafo.",
            "waves": {"hop_0": [], "hop_1": [], "hop_2": [], "hop_3": [], "mitigation": []},
            "blast_radius": {},
        }

    prov = prov_rows[0]
    hop_0: set[str] = {f"Proveedor:{prov['id']}"}
    hop_1: set[str] = set()
    hop_2: set[str] = set()
    hop_3: set[str] = set()
    mitigation: set[str] = set()

    # Hop 1: Products supplied + Open Purchase Orders
    prod_rows = store.query(
        """
        MATCH (prov:Proveedor {id: $pid})-[:SURTE]->(prod:Producto)
        RETURN prod.codigo AS codigo, prod.nombre AS nombre, prod.stock AS stock
        """,
        {"pid": prov["id"]},
    )
    for r in prod_rows:
        hop_1.add(f"Producto:{r['codigo']}")

    po_rows = store.query(
        """
        MATCH (prov:Proveedor {id: $pid})-[:RECIBE_ORDEN]->(oc:OrdenCompra)
        RETURN oc.folio AS folio, oc.total AS total
        """,
        {"pid": prov["id"]},
    )
    for r in po_rows:
        hop_1.add(f"OrdenCompra:{r['folio']}")

    # Hop 2 & 3: Sales, Deliveries, Invoices, Clients, Worksites
    sales_rows = store.query(
        """
        MATCH (prov:Proveedor {id: $pid})-[:SURTE]->(prod:Producto)<-[:INCLUYE]-(v:Venta)<-[:REALIZO]-(c:Cliente)
        OPTIONAL MATCH (v)-[:DESTINADA_A]->(o:Obra)
        OPTIONAL MATCH (f:Factura)-[:CORRESPONDE_A]->(v)
        OPTIONAL MATCH (e:Entrega)-[:ENTREGA_DE]->(v)
        RETURN v.folio AS venta_folio, v.total AS venta_total,
               c.id AS cliente_id, c.nombre AS cliente,
               o.id AS obra_id, o.nombre AS obra,
               f.folio AS factura_folio, f.estado AS factura_estado,
               e.id AS entrega_id
        """,
        {"pid": prov["id"]},
    )
    ventas_vistas: set[str] = set()
    monto_ventas = 0.0
    clientes_afectados: set[str] = set()
    obras_afectadas: set[str] = set()
    facturas_afectadas: set[str] = set()

    for r in sales_rows:
        hop_2.add(f"Venta:{r['venta_folio']}")
        if r.get("entrega_id"):
            hop_2.add(f"Entrega:{r['entrega_id']}")
        hop_3.add(f"Cliente:{r['cliente_id']}")
        clientes_afectados.add(r["cliente"])
        if r.get("obra_id"):
            hop_3.add(f"Obra:{r['obra_id']}")
            obras_afectadas.add(r["obra"])
        if r.get("factura_folio"):
            hop_3.add(f"Factura:{r['factura_folio']}")
            facturas_afectadas.add(r["factura_folio"])
        if r["venta_folio"] not in ventas_vistas:
            ventas_vistas.add(r["venta_folio"])
            monto_ventas += float(r["venta_total"] or 0)

    # Hop 2 & 3: Quotes linked to supplier's products
    quote_rows = store.query(
        """
        MATCH (prov:Proveedor {id: $pid})-[:SURTE]->(prod:Producto)<-[:COTIZA]-(q:Cotizacion)<-[:RECIBIO_COTIZACION]-(c:Cliente)
        OPTIONAL MATCH (q)-[:PARA_OBRA]->(o:Obra)
        RETURN q.folio AS folio, q.total AS total,
               c.id AS cliente_id, c.nombre AS cliente,
               o.id AS obra_id, o.nombre AS obra
        """,
        {"pid": prov["id"]},
    )
    cotizaciones_vistas: set[str] = set()
    monto_cotizaciones = 0.0
    for r in quote_rows:
        hop_2.add(f"Cotizacion:{r['folio']}")
        hop_3.add(f"Cliente:{r['cliente_id']}")
        clientes_afectados.add(r["cliente"])
        if r.get("obra_id"):
            hop_3.add(f"Obra:{r['obra_id']}")
            obras_afectadas.add(r["obra"])
        if r["folio"] not in cotizaciones_vistas:
            cotizaciones_vistas.add(r["folio"])
            monto_cotizaciones += float(r["total"] or 0)

    # Mitigation: alternate-supplier substitutes via SUSTITUTO_DE
    sub_rows = store.query(
        """
        MATCH (prov:Proveedor {id: $pid})-[:SURTE]->(p1:Producto)-[s:SUSTITUTO_DE]->(p2:Producto)<-[:SURTE]-(alt:Proveedor)
        OPTIONAL MATCH (t:TiendaEcommerce)-[:PUBLICA]->(p2)
        RETURN p1.codigo AS original, p2.codigo AS sustituto, p2.nombre AS nombre_sustituto,
               p2.stock AS stock, p2.precio AS precio,
               alt.id AS alt_id, alt.nombre AS proveedor_alterno,
               s.compatibilidad AS compatibilidad, t.id AS tienda_id
        """,
        {"pid": prov["id"]},
    )
    for r in sub_rows:
        mitigation.add(f"Producto:{r['sustituto']}")
        mitigation.add(f"Proveedor:{r['alt_id']}")
        if r.get("tienda_id"):
            mitigation.add(f"TiendaEcommerce:{r['tienda_id']}")

    total_impacted = len(hop_0 | hop_1 | hop_2 | hop_3)
    resumen = (
        f"Caída simulada de {prov['nombre']}: impacta en cascada a {total_impacted} nodos "
        f"({len(prod_rows)} productos, {len(ventas_vistas)} ventas por ${monto_ventas:,.2f} MXN, "
        f"{len(cotizaciones_vistas)} cotizaciones por ${monto_cotizaciones:,.2f} MXN, "
        f"{len(clientes_afectados)} clientes, {len(obras_afectadas)} obras y {len(facturas_afectadas)} facturas). "
        f"Mitigación inmediata detectada: {len(sub_rows)} sustitutos en proveedores alternos."
    )

    return {
        "found": True,
        "proveedor": prov["nombre"],
        "available_suppliers": all_suppliers,
        "resumen": resumen,
        "waves": {
            "hop_0": sorted(hop_0),
            "hop_1": sorted(hop_1),
            "hop_2": sorted(hop_2),
            "hop_3": sorted(hop_3),
            "mitigation": sorted(mitigation),
        },
        "blast_radius": {
            "nodos_impactados": total_impacted,
            "productos": len(prod_rows),
            "ordenes_compra": len(po_rows),
            "ventas": len(ventas_vistas),
            "monto_ventas_mxn": round(monto_ventas, 2),
            "cotizaciones": len(cotizaciones_vistas),
            "monto_cotizaciones_mxn": round(monto_cotizaciones, 2),
            "clientes": len(clientes_afectados),
            "obras": len(obras_afectadas),
            "facturas": len(facturas_afectadas),
            "sustitutos_disponibles": len(sub_rows),
        },
        "sustitutos": sub_rows,
    }


def _serialize_cell(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [_serialize_cell(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _serialize_cell(v) for k, v in value.items()}
    # Relate Node / Relationship / Path objects
    if hasattr(value, "properties"):
        return dict(value.properties)
    return str(value)


def run_readonly_cypher(
    store: GraphStore, cypher: str, max_rows: int = 100
) -> dict[str, Any]:
    """Execute a human-authored read-only Cypher query against `data/grafo_erp.rl` for the Web Playground."""
    clean = (cypher or "").strip()
    if not clean:
        raise ValueError("La consulta Cypher no puede estar vacía.")

    match = WRITE_CYPHER_RE.search(clean)
    if match:
        raise ReadOnlyViolationError(
            f"Operación '{match.group(1).upper()}' bloqueada: el Playground es estrictamente de SOLO LECTURA."
        )

    started = time.perf_counter()
    raw_rows = store.query(clean)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)

    truncated = len(raw_rows) > max_rows
    sliced = raw_rows[:max_rows]
    columns = list(sliced[0].keys()) if sliced else []
    rows = [{col: _serialize_cell(r.get(col)) for col in columns} for r in sliced]

    return {
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "total_matched": len(raw_rows),
        "truncated": truncated,
        "elapsed_ms": elapsed_ms,
    }


def export_graphml(store: GraphStore) -> str:
    """Export the full Relate store as standards-compliant GraphML 1.0 XML (Gephi / Cytoscape / Neo4j)."""
    summary = resumen_grafo(store)

    ns = "http://graphml.graphdrawing.org/xmlns"
    ET.register_namespace("", ns)
    root = ET.Element(f"{{{ns}}}graphml")

    for key_id, target, attr_name, attr_type in [
        ("d_label", "node", "label", "string"),
        ("d_display", "node", "display", "string"),
        ("d_layer", "node", "layer", "string"),
        ("d_props", "node", "properties_json", "string"),
        ("e_type", "edge", "rel_type", "string"),
        ("e_props", "edge", "properties_json", "string"),
    ]:
        ET.SubElement(
            root,
            f"{{{ns}}}key",
            {
                "id": key_id,
                "for": target,
                "attr.name": attr_name,
                "attr.type": attr_type,
            },
        )

    graph_el = ET.SubElement(root, f"{{{ns}}}graph", {"id": "GrafoERP", "edgedefault": "directed"})

    for node in summary["nodes"]:
        n_el = ET.SubElement(graph_el, f"{{{ns}}}node", {"id": node["id"]})
        for k, v in [
            ("d_label", node["label"]),
            ("d_display", node["display"]),
            ("d_layer", node["layer"]),
            ("d_props", json.dumps(node["properties"], ensure_ascii=False)),
        ]:
            d = ET.SubElement(n_el, f"{{{ns}}}data", {"key": k})
            d.text = str(v)

    for edge in summary["edges"]:
        e_el = ET.SubElement(
            graph_el,
            f"{{{ns}}}edge",
            {"id": edge["id"], "source": edge["source"], "target": edge["target"]},
        )
        d_type = ET.SubElement(e_el, f"{{{ns}}}data", {"key": "e_type"})
        d_type.text = edge["type"]
        if edge.get("properties"):
            d_props = ET.SubElement(e_el, f"{{{ns}}}data", {"key": "e_props"})
            d_props.text = json.dumps(edge["properties"], ensure_ascii=False)

    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


def export_json(store: GraphStore) -> dict[str, Any]:
    """Export the full Relate store as structured JSON with structural metrics."""
    summary = resumen_grafo(store)
    metrics = compute_graph_metrics(store)
    return {
        "metadata": {
            "project": "GrafoERP",
            "engine": "relate-db",
            "store_path": str(store.db_path),
            "exported_at": datetime.now(timezone.utc).isoformat(),
        },
        "metrics": metrics,
        "nodes": summary["nodes"],
        "edges": summary["edges"],
    }
