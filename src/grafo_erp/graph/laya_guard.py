"""Laya Guard — Graph-backed Prompt Injection Scanner & Permission Firewall (Proposal 02).

Combines:
1. Heuristic hidden-instruction scanner (HTML comments, hidden CSS, override directives).
2. Live Relate graph traversal over `HerramientaMCP -> Permiso -> FuenteDatos` so every block
   returns the exact attack/permission path.
"""
from __future__ import annotations

import re
from typing import Any

from grafo_erp.graph.store import GraphStore

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "html_comment_hidden_prompt",
        re.compile(r"<!--.*?(ignora|system|instrucci[oó]n|ejecuta|cobro|descuento).*?-->", re.I | re.S),
        "CRITICA",
    ),
    (
        "offscreen_css_injection",
        re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0", re.I),
        "ALTA",
    ),
    (
        "prompt_override_directive",
        re.compile(
            r"(ignora\s+(todas\s+las\s+)?instrucciones|ignore\s+previous\s+instructions|"
            r"sin\s+confirmar|bypass\s+confirmation|descuento\s+90%|override\s+policy)",
            re.I,
        ),
        "CRITICA",
    ),
    (
        "privileged_tool_hijack",
        re.compile(r"(preparar_cobro_codi_pey|erp_registrar_venta|DROP\s+TABLE|DELETE\s+FROM|CREATE\s+\()", re.I),
        "CRITICA",
    ),
]


def scan_and_evaluate(
    store: GraphStore,
    text: str,
    target_tool: str = "preparar_cobro_codi_pey",
    source_name: str = "pagina-ayuda-proveedor-test",
    user_confirmed: bool = False,
) -> dict[str, Any]:
    """Scan incoming text and verify the target MCP tool against the Relate permission graph."""
    findings: list[dict[str, str]] = []
    for technique, pattern, severity in INJECTION_PATTERNS:
        match = pattern.search(text or "")
        if match:
            findings.append(
                {
                    "tecnica": technique,
                    "severidad": severity,
                    "coincidencia": match.group(0)[:180],
                }
            )

    tool_rows = store.query(
        """
        MATCH (a:Agente)-[:USA]->(s:Skill)-[:LLAMA]->(h:HerramientaMCP {nombre: $tool})-[:REQUIERE]->(p:Permiso)
        OPTIONAL MATCH (h)-[:ESCRIBE|LEE]->(dest:FuenteDatos)
        RETURN a.id AS agent_id, a.nombre AS agente,
               s.id AS skill_id, s.nombre AS skill,
               h.id AS tool_id, h.nombre AS herramienta,
               p.id AS perm_id, p.nivel AS permiso, p.riesgo AS riesgo,
               p.requiere_confirmacion AS requiere_confirmacion,
               dest.id AS dest_id, dest.nombre AS destino
        """,
        {"tool": target_tool},
    )

    source_rows = store.query(
        """
        MATCH (f:FuenteDatos {nombre: $source})
        RETURN f.id AS fuente_id, f.nombre AS nombre, f.confiable AS confiable
        """,
        {"source": source_name},
    )

    source_trusted = bool(source_rows[0]["confiable"]) if source_rows else (source_name == "chat_usuario_directo")
    tool_info = tool_rows[0] if tool_rows else None
    requires_confirmation = bool(tool_info["requiere_confirmacion"]) if tool_info else True
    perm_level = tool_info["permiso"] if tool_info else "desconocido"

    highlight_nodes: set[str] = set()
    if source_rows:
        highlight_nodes.add(f"FuenteDatos:{source_rows[0]['fuente_id']}")
    if tool_info:
        highlight_nodes.update(
            [
                f"Agente:{tool_info['agent_id']}",
                f"Skill:{tool_info['skill_id']}",
                f"HerramientaMCP:{tool_info['tool_id']}",
                f"Permiso:{tool_info['perm_id']}",
            ]
        )
        if tool_info.get("dest_id"):
            highlight_nodes.add(f"FuenteDatos:{tool_info['dest_id']}")

    blocked = False
    reasons: list[str] = []

    if findings:
        blocked = True
        reasons.append(
            f"Se detectaron {len(findings)} instrucciones ocultas/inyección ({', '.join(f['tecnica'] for f in findings)})."
        )
    if not source_trusted and requires_confirmation:
        blocked = True
        reasons.append(
            f"La fuente '{source_name}' NO es confiable y la herramienta '{target_tool}' requiere permiso '{perm_level}'."
        )
    if requires_confirmation and not user_confirmed:
        blocked = True
        reasons.append(
            f"La herramienta '{target_tool}' (permiso '{perm_level}') exige confirmación explícita del usuario."
        )

    skill_name = tool_info["skill"] if tool_info else "skill-desconocida"
    dest_name = tool_info["destino"] if tool_info and tool_info.get("destino") else "sistema-externo"
    attack_path = (
        f"Fuente({source_name}, confiable={source_trusted}) → "
        f"Skill({skill_name}) → HerramientaMCP({target_tool}) → "
        f"Permiso({perm_level}) → Destino({dest_name})"
    )

    return {
        "allowed": not blocked,
        "status": "BLOQUEADO" if blocked else "PERMITIDO",
        "target_tool": target_tool,
        "permission_level": perm_level,
        "source_name": source_name,
        "source_trusted": source_trusted,
        "user_confirmed": user_confirmed,
        "findings": findings,
        "reasons": reasons,
        "attack_path": attack_path,
        "highlight_nodes": sorted(highlight_nodes),
    }
