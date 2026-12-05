# 01 — GrafoERP: el mapa de relaciones del ERP

**Proyecto Relate #1 — el más fuerte para el jurado.**
**Nombre elegido 4 dic 2026: GrafoERP** (genérico: grafo + ERP, no atado a El Constructor).
**Estado:** spec listo 3 dic 2026, sin construir.

## La idea en una frase

El ERP El Constructor, visto como grafo: clientes, proveedores, productos, órdenes de compra, ventas y facturas como nodos en Relate, para que un agente responda preguntas de impacto que un RAG plano no puede responder.

## Qué resuelve

Hoy el ERP responde "¿cuánto stock hay de PCPC-90?" pero no "si Cemex falla, ¿qué obras, clientes y ventas se afectan?". Esa pregunta es un recorrido por relaciones, no una búsqueda de texto. El grafo la responde en una consulta.

## Modelo de grafo (Relate)

Nodos:

- `Cliente` — nombre, contacto
- `Proveedor` — nombre (ej. Cemex)
- `Producto` — código (ej. PCPC-90 cemento amarillo), stock, punto de reorden
- `OrdenCompra` — folio (ej. OC-000001), estado, total
- `Venta` — folio (ej. S01-20261125-000001), total, fecha
- `Factura` — folio, estado (pagada / pendiente)

Relaciones:

- `(Cliente)-[:REALIZÓ]->(Venta)`
- `(Venta)-[:INCLUYE]->(Producto)`
- `(Proveedor)-[:SURTE]->(Producto)`
- `(OrdenCompra)-[:PIDE]->(Producto)`
- `(Proveedor)-[:RECIBE_ORDEN]->(OrdenCompra)`
- `(Factura)-[:CORRESPONDE_A]->(Venta)`

Consultas Cypher de ejemplo:

```cypher
// Si Cemex falla, ¿qué productos, ventas y clientes se afectan?
MATCH (p:Proveedor {nombre: 'Cemex'})-[:SURTE]->(prod:Producto)
      <-[:INCLUYE]-(v:Venta)<-[:REALIZÓ]-(c:Cliente)
RETURN prod.codigo, c.nombre, v.folio, v.total;

// ¿Qué clientes compraron cemento amarillo y quién lo surte?
MATCH (c:Cliente)-[:REALIZÓ]->(:Venta)-[:INCLUYE]->(prod:Producto {codigo: 'PCPC-90'})
MATCH (prov:Proveedor)-[:SURTE]->(prod)
RETURN c.nombre, prov.nombre;

// Productos por debajo del mínimo y su proveedor
MATCH (prov:Proveedor)-[:SURTE]->(prod:Producto)
WHERE prod.stock <= prod.punto_reorden
RETURN prod.codigo, prod.stock, prov.nombre;
```

## Arquitectura

```
ERP El Constructor (CodeIgniter/MySQL, solo lectura)
        │ export snapshot (script, sin escribir al ERP)
        ▼
Relate (embebido, store persistente en archivo/directorio)
        │ Cypher
        ▼
Servidor MCP (el que ya construyó Emmanuel, read-first)
  herramienta: consultar_grafo_erp (Cypher con allowlist, solo lectura)
        │
        ▼
Agente (ChatGPT / Claude por MCP) → responde en chat
```

**Qué se reutiliza:** el ERP El Constructor y su base de datos; el servidor MCP ya construido (read-first, con permisos y auditoría); los flujos de los Reels demo (recibir inventario, registrar cliente, generar venta, orden de compra) como casos de prueba del grafo.
**Qué se construye nuevo:** el script de export del snapshot a Relate, el esquema de nodos/relaciones, la herramienta MCP `consultar_grafo_erp` y el prompt del agente.

## MVP en 1–2 días

1. Instalar el skill de Relate y crear el store persistente (archivo o directorio, versionado en el repo).
2. Script de export: leer las tablas del ERP (clientes, proveedores, productos, órdenes, ventas, facturas) y cargarlas como nodos y relaciones. Solo lectura, nunca escribir al ERP.
3. Herramienta MCP `consultar_grafo_erp`: recibe la pregunta, la traduce a Cypher de una allowlist de consultas, devuelve el resultado. Sin Cypher libre desde el agente (seguridad: read-first).
4. Prompt del agente: responde en español, explica el recorrido del grafo ("Cemex surte PCPC-90, que aparece en 2 ventas de…"), nunca inventa folios ni montos.
5. Probar las 3 consultas de ejemplo contra los datos reales del ERP.

## Video demo (1–2 min)

1. (0:00–0:20) Pantalla del ERP + pregunta en chat: "Si Cemex falla, ¿qué clientes y ventas se afectan?"
2. (0:20–1:00) El agente recorre el grafo (visualización de nodos/relaciones) y responde con la lista: productos afectados, ventas y clientes.
3. (1:00–1:30) Segunda pregunta: "¿Qué clientes compraron cemento amarillo y quién lo surte?" — respuesta con el proveedor.
4. (1:30–2:00) Cierre: el grafo es el store persistente de Relate; el ERP no se tocó, solo se leyó.

**Honestidad en el video:** los datos del ERP son datos de prueba del propio sistema (ej. Saúl López, Javier Perez son clientes de prueba). Decirlo tal cual en la narración o en el README, no presentarlos como clientes reales.

## Checklist de entrega (Relate)

- [ ] Repo público en GitHub con tag `relate`
- [ ] Store persistente de Relate en el repo (directorio o archivo inspeccionable)
- [ ] Código funcionando con Relate corriendo (script de export + MCP + agente)
- [ ] Video demo 1–2 min
- [ ] README: cómo se usa Relate y por qué (el grafo responde preguntas de impacto que el RAG plano no puede)
- [ ] Sin secretos en el repo (sin credenciales del ERP, sin API keys)

## Cómo caza puntos

- **Relate y contexto conectado (30):** el grafo ES el producto; cada respuesta es un recorrido por relaciones reales.
- **Funcionalidad (25):** consultas reales contra datos reales del ERP, por MCP.
- **Utilidad (20):** la pregunta de impacto es un dolor real de quien maneja inventario y proveedores.
- **Documentación (15):** README + store inspeccionable + repo reproducible.
- **Creatividad (10):** el ERP como mapa de relaciones, no como tablas.

## Riesgos

- El export debe ser solo lectura: si el script escribe al ERP, se rompe la regla de read-first del servicio MCP.
- El agente no debe generar Cypher libre: allowlist de consultas o el agente puede leer tablas que no debe.
- Tiempo: cierra 11 dic 20:00, en semana de entrega de Pey. Este es el proyecto 1 por algo: si solo da tiempo para uno, es este.
