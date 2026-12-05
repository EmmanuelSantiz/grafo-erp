"""Build the unified persistent Relate graph store (`data/grafo_erp.rl`).

Combines all 5 layers into a single inspectable embedded graph:
  1. ERP Core (Suppliers, Products, Warehouses, Sales, Purchase Orders, Invoices/AR, Deliveries)
  2. Worksites & Quotes (Obras, Cotizaciones)
  3. Ecommerce & Explainable Recommendations (TiendaEcommerce, PedidoOnline, SIMILAR_A, SUSTITUTO_DE)
  4. Connected Operational Memory (Decisiones, Documentos, Personas)
  5. Laya Guard Security Graph (Agente, Skill, HerramientaMCP, Permiso, FuenteDatos, InstruccionOculta)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import relate

from grafo_erp.config import get_settings
from grafo_erp.ingest.mysql_reader import read_erp_mysql_snapshot


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def build_graph(
    db_path: Path | None = None,
    sources_dir: Path | None = None,
    source_mode: str = "snapshot",
) -> dict[str, Any]:
    """Build or rebuild the persistent Relate `.rl` database cleanly."""
    settings = get_settings()
    target_db = Path(db_path) if db_path else settings.db_path
    src_dir = Path(sources_dir) if sources_dir else settings.sources_dir

    target_db.parent.mkdir(parents=True, exist_ok=True)
    # Remove old store files so rebuilds are deterministic and clean
    for candidate in [
        target_db,
        target_db.with_suffix(target_db.suffix + "-wal"),
        target_db.with_suffix(target_db.suffix + "-shm"),
    ]:
        if candidate.exists():
            candidate.unlink()

    if source_mode == "mysql":
        erp_data = read_erp_mysql_snapshot()
    else:
        erp_data = _load_json(src_dir / "erp_seed_snapshot.json")

    ecom_data = _load_json(src_dir / "ecommerce_snapshot.json")
    mem_data = _load_json(src_dir / "memoria_operativa.json")
    laya_data = _load_json(src_dir / "laya_policy_graph.json")

    db = relate.connect(str(target_db))
    try:
        _ingest_erp(db, erp_data)
        _ingest_ecommerce(db, ecom_data)
        _ingest_memory(db, mem_data)
        _ingest_laya(db, laya_data)
        db.commit()

        node_count = list(db.execute("MATCH (n) RETURN count(n) AS total"))[0]["total"]
        rel_count = list(db.execute("MATCH ()-[r]->() RETURN count(r) AS total"))[0]["total"]
    finally:
        db.close()

    return {
        "db_path": str(target_db),
        "source_mode": source_mode,
        "nodes": int(node_count),
        "relationships": int(rel_count),
    }


def _ingest_erp(db: relate.Connection, data: dict[str, Any]) -> None:
    for w in data.get("warehouses", []):
        db.execute(
            "CREATE (:Almacen {codigo: $code, nombre: $name, tipo: $type, ubicacion: $location})",
            w,
        )

    for c in data.get("categories", []):
        db.execute(
            "CREATE (:Categoria {id: $id, nombre: $name, descripcion: $description})",
            c,
        )

    for s in data.get("suppliers", []):
        db.execute(
            """
            CREATE (:Proveedor {
                id: $id, nombre: $name, razon_social: $legal_name,
                dias_credito: $credit_days, dias_entrega: $lead_time_days, nivel: $tier
            })
            """,
            s,
        )

    for p in data.get("products", []):
        db.execute(
            """
            CREATE (:Producto {
                codigo: $codigo, nombre: $name, precio: $unit_price, costo: $cost,
                stock: $stock, stock_minimo: $min_stock, punto_reorden: $reorder_point
            })
            """,
            p,
        )
        db.execute(
            """
            MATCH (prov:Proveedor {id: $supplier_id}), (prod:Producto {codigo: $codigo})
            CREATE (prov)-[:SURTE {costo: $cost}]->(prod)
            """,
            p,
        )
        db.execute(
            """
            MATCH (prod:Producto {codigo: $codigo}), (cat:Categoria {id: $category_id})
            CREATE (prod)-[:PERTENECE_A]->(cat)
            """,
            p,
        )
        db.execute(
            """
            MATCH (prod:Producto {codigo: $codigo}), (alm:Almacen {codigo: $warehouse_code})
            CREATE (prod)-[:EN_ALMACEN {stock: $stock, punto_reorden: $reorder_point}]->(alm)
            """,
            p,
        )

    for c in data.get("customers", []):
        db.execute(
            """
            CREATE (:Cliente {
                id: $id, nombre: $name, segmento: $segment,
                limite_credito: $credit_limit, telefono: $phone_masked
            })
            """,
            c,
        )

    for o in data.get("worksites", []):
        db.execute(
            """
            CREATE (:Obra {
                id: $id, nombre: $name, ubicacion: $location,
                estado: $status, prioridad: $priority
            })
            """,
            o,
        )
        db.execute(
            """
            MATCH (c:Cliente {id: $customer_id}), (o:Obra {id: $id})
            CREATE (c)-[:TIENE_OBRA]->(o)
            """,
            o,
        )

    for sale in data.get("sales", []):
        db.execute(
            """
            CREATE (:Venta {
                folio: $folio, fecha: $date, estado: $status,
                metodo_pago: $payment_method, total: $total
            })
            """,
            sale,
        )
        db.execute(
            """
            MATCH (c:Cliente {id: $customer_id}), (v:Venta {folio: $folio})
            CREATE (c)-[:REALIZO]->(v)
            """,
            sale,
        )
        if sale.get("worksite_id"):
            db.execute(
                """
                MATCH (v:Venta {folio: $folio}), (o:Obra {id: $worksite_id})
                CREATE (v)-[:DESTINADA_A]->(o)
                """,
                sale,
            )
        for item in sale.get("items", []):
            db.execute(
                """
                MATCH (v:Venta {folio: $folio}), (p:Producto {codigo: $codigo})
                CREATE (v)-[:INCLUYE {cantidad: $quantity, subtotal: $total}]->(p)
                """,
                {"folio": sale["folio"], **item},
            )
        inv = sale.get("invoice")
        if inv:
            db.execute(
                """
                CREATE (:Factura {
                    folio: $folio, estado: $status, saldo: $balance, vencimiento: $due_date
                })
                """,
                inv,
            )
            db.execute(
                """
                MATCH (f:Factura {folio: $inv_folio}), (v:Venta {folio: $sale_folio})
                CREATE (f)-[:CORRESPONDE_A]->(v)
                """,
                {"inv_folio": inv["folio"], "sale_folio": sale["folio"]},
            )
        deliv = sale.get("delivery")
        if deliv:
            db.execute(
                """
                CREATE (:Entrega {id: $id, estado: $status, direccion: $address})
                """,
                deliv,
            )
            db.execute(
                """
                MATCH (e:Entrega {id: $deliv_id}), (v:Venta {folio: $sale_folio})
                CREATE (e)-[:ENTREGA_DE]->(v)
                """,
                {"deliv_id": deliv["id"], "sale_folio": sale["folio"]},
            )
            if sale.get("worksite_id"):
                db.execute(
                    """
                    MATCH (e:Entrega {id: $deliv_id}), (o:Obra {id: $worksite_id})
                    CREATE (e)-[:ENTREGADA_EN]->(o)
                    """,
                    {"deliv_id": deliv["id"], "worksite_id": sale["worksite_id"]},
                )

    for quote in data.get("quotes", []):
        db.execute(
            """
            CREATE (:Cotizacion {
                folio: $folio, estado: $status, vigencia: $valid_until, total: $total
            })
            """,
            quote,
        )
        db.execute(
            """
            MATCH (c:Cliente {id: $customer_id}), (q:Cotizacion {folio: $folio})
            CREATE (c)-[:RECIBIO_COTIZACION]->(q)
            """,
            quote,
        )
        if quote.get("worksite_id"):
            db.execute(
                """
                MATCH (q:Cotizacion {folio: $folio}), (o:Obra {id: $worksite_id})
                CREATE (q)-[:PARA_OBRA]->(o)
                """,
                quote,
            )
        for item in quote.get("items", []):
            db.execute(
                """
                MATCH (q:Cotizacion {folio: $folio}), (p:Producto {codigo: $codigo})
                CREATE (q)-[:COTIZA {cantidad: $quantity, subtotal: $total}]->(p)
                """,
                {"folio": quote["folio"], **item},
            )

    for po in data.get("purchase_orders", []):
        db.execute(
            """
            CREATE (:OrdenCompra {folio: $folio, estado: $status, total: $total})
            """,
            po,
        )
        db.execute(
            """
            MATCH (prov:Proveedor {id: $supplier_id}), (oc:OrdenCompra {folio: $folio})
            CREATE (prov)-[:RECIBE_ORDEN]->(oc)
            """,
            po,
        )
        for item in po.get("items", []):
            db.execute(
                """
                MATCH (oc:OrdenCompra {folio: $folio}), (p:Producto {codigo: $codigo})
                CREATE (oc)-[:PIDE {cantidad: $quantity, costo: $cost}]->(p)
                """,
                {"folio": po["folio"], **item},
            )


def _ingest_ecommerce(db: relate.Connection, data: dict[str, Any]) -> None:
    store = data.get("store")
    if store:
        db.execute(
            "CREATE (:TiendaEcommerce {id: $id, nombre: $name, slug: $slug, moneda: $currency})",
            store,
        )
        for listing in data.get("online_listings", []):
            db.execute(
                """
                MATCH (t:TiendaEcommerce {id: $store_id}), (p:Producto {codigo: $codigo})
                CREATE (t)-[:PUBLICA {precio_online: $price_online, stock_online: $stock_online}]->(p)
                """,
                {"store_id": store["id"], **listing},
            )

    for order in data.get("online_orders", []):
        db.execute(
            """
            CREATE (:PedidoOnline {
                folio: $order_number, estado: $status,
                pasarela: $payment_provider, total: $total
            })
            """,
            order,
        )
        db.execute(
            """
            MATCH (c:Cliente {id: $customer_id}), (po:PedidoOnline {folio: $order_number})
            CREATE (c)-[:COMPRO_ONLINE]->(po)
            """,
            order,
        )
        for item in order.get("items", []):
            db.execute(
                """
                MATCH (po:PedidoOnline {folio: $order_number}), (p:Producto {codigo: $codigo})
                CREATE (po)-[:INCLUYE {cantidad: $qty}]->(p)
                """,
                {"order_number": order["order_number"], **item},
            )

    for sub in data.get("substitutes", []):
        db.execute(
            """
            MATCH (p1:Producto {codigo: $from_codigo}), (p2:Producto {codigo: $to_codigo})
            CREATE (p1)-[:SUSTITUTO_DE {compatibilidad: $compatibility, motivo: $motivo}]->(p2)
            """,
            sub,
        )

    for co in data.get("co_purchases", []):
        db.execute(
            """
            MATCH (p1:Producto {codigo: $from_codigo}), (p2:Producto {codigo: $to_codigo})
            CREATE (p1)-[:SIMILAR_A {afinidad: $affinity, motivo: $motivo}]->(p2)
            """,
            co,
        )


def _ingest_memory(db: relate.Connection, data: dict[str, Any]) -> None:
    for per in data.get("people", []):
        db.execute("CREATE (:Persona {id: $id, nombre: $name, rol: $role})", per)

    for doc in data.get("documents", []):
        db.execute(
            "CREATE (:Documento {id: $id, titulo: $title, ruta: $path, tipo: $doc_type})",
            doc,
        )

    for dec in data.get("decisions", []):
        db.execute(
            "CREATE (:Decision {id: $id, fecha: $date, resumen: $summary})",
            dec,
        )
        db.execute(
            """
            MATCH (d:Decision {id: $id}), (p:Persona {id: $person_id})
            CREATE (d)-[:TOMADA_POR]->(p)
            """,
            dec,
        )
        db.execute(
            """
            MATCH (doc:Documento {id: $document_id}), (d:Decision {id: $id})
            CREATE (doc)-[:DOCUMENTA]->(d)
            """,
            dec,
        )
        if dec.get("affects_supplier"):
            db.execute(
                """
                MATCH (d:Decision {id: $id}), (s:Proveedor {id: $affects_supplier})
                CREATE (d)-[:AFECTA_A]->(s)
                """,
                dec,
            )
        if dec.get("affects_product"):
            db.execute(
                """
                MATCH (d:Decision {id: $id}), (p:Producto {codigo: $affects_product})
                CREATE (d)-[:AFECTA_A]->(p)
                """,
                dec,
            )
        if dec.get("affects_worksite"):
            db.execute(
                """
                MATCH (d:Decision {id: $id}), (o:Obra {id: $affects_worksite})
                CREATE (d)-[:AFECTA_A]->(o)
                """,
                dec,
            )


def _ingest_laya(db: relate.Connection, data: dict[str, Any]) -> None:
    agent = data["agent"]
    db.execute(
        "CREATE (:Agente {id: $id, nombre: $name, descripcion: $description})",
        agent,
    )

    for perm in data.get("permissions", []):
        db.execute(
            """
            CREATE (:Permiso {
                id: $id, nivel: $nivel, riesgo: $risk,
                requiere_confirmacion: $requires_confirmation
            })
            """,
            perm,
        )

    for src in data.get("data_sources", []):
        db.execute(
            """
            CREATE (:FuenteDatos {
                id: $id, nombre: $name, tipo: $kind, confiable: $trusted
            })
            """,
            src,
        )

    for skill in data.get("skills", []):
        db.execute(
            "CREATE (:Skill {id: $id, nombre: $name, descripcion: $description})",
            skill,
        )
        db.execute(
            """
            MATCH (a:Agente {id: $agent_id}), (s:Skill {id: $skill_id})
            CREATE (a)-[:USA]->(s)
            """,
            {"agent_id": agent["id"], "skill_id": skill["id"]},
        )

    for tool in data.get("mcp_tools", []):
        db.execute(
            "CREATE (:HerramientaMCP {id: $id, nombre: $name, modo: $mode})",
            tool,
        )
        db.execute(
            """
            MATCH (s:Skill {id: $skill_id}), (t:HerramientaMCP {id: $id})
            CREATE (s)-[:LLAMA]->(t)
            """,
            tool,
        )
        db.execute(
            """
            MATCH (t:HerramientaMCP {id: $id}), (p:Permiso {id: $permission_id})
            CREATE (t)-[:REQUIERE]->(p)
            """,
            tool,
        )
        rel_type = "ESCRIBE" if tool.get("mode") == "ESCRIBE" else "LEE"
        db.execute(
            f"""
            MATCH (t:HerramientaMCP {{id: $id}}), (f:FuenteDatos {{id: $target_source}})
            CREATE (t)-[:{rel_type}]->(f)
            """,
            tool,
        )

    for inj in data.get("sample_hidden_instructions", []):
        db.execute(
            """
            CREATE (:InstruccionOculta {
                id: $id, tecnica: $technique, extracto: $excerpt, severidad: $severity
            })
            """,
            inj,
        )
        db.execute(
            """
            MATCH (f:FuenteDatos {id: $source_id}), (i:InstruccionOculta {id: $id})
            CREATE (f)-[:CONTIENE]->(i)
            """,
            inj,
        )
        db.execute(
            """
            MATCH (i:InstruccionOculta {id: $id}), (t:HerramientaMCP {id: $target_tool_id})
            CREATE (i)-[:DIRIGE_A]->(t)
            """,
            inj,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the persistent GrafoERP Relate store.")
    parser.add_argument(
        "--source",
        choices=["snapshot", "mysql"],
        default="snapshot",
        help="Data source: 'snapshot' (sanitized offline test data) or 'mysql' (live read-only ERP).",
    )
    parser.add_argument("--db-path", default=None, help="Optional override path for .rl file.")
    args = parser.parse_args()

    stats = build_graph(
        db_path=Path(args.db_path) if args.db_path else None,
        source_mode=args.source,
    )
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
