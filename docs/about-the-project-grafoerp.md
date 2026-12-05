# GrafoERP

## Inspiration

I built an MCP server for my own ERP, El Constructor — the system a construction-materials company runs on. In the demos, an agent answers questions by chat: how much stock of yellow CPVC cement is left, which products are below their minimum, who the supplier is. Those are lookups, and they work.

But the question a business owner actually asks in a crisis is different: *if Cemex fails tomorrow, which clients, sales, and works are affected?* That is not a lookup. It is a walk across relationships — supplier to product, product to sale, sale to client. A flat search cannot answer it, and a RAG over documents cannot either. The answer lives in the connections, so I built the connections: the ERP as a knowledge graph.

## What it does

GrafoERP models the ERP as a graph in Relate: clients, suppliers, products, purchase orders, sales, and invoices as nodes, with the relationships between them. An agent, connected over MCP, answers impact questions in plain language — in chat, the same way the ERP demos already work — by running Cypher traversals against the graph. Every answer comes with the chain behind it: which products, which sales, which clients.

Example questions it answers:

- If Cemex fails, which products, sales, and clients are affected?
- Which clients bought yellow CPVC cement, and who supplies it?
- Which products are below their reorder point, and who is their supplier?

## How we built it

- **Relate** (embedded graph database) holds the graph in a persistent store that ships in the repo, so judges can inspect it.
- A **read-only export script** snapshots the ERP tables (MySQL) into nodes and relationships. It never writes to the ERP — the integration is read-first, the same rule as my MCP service.
- An **MCP tool** (`consultar_grafo_erp`) exposes the graph to the agent. The agent never writes free-form Cypher: it calls from an allowlist of queries, so it can only read what it is allowed to read.
- The **agent** (ChatGPT / Claude over MCP) turns the question into a traversal and explains the path in its answer.
- Stack: Relate + Python for the export, the ERP (CodeIgniter / PHP / MySQL), and MCP for the agent connection.

## Challenges we ran into

- **Read-only or nothing.** The ERP is a live system. The export had to be provably one-way: if the graph ever wrote back, the whole design would be unsafe. That constraint shaped the architecture more than any feature did.
- **No free-form Cypher from the agent.** Letting an agent write its own queries is convenient and dangerous. The allowlist was the compromise: the agent asks, the tool translates, the graph only ever reads.
- **Honest demo data.** The ERP's data is test data (the clients in the demos are test records). The story and the README say so plainly instead of dressing it up as a real customer base.
- **Time.** The build landed in the same week as the final delivery of another hackathon (Hackatón México, delivery December 12). The scope was cut to one thing done well: the impact question, end to end.

## Accomplishments that we're proud of

- **One question, answered end to end.** The whole project exists to answer a single question — *if a supplier fails, what breaks?* — from chat, through the graph, back to chat with the full chain. Nothing else was allowed to grow around it.
- **The graph never touches the live ERP.** The export is read-only by design, and the agent can only read through an allowlist of queries. The safety of the system is an accomplishment, not a footnote: the ERP keeps running while the agent reasons over its copy.
- **Answers you can audit.** Every answer comes with its path — supplier to product to sale to client. The agent doesn't just say what's affected; it shows why.
- **Built on a real system, not a toy dataset.** The graph is fed by a real ERP with real tables, and the agent is the same MCP setup already demoed answering stock questions by chat. Nothing in the demo is data invented for the hackathon.
- **Generic by construction.** The export is a mapping, not a rewrite of one ERP. The same graph can sit on top of any ERP — GrafoERP is a pattern, not a one-off.
- **Scoped to finish.** Built in the same week as another hackathon's final delivery, so the scope was cut to the impact question done well instead of five half-built features.

## What we learned

- The shape of the question decides the tool. Lookups belong to SQL, documents belong to RAG, and *impact* belongs to a graph. I had been answering graph questions with the wrong tools.
- A graph is not a feature you bolt on; it is the product. The moment the recommendation or the answer depends on a path between things, the graph is the core and everything else is plumbing.
- Security is a design decision, not a filter you add later. Read-first, an allowlist of queries, and a persistent store the judges can open — those choices were made before the first line of code.

## What's next

- Add worksites (*obras*) as nodes, so the impact of a supplier failure reaches the job site, not just the sale.
- Confirmed write-back: let the agent prepare a purchase order from a low-stock alert, but only create it after the owner's confirmation — nothing moves without confirmation, the same rule as the ERP demos.
- The recommendation layer: use the same graph to suggest products ("customers who bought this also bought…") with the path as the explanation.
- Any ERP: the export is a mapping, not a rewrite, so the same graph can sit on top of another system.
