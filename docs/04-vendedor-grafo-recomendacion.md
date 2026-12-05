# 04 — Vendedor con grafo de recomendación

**Proyecto Relate #4 — la idea del Vendedor Autónomo, reorientada a Relate.**
**Estado:** spec listo 3 dic 2026, sin construir.

## La idea en una frase

El agente de ventas del ecommerce usa un grafo de productos, clientes, compras y stock en Relate para recomendar con explicación ("te sugiero X porque compraste Y y el stock de Z está por agotarse") y cierra la venta con un cobro CoDi; el grafo explica cada recomendación.

## Qué resuelve

Un recomendador normal dice "te puede interesar X" sin decir por qué. Con el grafo, cada recomendación tiene su camino visible: este cliente compró Y, Y se compra junto con X, X lo surte este proveedor, el stock de X es bajo. El vendedor (humano o agente) confía en la recomendación porque ve el porqué, y el cliente entiende la sugerencia.

## Modelo de grafo (Relate)

Nodos:

- `Cliente` — nombre
- `Producto` — código, precio, stock, punto de reorden
- `Compra` — folio, fecha, total
- `Proveedor` — nombre
- `Categoria` — nombre

Relaciones:

- `(Cliente)-[:COMPRÓ]->(Producto)`
- `(Compra)-[:INCLUYE]->(Producto)`
- `(Cliente)-[:REALIZÓ]->(Compra)`
- `(Producto)-[:PERTENECE_A]->(Categoria)`
- `(Producto)-[:SIMILAR_A]->(Producto)` — misma categoría o comprados juntos
- `(Proveedor)-[:SURTE]->(Producto)`

Consultas Cypher de ejemplo:

```cypher
// Recomendar a un cliente: productos comprados junto con lo que ya compró
MATCH (c:Cliente {nombre: 'Javier Perez'})-[:COMPRÓ]->(p1:Producto)
MATCH (p1)-[:SIMILAR_A]->(p2:Producto)
WHERE NOT (c)-[:COMPRÓ]->(p2)
RETURN p2.codigo, p2.precio, p2.stock;

// ¿Por qué recomendar X? El camino completo
MATCH ruta = (c:Cliente)-[:COMPRÓ]->(p1:Producto)-[:SIMILAR_A]->(p2:Producto)
RETURN ruta;

// Productos con stock bajo que conviene empujar antes de que se agoten
MATCH (prov:Proveedor)-[:SURTE]->(p:Producto)
WHERE p.stock <= p.punto_reorden + 5
RETURN p.codigo, p.stock, prov.nombre;
```

## Arquitectura

```
Ecommerce (el de Emmanuel, con Stripe) + ERP El Constructor
        │ ventas y stock (solo lectura para el grafo)
        ▼
Relate (embebido): grafo clientes-productos-compras-stock
        │ Cypher: recomendación + explicación
        ▼
Agente vendedor (chat web) → recomienda, cotiza, genera cobro
        │ Pey/CoDi: QR real con el monto
        ▼
Cliente paga en su app de banco → ERP registra la venta
y descuenta stock (vía MCP, con confirmación)
```

**Qué se reutiliza:** el ecommerce con Stripe; el ERP y su servidor MCP; la integración Pey/CoDi (QR y webhook, ya probados); la idea del Vendedor Autónomo Omnicanal (era la idea 1 para Zyrelyx, descartado por elegibilidad — la idea sobrevive y Relate permite extensiones de proyectos existentes).
**Qué se construye nuevo:** el grafo de recomendación, la consulta de recomendación con explicación, y la capa de agente vendedor en el chat web.

## MVP en 2 días

1. Cargar el grafo con los productos, clientes y compras de prueba del ecommerce/ERP (datos de prueba, no inventar clientes reales).
2. Consulta de recomendación: dado un cliente, devolver 1–3 productos con su camino de explicación.
3. Agente vendedor en chat web: saluda, pregunta qué busca, recomienda con el porqué, cotiza y genera el QR CoDi con el monto real.
4. Al pagar, el ERP registra la venta y descuenta stock (flujo ya probado en los Reels demo: generar venta).
5. Probar el flujo completo con un pago real pequeño (como en los videos de Pey: $20 o $50 reales, o $0.01 de prueba).

## Video demo (1–2 min)

1. (0:00–0:20) Cliente escribe en el chat: "quiero cemento para una obra". El agente consulta el grafo.
2. (0:20–1:00) El agente recomienda con explicación visible: "te sugiero PCPC-90 porque lo compraron clientes con obras similares y su stock está por agotarse; lo surte Cemex". Se ve el camino del grafo.
3. (1:00–1:30) El cliente acepta; el agente genera el QR CoDi; el cliente paga en su app de banco.
4. (1:30–2:00) El ERP registra la venta y descuenta stock. Cierre: la recomendación la dio el grafo, el cobro fue real con CoDi.

**Nota sobre el pago:** en Relate el cobro es secundario — lo que se evalúa es el grafo. El pago real con CoDi es un plus del demo, no un requisito del hackatón. Si el tiempo aprieta, el video puede mostrar la recomendación y el QR generado, sin completar el pago en cámara.

## Checklist de entrega (Relate)

- [ ] Repo público en GitHub con tag `relate`
- [ ] Store persistente de Relate en el repo
- [ ] Código funcionando con Relate corriendo (grafo + agente + cobro)
- [ ] Video demo 1–2 min
- [ ] README: cómo se usa Relate y por qué (cada recomendación tiene su camino en el grafo)
- [ ] Sin secretos en el repo (sin llaves Pey, sin CLABEs, sin datos de tarjetas)

## Cómo caza puntos

- **Relate y contexto conectado (30):** la recomendación es un recorrido del grafo, con explicación.
- **Utilidad (20):** vender más con lo que ya se tiene (clientes, stock, proveedores) es un dolor real de cualquier tienda.
- **Funcionalidad (25):** flujo completo chat → recomendación → QR → pago → ERP.
- **Creatividad (10):** el vendedor que explica por qué recomienda, no solo qué recomienda.

## Riesgos

- El grafo de recomendación con pocos datos se ve vacío: hacen falta al menos 10–15 productos y varias compras de prueba para que las recomendaciones tengan sentido.
- El pago real con CoDi en el video exige la cuenta Pey activa (la de HSBC tiene el riesgo del nombre incompleto; Banregio es respaldo). Si no está activa, el demo se hace con la cuenta de prueba de Pey.
- No confundir el foco: el jurado evalúa el grafo, no el cobro. Si el video dedica más tiempo al pago que a la recomendación, se pierden los 30 puntos.
