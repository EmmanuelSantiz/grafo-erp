"""Centralized runtime configuration for GrafoERP (works offline with zero API keys)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

def _detect_project_root() -> Path:
    cwd = Path.cwd()
    if (cwd / "sources").is_dir():
        return cwd
    pkg_parent = Path(__file__).resolve().parents[2]
    if (pkg_parent / "sources").is_dir():
        return pkg_parent
    return cwd


PROJECT_ROOT = _detect_project_root()


@dataclass(frozen=True)
class Settings:
    db_path: Path
    sources_dir: Path
    pey_mode: str
    pey_base_url: str
    pey_api_key: str
    mcp_transport: str
    mcp_host: str
    mcp_port: int
    web_host: str
    web_port: int


def get_settings() -> Settings:
    raw_db = os.getenv("GRAFO_ERP_DB_PATH", "data/grafo_erp.rl")
    db_path = Path(raw_db)
    if not db_path.is_absolute():
        db_path = PROJECT_ROOT / db_path

    raw_sources = os.getenv("GRAFO_ERP_SOURCES_DIR", "sources")
    sources_dir = Path(raw_sources)
    if not sources_dir.is_absolute():
        sources_dir = PROJECT_ROOT / sources_dir

    return Settings(
        db_path=db_path,
        sources_dir=sources_dir,
        pey_mode=os.getenv("PEY_MODE", "demo").strip().lower(),
        pey_base_url=os.getenv("PEY_BASE_URL", "https://api.pey.build/v1").rstrip("/"),
        pey_api_key=os.getenv("PEY_API_KEY", "").strip(),
        mcp_transport=os.getenv("MCP_TRANSPORT", "stdio").strip().lower(),
        mcp_host=os.getenv("MCP_HOST", "127.0.0.1").strip(),
        mcp_port=int(os.getenv("MCP_PORT", "8091")),
        web_host=os.getenv("WEB_HOST", "127.0.0.1").strip(),
        web_port=int(os.getenv("WEB_PORT", "8000")),
    )
