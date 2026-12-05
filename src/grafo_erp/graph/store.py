"""Thread-safe wrapper around the embedded Relate persistent store (`data/grafo_erp.rl`)."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import relate

from grafo_erp.config import get_settings
from grafo_erp.ingest.build_graph import build_graph


class GraphStore:
    """Read-first interface to the persistent Relate `.rl` database."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        settings = get_settings()
        self.db_path = Path(db_path) if db_path else settings.db_path
        if not self.db_path.exists():
            build_graph(db_path=self.db_path, source_mode="snapshot")

    @contextmanager
    def connect(self) -> Iterator[relate.Connection]:
        conn = relate.connect(str(self.db_path))
        try:
            yield conn
        finally:
            conn.close()

    def query(self, cypher: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Execute a read-only parameterized Cypher query and return plain dicts."""
        with self.connect() as conn:
            cursor = conn.execute(cypher, params or {})
            return [dict(row) for row in cursor]


LAYER_BY_LABEL: dict[str, str] = {
    "Proveedor": "erp",
    "Producto": "erp",
    "Categoria": "erp",
    "Almacen": "erp",
    "Cliente": "erp",
    "Venta": "erp",
    "Factura": "erp",
    "OrdenCompra": "erp",
    "Entrega": "erp",
    "Obra": "obras",
    "Cotizacion": "obras",
    "TiendaEcommerce": "ecommerce",
    "PedidoOnline": "ecommerce",
    "Decision": "memoria",
    "Documento": "memoria",
    "Persona": "memoria",
    "Agente": "laya",
    "Skill": "laya",
    "HerramientaMCP": "laya",
    "Permiso": "laya",
    "FuenteDatos": "laya",
    "InstruccionOculta": "laya",
}


def node_display_label(label: str, props: dict[str, Any]) -> str:
    for key in ("nombre", "folio", "codigo", "titulo", "nivel", "id"):
        if props.get(key):
            return str(props[key])
    return label


def node_uid(label: str, props: dict[str, Any]) -> str:
    for key in ("id", "codigo", "folio", "nombre", "nivel"):
        if props.get(key):
            return f"{label}:{props[key]}"
    return f"{label}:unknown"
