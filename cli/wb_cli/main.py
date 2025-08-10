
from __future__ import annotations
import os, json
from pathlib import Path
from typing import Optional, List
import requests
import typer

app = typer.Typer(add_completion=False, help="Workbench CLI (wb)")

def api_base() -> str:
    return os.environ.get("WB_ENGINE", "http://127.0.0.1:8000")

@app.command()
def ping():
    r = requests.get(f"{api_base()}/ping").json()
    typer.echo(r)

@app.group("ws")
def ws():
    pass

@ws.command("create")
def ws_create(name: str = typer.Option(...), no_net: bool = typer.Option(False)):
    r = requests.post(f"{api_base()}/workspaces", json={"name": name, "no_net": no_net}).json()
    typer.echo(json.dumps(r, indent=2))

@ws.command("list")
def ws_list():
    r = requests.get(f"{api_base()}/workspaces").json()
    typer.echo(json.dumps(r, indent=2))

@ws.command("exec")
def ws_exec(id: str, cmd: List[str], cwd: Optional[str] = "/workspace"):
    r = requests.post(f"{api_base()}/workspaces/{id}/exec", json={"cmd": cmd, "cwd": cwd}).json()
    typer.echo(json.dumps(r, indent=2))

@ws.command("attach")
def ws_attach(id: str):
    r = requests.get(f"{api_base()}/workspaces/{id}/attach_hint").json()
    typer.echo("Run this to attach:" + r["cmd"])

@ws.command("clone")
def ws_clone(id: str, repo: str, branch: Optional[str] = None, into: Optional[str] = None):
    r = requests.post(f"{api_base()}/workspaces/{id}/clone", json={"repo": repo, "branch": branch, "into": into}).json()
    typer.echo(json.dumps(r, indent=2))

@ws.command("apply-patch")
def ws_apply_patch(id: str, patch: Path, title: str = "llm patch", message: Optional[str] = None):
    diff_text = patch.read_text(encoding="utf-8")
    r = requests.post(f"{api_base()}/workspaces/{id}/apply_patch", json={"diff": diff_text, "title": title, "message": message}).json()
    typer.echo(json.dumps(r, indent=2))

@ws.command("history")
def ws_history(id: str):
    r = requests.get(f"{api_base()}/workspaces/{id}/history").json()
    typer.echo(json.dumps(r, indent=2))
