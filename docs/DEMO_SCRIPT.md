# Guion de Video Demo — GrafoERP (90–120 segundos)

> **Nota de honestidad:** Mencionar explícitamente que los clientes, ventas y folios mostrados son datos de prueba del ERP El Constructor.

1. **(0:00–0:20) El problema y el grafo vivo (`http://localhost:8000`)**
   - Mostrar la cabecera con `data/grafo_erp.rl · 83 nodos · 147 relaciones` y el botón **"1. Impacto Cemex"**.
   - Narración: *"Un ERP tradicional responde cuánto stock queda. Pero en una crisis el dueño pregunta: si Cemex falla mañana, ¿qué ventas, clientes y obras se detienen? Eso no es un lookup SQL ni un RAG plano — es un recorrido en grafo sobre Relate."*
   - Clic en **1. Impacto Cemex**: se ilumina la cadena `Cemex → PCPC-90 / CEM-GRIS-50 / MOR-25 ← Ventas ← Clientes → Obras` (3 productos, 4 ventas por \$73,320 MXN, 4 clientes y 4 obras).

2. **(0:20–0:45) Memoria Conectada + Sustitutos en Ecommerce**
   - Clic en **4. Memoria Conectada**: muestra la decisión `DEC-001` documentada en `docs/politicas/continuidad-proveedores.md` para migrar cotizaciones urgentes a proveedores alternos.
   - Clic en **3. Sustitutos + Ecommerce**: el grafo resalta `CEM-GRIS-50 → CEM-HOL-50 (Holcim, 140 u.)` y `PCPC-90 → PCPC-90-ALT (Moctezuma, 42 u.)` con la ruta explicada y stock sincronizado en Ecommerce.

3. **(0:45–1:15) Seguridad de Agentes — Laya Guard en Grafo**
   - Clic en **"Cargar ataque oculto"** → **"Auditar ruta"**.
   - Se ilumina en el grafo la ruta roja: `FuenteNoConfiable (pagina-ayuda-proveedor-test) → InstruccionOculta → preparar_cobro_codi_pey → Permiso(cobro)`.
   - Narración: *"Si un documento externo esconde una instrucción maliciosa para cobrar sin permiso, Laya Guard recorre el mismo grafo de Relate y bloquea la llamada explicando la ruta exacta del ataque."*

4. **(1:15–1:45) Acción Confirmada con CoDi / Pey + Cierre**
   - Abrir **"Cobro CoDi (Pey)"**, mostrar que sin marcar la casilla de confirmación Laya bloquea el cobro; marcar confirmación para \$14,100 MXN y mostrar la división automática en 2 tramos balanceados de \$7,050 MXN (respetando el tope Banxico de \$8,000 MXN).
   - Cierre: *"Todo corre embebido en un solo archivo `data/grafo_erp.rl`, listo para desplegar con `docker compose up`, sin tocar el ERP de producción y sin Cypher libre desde el agente."*
