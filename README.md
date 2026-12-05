# GrafoERP — Context, Connected with Relate by Neo4j

**Relate by Neo4j Hackathon Submission (`relate`)**

GrafoERP unifies a construction-materials ERP (**El Constructor**), its **Ecommerce** storefront (**Multitienda**), **Worksites & Quotes**, **Operational Memory (Decisions & Policies)**, **Agent Security (Laya Guard)**, and **CoDi/Pey Payments** inside a **single embedded, persistent Relate graph store (`data/grafo_erp.rl`)** — runnable in one command with **zero API keys required**.

---

## How We Use Relate and Why

Lookups belong to SQL. Unstructured documents belong to RAG. **Multi-hop crisis impact, explainable product substitution, operational provenance, and agent attack paths belong to a graph.**

- **Why Relate:** Relate (`relate-db`) runs embedded directly inside our Python process — no external database server to provision — and persists the entire connected world into a single inspectable file ([data/grafo_erp.rl](data/grafo_erp.rl)) committed in this repo so judges can open, query, or export it immediately.
- **Safety by Design (Read-First):**
  - The ingestion pipeline never writes to the live ERP MySQL database (`SET SESSION TRANSACTION READ ONLY`).
  - The AI agent / MCP server **never generates or executes free-form Cypher** — every agent query goes through a strict parameterized allowlist ([allowlist.py](src/grafo_erp/graph/allowlist.py)).
  - Human judges can run read-only Cypher directly in the built-in **Cypher Query Playground** (any `CREATE`, `MERGE`, `DELETE`, `SET`, or `DROP` is blocked with HTTP `403`).

### Architecture Overview

```text
ERP El Constructor (MySQL, read-only) + Ecommerce Multitienda + Operational Docs
        │  read-only snapshot export (never writes to live ERP)
        ▼
┌───────────────────────────────────────────────────────────┐
│  Relate by Neo4j (embedded, persistent data/grafo_erp.rl) │
│  85 nodes · 160 relationships · 0 orphan nodes            │
│  5 connected layers:                                      │
│    1. ERP Core         2. Worksites & Quotes              │
│    3. Ecommerce/Recs   4. Operational Memory              │
│    5. Laya Guard (Agent Permission & Attack-Path Graph)   │
└───────────────────────────────────────────────────────────┘
        │  Parameterized Cypher Allowlist (read-only)
        ├───────────────────────────────┐
        ▼                               ▼
  MCP Server (:8091)              Web Explorer & API (:8000)
  streamable-http & stdio         • Live Failure Cascade Simulator
  7 tools + Laya Guard            • Read-Only Cypher Playground
        │                         • GraphML / JSON Export
        ▼                         • /health, /api/about, /api/metrics
  Claude Desktop / Cursor         • CoDi / Pey QR (auto-split > $8,000 MXN)
```

### The 5 Connected Layers in `data/grafo_erp.rl`

```mermaid
flowchart LR
    subgraph L1["1. ERP Core"]
        PROV["Proveedor (Cemex)"] -->|SURTE| PROD["Producto (PCPC-90)"]
        PROD -->|EN_ALMACEN| ALM["Almacen"]
        CLI["Cliente"] -->|REALIZO| VENTA["Venta"]
        VENTA -->|INCLUYE| PROD
        FAC["Factura"] -->|CORRESPONDE_A| VENTA
        ENT["Entrega"] -->|ENTREGA_DE| VENTA
        PROV -->|RECIBE_ORDEN| OC["OrdenCompra"]
    end

    subgraph L2["2. Obras y Cotizaciones"]
        CLI -->|TIENE_OBRA| OBRA["Obra"]
        VENTA -->|DESTINADA_A| OBRA
        ENT -->|ENTREGADA_EN| OBRA
        CLI -->|RECIBIO_COTIZACION| COT["Cotizacion"]
        COT -->|PARA_OBRA| OBRA
        COT -->|COTIZA| PROD
    end

    subgraph L3["3. Ecommerce y Recomendación"]
        PROD -->|SUSTITUTO_DE| ALT["Producto Sustituto"]
        PROD -->|SIMILAR_A| COMP["Producto Complementario"]
        TIENDA["TiendaEcommerce"] -->|PUBLICA| ALT
    end

    subgraph L4["4. Memoria Operativa"]
        DOC["Documento"] -->|DOCUMENTA| DEC["Decision"]
        DEC -->|TOMADA_POR| PER["Persona"]
        DEC -->|AFECTA_A| PROV
    end

    subgraph L5["5. Laya Guard (Seguridad)"]
        SRC["FuenteDatos (No confiable)"] -->|CONTIENE| INJ["InstruccionOculta"]
        INJ -->|DIRIGE_A| TOOL["HerramientaMCP"]
        TOOL -->|REQUIERE| PERM["Permiso (cobro / escritura)"]
    end
```

### Multi-Hop Cypher Question Only a Graph Answers Cleanly

*"If Cemex fails tomorrow, which products, sales, invoices, quotes, clients, and active construction worksites are affected — and what alternate-supplier substitutes are in stock?"*

```cypher
MATCH (prov:Proveedor {nombre: 'Cemex'})-[:SURTE]->(prod:Producto)
      <-[:INCLUYE]-(v:Venta)<-[:REALIZO]-(c:Cliente)
OPTIONAL MATCH (v)-[:DESTINADA_A]->(o:Obra)
OPTIONAL MATCH (f:Factura)-[:CORRESPONDE_A]->(v)
OPTIONAL MATCH (prod)-[:SUSTITUTO_DE]->(sub:Producto)<-[:SURTE]-(alt:Proveedor)
RETURN prod.codigo AS producto,
       v.folio AS venta,
       c.nombre AS cliente,
       o.nombre AS obra,
       f.estado AS factura,
       sub.codigo AS sustituto,
       alt.nombre AS proveedor_alterno;
```

