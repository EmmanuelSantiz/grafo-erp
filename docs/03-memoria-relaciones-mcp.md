# 03 — Memoria con relaciones para agentes MCP

**Proyecto Relate #3 — el más apegado al tema del hackatón.**
**Estado:** spec listo 3 dic 2026, sin construir.

## La idea en una frase

Memoria persistente para el agente del ERP: entidades (clientes, proyectos, decisiones, archivos) y sus relaciones en Relate, para que el agente recupere contexto conectado con Cypher en vez de buscar texto plano como en un RAG.

## Qué resuelve

Un RAG responde "¿qué documento habla de pagos?" pero no "¿qué decisiones tomamos sobre pagos en Tak'in, quién las tomó y qué archivos las documentan?". La segunda pregunta es un recorrido: decisión → proyecto → persona → archivo. El grafo la responde; el RAG plano devuelve párrafos sueltos sin el vínculo.

## Modelo de grafo (Relate)

Nodos:

- `Cliente` — nombre
- `Proyecto` — nombre (ej. Tak'in, ERP El Constructor, Menús Digitales)
- `Decision` — texto corto, fecha
- `Archivo` — ruta, tipo (spec, guion, propuesta)
- `Tecnologia` — nombre (ej. Go, Pey/CoDi, MCP, Postgres)
- `Persona` — nombre, rol

Relaciones:

- `(Cliente)-[:PIDIÓ]->(Proyecto)`
- `(Proyecto)-[:USA]->(Tecnologia)`
- `(Decision)-[:AFECTA_A]->(Proyecto)`
- `(Decision)-[:TOMADA_POR]->(Persona)`
- `(Archivo)-[:DOCUMENTA]->(Proyecto)`
- `(Archivo)-[:DOCUMENTA]->(Decision)`
- `(Proyecto)-[:DEPENDE_DE]->(Proyecto)`

Consultas Cypher de ejemplo:

```cypher
// ¿Qué decisiones tomamos sobre pagos en Tak'in y qué las documenta?
MATCH (d:Decision)-[:AFECTA_A]->(p:Proyecto {nombre: 'Tak\'in'})
MATCH (a:Archivo)-[:DOCUMENTA]->(d)
RETURN d.texto, d.fecha, a.ruta;

// ¿Qué proyectos usan Go + pagos, y para qué cliente?
MATCH (p:Proyecto)-[:USA]->(t:Tecnologia)
WHERE t.nombre IN ['Go', 'Pey/CoDi']
MATCH (c:Cliente)-[:PIDIÓ]->(p)
RETURN p.nombre, c.nombre, collect(t.nombre);

// ¿Qué decisiones afectan al ERP y quién las tomó?
MATCH (d:Decision)-[:AFECTA_A]->(p:Proyecto {nombre: 'ERP El Constructor'})
MATCH (d)-[:TOMADA_POR]->(per:Persona)
RETURN d.texto, per.nombre;
```

## Arquitectura

```
Documentos y decisiones (specs .md, propuestas, guiones)
        │ ingesta: extraer entidades y relaciones
        ▼
Relate (embebido, store persistente) ←→ RAG (texto, 14 sistemas / 34 docs)
        │ el agente consulta primero el grafo (relaciones),
        │ luego el RAG (texto completo del documento)
        ▼
Servidor MCP (gateway) → herramienta consultar_memoria
        │
        ▼
Agente → responde con el contexto conectado + la fuente
```

**Qué se reutiliza:** el RAG multi-sistema (14 sistemas, 34 documentos) y el RAG del ERP (14 docs); el gateway MCP; los specs y documentos reales de la fábrica (Pey, ERP, Menús, propuestas).
**Qué se construye nuevo:** la ingesta que extrae entidades/relaciones de los .md, el esquema de memoria, la herramienta MCP `consultar_memoria` y el prompt que combina grafo + RAG.

## MVP en 1–2 días

1. Definir el esquema (los 6 nodos y 7 relaciones de arriba) y crear el store de Relate.
2. Ingesta manual-asistida: sembrar el grafo con 15–20 entidades reales tomadas de los documentos existentes (Tak'in, Guesa, A Medias, ERP, Menús, César, Rafael). No inventar decisiones: solo lo que está escrito en los docs.
3. Herramienta MCP `consultar_memoria`: recibe la pregunta, ejecuta la consulta Cypher, y si hace falta trae el texto del documento con el RAG.
4. Prompt del agente: responde citando la ruta del grafo ("la decisión X afecta a Tak'in y está documentada en…") y nunca inventa decisiones ni personas.
5. Probar las 3 consultas de ejemplo.

## Video demo (1–2 min)

1. (0:00–0:20) Pregunta en chat: "¿Qué decisiones tomamos sobre pagos en Tak'in?"
2. (0:20–1:00) El grafo muestra el recorrido decisión → proyecto → archivos; el agente responde con las decisiones y sus documentos.
3. (1:00–1:30) Segunda pregunta: "¿Qué proyectos usan Go y pagos?" — respuesta con la lista y el cliente de cada uno.
4. (1:30–2:00) Cierre: la memoria es el store de Relate; el RAG da el texto, el grafo da el vínculo.

## Checklist de entrega (Relate)

- [ ] Repo público en GitHub con tag `relate`
- [ ] Store persistente de Relate en el repo (con las entidades sembradas)
- [ ] Código funcionando con Relate corriendo (ingesta + MCP + agente)
- [ ] Video demo 1–2 min
- [ ] README: cómo se usa Relate y por qué (el RAG busca texto; el grafo conecta decisiones, proyectos y personas)
- [ ] Sin secretos en el repo

## Cómo caza puntos

- **Relate y contexto conectado (30):** es literalmente el tema del hackatón ("Context, connected").
- **Utilidad (20):** cualquier persona con muchos documentos y decisiones sufre la memoria plana.
- **Documentación (15):** el store sembrado con datos reales es inspeccionable por el jurado.
- **Funcionalidad (25):** grafo + RAG combinados, por MCP.

## Riesgos

- La ingesta no debe inventar relaciones: solo lo que está escrito en los documentos. Cada relación del grafo tiene que tener su fuente.
- Si la ingesta es manual, el demo se ve pequeño: sembrar al menos 15–20 entidades reales para que el recorrido se note.
- Se parece a un "second brain" genérico: el video debe mostrar la pregunta que el RAG plano no responde, o el jurado lo verá como otro RAG más.
