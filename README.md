
# workbench

Persistent, sandboxed, LLM-native development environment (engine + CLI).

- engine/: FastAPI server that manages persistent Docker workspaces (containers) with mounted host dirs, logs every action in SQLite.
- cli/: Typer-based CLI `wb` to drive the engine (create/list/exec/attach/clone/apply-patch/history).

Quick start below.