---

## Quickstart with Docker Compose (Recommended)

Zero API keys required:

```bash
docker compose up -d --build
```

| Service | URL | Purpose |
|---|---|---|
| **Web Graph Explorer & Demo UI** | http://localhost:8000 | Interactive SVG graph, Failure Cascade Simulator, Cypher Playground, Laya Guard & CoDi QR |
| **Project Overview API** | http://localhost:8000/api/about | Machine-readable summary of layers, metrics, and MCP tools |
| **Health & Graph Metrics** | http://localhost:8000/health | Structural metrics (nodes, edges, density, `orphan_nodes: 0`, top hub) |
| **MCP Server (`streamable-http`)** | http://localhost:8091/mcp | Live MCP endpoint for Cursor, Claude, or any MCP client |

---

## Quickstart Locally (Python 3.12 + `uv`)

```bash
# 1. Install dependencies (relate-db, mcp, fastapi, pytest)
uv sync --extra dev

# 2. (Optional) Rebuild the persistent Relate store from sanitized snapshots
uv run grafo-erp-build --source snapshot

# 3. Run automated tests (15/15 passing)
uv run pytest -v

# 4. Launch Web UI (http://127.0.0.1:8000)
uv run grafo-erp-web
```

---

## Inspecting `data/grafo_erp.rl` Directly (Judges)

### Option 1 — Built-in Web UI (Fastest)
Open http://localhost:8000 and click **Cypher Playground**, **Export GraphML** (opens in Gephi, Cytoscape, or Neo4j Desktop), or **Export JSON**.

### Option 2 — `relate` CLI
```bash
# Open the persistent store directly with Relate CLI
relate serve --mcp stdio --database ./data/grafo_erp.rl --read-only
```

### Option 3 — Python (`relate-db`)
```python
import relate

db = relate.connect("data/grafo_erp.rl")
for row in db.execute("""
    MATCH (prov:Proveedor {nombre: 'Cemex'})-[:SURTE]->(prod:Producto)<-[:INCLUYE]-(v:Venta)<-[:REALIZO]-(c:Cliente)
    OPTIONAL MATCH (v)-[:DESTINADA_A]->(o:Obra)
    RETURN prod.codigo AS producto, v.folio AS venta, c.nombre AS cliente, o.nombre AS obra
"""):
    print(dict(row))
```

---

## Connecting to the MCP Server (Claude Desktop & Cursor)

### Cursor / Streamable HTTP (with Docker Compose running on `:8091`)
```json
{
  "mcpServers": {
    "grafo-erp": {
      "url": "http://localhost:8091/mcp"
    }
  }
}
```

### Claude Desktop (`stdio` local)
```json
{
  "mcpServers": {
    "grafo-erp": {
      "command": "uv",
      "args": ["run", "--directory", "/ABSOLUTE/PATH/TO/grafo-erp", "grafo-erp-mcp"],
      "env": {
        "MCP_TRANSPORT": "stdio",
        "GRAFO_ERP_DB_PATH": "data/grafo_erp.rl"
      }
    }
  }
}
```

### Exposed MCP Tools (7)

| Tool | Permission | Purpose |
|---|---|---|
| `consultar_impacto_proveedor` | `lectura` | Multi-hop supplier failure impact down to sales, quotes, clients, and worksites |
| `consultar_stock_y_clientes_producto` | `lectura` | Traces who bought a product (`PCPC-90`), current stock, reorder alerts, and supplier |
| `recomendar_sustitutos_y_complementos` | `lectura` | Alternate-supplier substitutes & Ecommerce co-purchase recommendations with path explanations |
| `consultar_memoria_operativa` | `lectura` | Documented decisions, owners, and source files linked to suppliers, products, or worksites |
| `consultar_obras_y_cotizaciones` | `lectura` | Active worksites (`Obras`), open quotes, and overdue invoices |
| `auditar_seguridad_laya` | `lectura` | Audits attack paths in the Laya graph & scans external text for hidden prompt injections |
| `preparar_cobro_codi_pey` | `cobro` | Prepares CoDi QR payments (auto-splits amounts `> $8,000 MXN` Banxico cap); protected by Laya Guard + explicit user confirmation |

---

## Web API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/` | `GET` | Interactive Graph Explorer, Failure Cascade Simulator, Chat, Laya Scanner & CoDi Modal |
| `/api/about` | `GET` | Project overview, 5 layers, relationships, MCP port & tool catalog |
| `/health` | `GET` | Healthcheck + full structural graph metrics |
| `/api/metrics` | `GET` | Nodes by label, edges by type, density, avg degree, `orphan_nodes`, `top_hub` |
| `/api/simulate/failure` | `POST` | Wave-by-wave (`hop_0` → `hop_3`) supplier failure cascade + substitute mitigation |
| `/api/playground/cypher` | `POST` | Read-only Cypher query runner (blocks writes with `403`) |
| `/api/export/graphml` | `GET` | Download standards-compliant `grafo_erp.graphml` |
| `/api/export/json` | `GET` | Download structured `grafo_erp.json` with metrics |

---

## Data Honesty & Zero-Secrets Guarantee

- **Honest Test Data:** All customer names, sales folios, invoices, and orders inside `sources/` and `data/grafo_erp.rl` are **sanitized test records** modeled on the real `constructora` ERP and `multitienda` Ecommerce schemas — never real customer PII.
- **Zero Secrets:** No `.env`, API keys, database passwords, CLABEs, or credentials are committed to this repository. Everything runs 100% offline with zero keys; optional live MySQL read-only sync and live Pey API credentials can be configured locally via `.env` (git-ignored).
