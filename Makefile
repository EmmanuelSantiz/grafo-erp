.PHONY: setup build-graph build-graph-mysql test mcp mcp-http web check-secrets

UV ?= uv

setup:
	$(UV) sync --extra dev

build-graph:
	$(UV) run grafo-erp-build --source snapshot

build-graph-mysql:
	$(UV) run grafo-erp-build --source mysql

test:
	$(UV) run pytest -v

mcp:
	MCP_TRANSPORT=stdio $(UV) run grafo-erp-mcp

mcp-http:
	MCP_TRANSPORT=streamable-http $(UV) run grafo-erp-mcp

web:
	$(UV) run grafo-erp-web

check-secrets:
	@echo "Checking for accidental secrets or .env files..."
	@! git ls-files | grep -E '(^|/)\.env$$'
	@echo "Secret check passed."
