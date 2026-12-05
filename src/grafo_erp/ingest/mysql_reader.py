"""Strictly read-only MySQL snapshot reader for ERP (constructora) and Ecommerce (multitienda).

Safety guarantee:
- Opens every session with `SET SESSION TRANSACTION READ ONLY`.
- Only executes `SELECT` queries — never modifies the live ERP or Ecommerce database.
"""
from __future__ import annotations

import os
from decimal import Decimal
from typing import Any

import pymysql
import pymysql.cursors


def _clean_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        k: (float(v) if isinstance(v, Decimal) else str(v) if hasattr(v, "isoformat") else v)
        for k, v in row.items()
    }


def _connect_readonly(prefix: str) -> pymysql.Connection:
    conn = pymysql.connect(
        host=os.getenv(f"{prefix}_MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv(f"{prefix}_MYSQL_PORT", "3306")),
        user=os.getenv(f"{prefix}_MYSQL_USER", "root"),
        password=os.getenv(f"{prefix}_MYSQL_PASSWORD", ""),
        database=os.getenv(f"{prefix}_MYSQL_DATABASE", ""),
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
        charset="utf8mb4",
        connect_timeout=5,
    )
    with conn.cursor() as cur:
        cur.execute("SET SESSION TRANSACTION READ ONLY")
    return conn


def read_erp_mysql_snapshot() -> dict[str, Any]:
    """Read core entities from live ERP MySQL (`constructora`) in strict read-only mode."""
    conn = _connect_readonly("ERP")
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT code, name, type, COALESCE(location, '') AS location FROM warehouses WHERE active = 1")
            warehouses = [_clean_row(r) for r in cur.fetchall()]

            cur.execute("SELECT id, name, COALESCE(description, '') AS description FROM categories")
            categories = [
                {"id": f"CAT-{r['id']}", "name": r["name"], "description": r["description"]}
                for r in cur.fetchall()
            ]

            cur.execute("SELECT id, name, COALESCE(credit_days, 30) AS credit_days FROM suppliers WHERE active = 1")
            suppliers = [
                {
                    "id": f"SUP-{r['id']}",
                    "name": r["name"],
                    "legal_name": r["name"],
                    "credit_days": int(r["credit_days"]),
                    "lead_time_days": 2,
                    "tier": "primario",
                }
                for r in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT p.id, COALESCE(p.codigo, p.sku) AS codigo, p.name, p.category_id,
                       COALESCE(i.quantity, 0) AS stock,
                       COALESCE(i.min_stock, 0) AS min_stock,
                       COALESCE(i.reorder_point, 0) AS reorder_point,
                       COALESCE(i.last_cost, 0) AS cost,
                       COALESCE(w.code, 'SUC-01') AS warehouse_code
                FROM products p
                LEFT JOIN inventory i ON i.product_id = p.id
                LEFT JOIN warehouses w ON w.id = i.warehouse_id
                WHERE p.active = 1
                LIMIT 200
                """
            )
            products = []
            for r in cur.fetchall():
                c = _clean_row(r)
                products.append(
                    {
                        "codigo": c["codigo"],
                        "name": c["name"],
                        "category_id": f"CAT-{c['category_id']}" if c.get("category_id") else "CAT-1",
                        "supplier_id": suppliers[0]["id"] if suppliers else "SUP-1",
                        "unit_price": round(float(c["cost"]) * 1.25, 2) if c["cost"] else 100.0,
                        "cost": float(c["cost"]),
                        "stock": float(c["stock"]),
                        "min_stock": float(c["min_stock"]),
                        "reorder_point": float(c["reorder_point"]),
                        "warehouse_code": c["warehouse_code"],
                    }
                )

            cur.execute("SELECT id, name, COALESCE(credit_limit, 0) AS credit_limit FROM customers WHERE active = 1 LIMIT 100")
            customers = [
                {
                    "id": f"CLI-{r['id']}",
                    "name": r["name"],
                    "segment": "ERP",
                    "credit_limit": float(r["credit_limit"]),
                    "phone_masked": "N/A",
                }
                for r in cur.fetchall()
            ]

            return {
                "metadata": {"source": "live-mysql-readonly (constructora)"},
                "warehouses": warehouses,
                "categories": categories,
                "suppliers": suppliers,
                "products": products,
                "customers": customers,
                "worksites": [],
                "sales": [],
                "quotes": [],
                "purchase_orders": [],
            }
    finally:
        conn.close()
