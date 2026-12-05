# Relate by Neo4j Hackathon — specs para construir

**Hackatón:** Relate by Neo4j (Devpost) — https://relate.devpost.com
**Tema:** "Context, connected" — mostrar cómo los datos conectados ayudan a agentes, apps o personas a encontrar y usar las relaciones que importan.
**Cierre:** vie 11 dic 2026, 21:00 ET = **20:00 hora de San Cristóbal**. En plena semana de entrega de Pey (postulación 10 dic, entrega 12 dic).
**Premios:** hardware, no efectivo — 1.º Mac Studio (M5 Max, 64 GB/1 TB, $3,799), 2.º Mac mini (M6, 32 GB/512 GB, $1,499), 3.º Mac mini (M6, 16 GB/256 GB, $899).
**Participación:** individual (se puede trabajar en equipo, el premio es por entrada). **Elegibilidad VERIFICADA en vivo 3 dic 2026:** no pide ser estudiante; las organizaciones están expresamente incluidas (reglas, Section 2); México no está en las excepciones; solo excluye a empleados de Neo4j/Devpost y de entidades de gobierno.
**Proyectos:** nuevos o extensiones de proyectos existentes — reutilizar el ERP, el MCP y Laya está permitido.

## Qué es Relate

Base de datos de grafos **embebida** para agentes de IA, open source. Corre como librería dentro de la aplicación, sin servidor. Se consulta con **Cypher, Bolt o HTTP**, y se conecta al agente por **MCP**. Soporta Rust, Python y WebAssembly. El skill de Relate se instala con un comando para agentes de código. El store persistente es un directorio o un archivo que los jueces pueden inspeccionar.

## Cómo se evalúa (100 puntos)

| Criterio | Peso |
|---|---|
| Creatividad | 10 |
| Relate y contexto conectado | **30** |
| Funcionalidad y completitud | 25 |
| Utilidad | 20 |
| Documentación y reproducibilidad | 15 |

El grafo tiene que ser el centro del proyecto, no un accesorio: 30 puntos dependen de que el contexto conectado sea lo que resuelve el problema.

## Qué exige la entrega

- Descripción del proyecto en Devpost.
- Repo público en GitHub con el tag **`relate`**.
- Store persistente de Relate (directorio o archivo) que los jueces puedan inspeccionar.
- Código funcionando con Relate corriendo.
- Video demo de **1–2 minutos**.
- README que responda **cómo usas Relate y por qué**.
- Sin llaves privadas, contraseñas, API keys ni secretos en el repo.

## Los 5 proyectos

| # | Proyecto | Archivo | Fit | Esfuerzo | Reutiliza |
|---|---|---|---|---|---|
| 1 | **GrafoERP** — el mapa de relaciones del ERP | `01-erp-en-grafo.md` | El más fuerte para el jurado | 1–2 días | ERP + servidor MCP |
| 2 | Laya en grafo: el mapa de ataque de un agente | `02-laya-en-grafo.md` | El más original | 1–2 días | Gateway Laya + MCP |
| 3 | Memoria con relaciones para agentes MCP | `03-memoria-relaciones-mcp.md` | El más apegado al tema | 1–2 días | RAG multi-sistema + MCP |
| 4 | Vendedor con grafo de recomendación | `04-vendedor-grafo-recomendacion.md` | Bueno, ya pensado | 2 días | Ecommerce + ERP + Pey |
| 5 | Grafo de la fábrica: clientes, proyectos y decisiones | `05-grafo-de-la-fabrica.md` | El más rápido | 1 día | Expediente y documentos |

## Orden recomendado

1. **Empezar por el 1 (GrafoERP):** es el que más puntos caza — grafo con datos reales del ERP y un demo que es una pregunta que solo un grafo responde bien.
2. **Si quieres arriesgar, el 2 (Laya en grafo):** el más original, tu detector explicado como grafo de ataque.
3. **El 5 solo si no da tiempo para más:** se construye en un día, pero es el menos espectacular.

## Estado

Specs listos 3 dic 2026. Nada construido todavía: estos archivos son la guía para construir con Claude/Codex o a mano. Cada spec trae modelo de grafo, consultas Cypher de ejemplo, arquitectura, pasos del MVP, guion del video y checklist de entrega.
