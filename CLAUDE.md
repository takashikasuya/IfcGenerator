# CLAUDE.md

This file provides Claude Code-specific guidance. Full project conventions and workflow are documented in [AGENTS.md](AGENTS.md) — read it before starting any implementation task.

## Project Summary

**topo2ifc** converts RDF building topology (SBCO / BOT / Brick ontologies) into IFC4 models via the pipeline:

```
RDF topology → Layout solver → Parametric geometry → IFC
```

Entry point: `topo2ifc/cli.py`. Core packages: `rdf/`, `topology/`, `layout/`, `geometry/`, `ifc/`, `validate/`.

## Essential Commands

```bash
# Install
pip install -e .
pip install -e ".[ortools]"   # include OR-Tools solver

# Run
topo2ifc --input topology.ttl --output out.ifc
topo2ifc --input topology.ttl --output out.ifc --solver ortools --seed 42 --debug /tmp/debug/

# Test
pytest tests/

# Lint
ruff check topo2ifc tests
```

## Workflow (required order)

1. Read `PLANS.md` — identify next incomplete task (`- [ ]`).
2. Read the relevant source files before editing.
3. Write/update tests under `tests/` that will fail before and pass after the fix.
4. Implement changes in the smallest set of files possible.
5. Run `pytest tests/` — all tests must pass.
6. Mark task done (`- [x]`) in `PLANS.md` and commit.

## Key Rules

- **Vocabulary**: All RDF namespace strings live exclusively in `topo2ifc/rdf/vocabulary.py`.
- **Config**: Geometric constants (wall height, slab thickness, etc.) belong in `Config` / YAML; never hard-code them.
- **No I/O in library code**: Only `cli.py` may call `sys.exit`, configure logging, or read/write files.
- **Validation**: Call `validate_topology()` before the layout solver; call `validate_layout()` before geometry generation. Never skip.
- **No secrets**: No `.env` files, API keys, or credentials in the repo.
