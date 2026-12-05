# 05 — Grafo de la fábrica: clientes, proyectos y decisiones

**Proyecto Relate #5 — el más rápido de construir.**
**Estado:** spec listo 3 dic 2026, sin construir.

## La idea en una frase

Knowledge graph del propio negocio de Emmanuel: clientes, proyectos, tecnologías, decisiones y propuestas en Relate, para que un agente responda con contexto ("¿qué le propusimos a César y con qué tecnología?") en vez de buscar en carpetas.

## Qué resuelve

La información de la fábrica vive en muchos lados: propuestas en .md, specs de Pey, el expediente de licitaciones, MEMORY.md, el panel de horas. Cuando alguien pregunta "¿qué hemos construido con Go y pagos?" o "¿qué le ofrecimos a César?", la respuesta exige recordar en qué documento está cada cosa. El grafo junta todo en un mapa consultable por chat.

## Modelo de grafo (Relate)

Nodos:

- `Cliente` — nombre, giro (ej. César Hernández, dentista; Rafael Selem, freelance)
- `Proyecto` — nombre (ej. ERP El Constructor, Tak'in, Menús Digitales)
- `Tecnologia` — nombre (ej. Go, CodeIgniter/PHP, React, Postgres, Pey/CoDi, MCP)
- `Decision` — texto corto, fecha
- `Propuesta` — cliente, monto, estado (enviada / descartada / aceptada)
- `Contacto` — nombre, red (Facebook / Instagram / Messenger)

Relaciones:

- `(Cliente)-[:PIDIÓ]->(Proyecto)`
- `(Proyecto)-[:USA]->(Tecnologia)`
- `(Decision)-[:AFECTA_A]->(Proyecto)`
- `(Propuesta)-[:OFRECIDA_A]->(Cliente)`
- `(Propuesta)-[:CUBRE]->(Proyecto)`
- `(Contacto)-[:ES]->(Cliente)`

Consultas Cypher de ejemplo:

```cypher
// ¿Qué le propusimos a César y con qué tecnología?
MATCH (pr:Propuesta)-[:OFRECIDA_A]->(c:Cliente {nombre: 'César Hernández'})
MATCH (pr)-[:CUBRE]->(p:Proyecto)-[:USA]->(t:Tecnologia)
RETURN pr.monto, pr.estado, p.nombre, collect(t.nombre);

// ¿Qué proyectos usan Go y pagos?
MATCH (p:Proyecto)-[:USA]->(t:Tecnologia)
WHERE t.nombre IN ['Go', 'Pey/CoDi']
RETURN p.nombre;

// ¿Qué clientes tenemos por red y en qué estado está cada uno?
MATCH (co:Contacto)-[:ES]->(c:Cliente)
RETURN c.nombre, co.red;
```

## Arquitectura

```
Documentos de la fábrica (.md, propuestas, expediente, MEMORY.md)
        │ ingesta manual-asistida (solo lo escrito, nada inventado)
        ▼
Relate (embebido, store persistente)
        │ Cypher
        ▼
Agente por chat (MCP o directo) → responde con la ruta del grafo
```

**Qué se reutiliza:** el expediente de licitaciones, las propuestas (César, Guillermo), los specs de Pey, los guiones de Reels, MEMORY.md y el panel de horas freelance.
**Qué se construye nuevo:** el esquema, la siembra inicial del grafo y el agente de consulta por chat.

## MVP en 1 día

1. Crear el store de Relate con el esquema de arriba.
2. Sembrar 20–30 entidades reales tomadas de los documentos: 5–8 clientes/proyectos, sus tecnologías, 5–10 decisiones y 2–3 propuestas. Solo lo que está escrito; nada inventado.
3. Agente por chat que responde las 3 consultas de ejemplo citando la ruta del grafo.
4. Video demo 1–2 min con las 3 preguntas.

## Video demo (1–2 min)

1. (0:00–0:20) "¿Qué le propusimos a César?" — el grafo muestra propuesta → cliente → proyecto → tecnologías.
2. (0:20–1:00) "¿Qué proyectos usan Go y pagos?" — lista con el recorrido.
3. (1:00–1:30) "¿Qué decisiones tomamos sobre precios?" — decisiones con fecha y proyecto afectado.
4. (1:30–2:00) Cierre: el mapa de la fábrica es el store de Relate.

## Checklist de entrega (Relate)

- [ ] Repo público en GitHub con tag `relate`
- [ ] Store persistente de Relate en el repo
- [ ] Código funcionando con Relate corriendo
- [ ] Video demo 1–2 min
- [ ] README: cómo se usa Relate y por qué (la fábrica cabe en un grafo consultable)
- [ ] Sin secretos en el repo (sin montos reales de clientes que no deban ser públicos: revisar qué propuestas llevan montos antes de subir el store)

## Cómo caza puntos

- **Documentación (15):** el store sembrado con datos reales es inspeccionable.
- **Relate y contexto conectado (30):** cada respuesta es un recorrido, pero el grafo es personal, no un producto.
- **Utilidad (20):** real para quien lleva su negocio en documentos, pero el jurado puede verlo como "otro knowledge graph".

## Riesgos

- **Es el más débil de los 5 en espectacularidad:** un grafo personal no impresiona tanto como el ERP en grafo o Laya en grafo. Úsalo solo si no da tiempo para más.
- **Privacidad:** el store lleva nombres de clientes reales y montos de propuestas. Antes de hacerlo público, revisar qué se puede mostrar y qué no. Si algo no debe ser público, sembrar el grafo con datos anonimizados y decirlo en el README.
- No inventar decisiones ni relaciones: cada nodo tiene que venir de un documento real.
