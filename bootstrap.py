# 1) make a clean folder and drop in the bootstrapper
# mkdir -p workbench && cd workbench
# python3 - <<'PY'

from pathlib import Path
import textwrap, json

def w(path, content):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content, encoding="utf-8")

# --- ROOT ---
w("README.md", textwrap.dedent("""
# workbench

Persistent, sandboxed, LLM-native development environment (engine + CLI).

- engine/: FastAPI server that manages persistent Docker workspaces (containers) with mounted host dirs, logs every action in SQLite.
- cli/: Typer-based CLI `wb` to drive the engine (create/list/exec/attach/clone/apply-patch/history).

Quick start below.
"""))

# --- ENGINE ---
w("engine/pyproject.toml", textwrap.dedent("""
[project]
name = "wb-engine"
version = "0.1.0"
description = "Workbench engine: persistent Docker workspaces and APIs"
readme = "README.md"
requires-python = ">=3.10"
dependencies = [
  "fastapi>=0.115",
  "uvicorn>=0.30",
  "pydantic>=2.8",
  "docker>=7.0",
  "sqlite-utils>=3.36",
  "python-multipart>=0.0.9",
  "requests>=2.32"
]

[project.scripts]
wb-engine = "engine.main:main"
"""))
w("engine/README.md", "Workbench Engine\n")
w("engine/engine/__init__.py", "")
w("engine/engine/config.py", textwrap.dedent("""
from __future__ import annotations
from pathlib import Path
from pydantic import BaseModel

class Settings(BaseModel):
    root_dir: Path = Path.home() / ".workbench"
    docker_image: str = "alpine:3.19"
    install_cmd: str = "apk add --no-cache bash coreutils git nano vim make curl python3 py3-pip"
    default_shell: str = "/bin/sh"
    nonroot_user: str = "developer"
    nonroot_uid: int = 1000
    nonroot_gid: int = 1000

settings = Settings()
"""))
w("engine/engine/models.py", textwrap.dedent("""
from __future__ import annotations
from pydantic import BaseModel, Field
from typing import Optional, List, Dict

class WorkspaceCreate(BaseModel):
    name: str
    no_net: bool = False

class WorkspaceInfo(BaseModel):
    id: str
    name: str
    container: str
    path: str

class ExecRequest(BaseModel):
    cmd: List[str] = Field(..., description="Command and args to run inside the workspace container")
    cwd: Optional[str] = "/workspace"
    env: Dict[str, str] = {}

class ExecResult(BaseModel):
    exit_code: int
    stdout: str
    stderr: str

class CloneRequest(BaseModel):
    repo: str
    branch: Optional[str] = None
    into: Optional[str] = None

class PatchRequest(BaseModel):
    diff: str
    title: str = "llm patch"
    message: Optional[str] = None

class PRRequest(BaseModel):
    repo: str  # owner/name
    base: str = "main"
    title: str
    body: str = ""
"""))

w("engine/engine/history.py", textwrap.dedent(r"""
from __future__ import annotations
import sqlite3, json, time
from pathlib import Path
from typing import Any, Dict, List

class History:
    def __init__(self, dbpath: Path):
        self.dbpath = dbpath
        self._init()

    def _init(self) -> None:
        self.dbpath.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.dbpath) as con:
            con.execute('''CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                kind TEXT NOT NULL,
                payload TEXT NOT NULL
            )''')
            con.commit()

    def append(self, kind: str, payload: Dict[str, Any]) -> int:
        with sqlite3.connect(self.dbpath) as con:
            cur = con.execute("INSERT INTO events(ts,kind,payload) VALUES(?,?,?)",
                              (time.time(), kind, json.dumps(payload)))
            con.commit()
            return cur.lastrowid

    def all(self) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.dbpath) as con:
            rows = con.execute("SELECT id,ts,kind,payload FROM events ORDER BY id").fetchall()
        out = []
        for i, ts, k, p in rows:
            out.append({"id": i, "ts": ts, "kind": k, "payload": json.loads(p)})
        return out
"""))
w("engine/engine/docker_manager.py", textwrap.dedent(r"""
from __future__ import annotations
import docker, shlex, uuid
from pathlib import Path
from typing import Dict, List, Optional
from .config import settings
from .history import History

class DockerManager:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.client = docker.from_env()

    def _workspace_dir(self, wid: str) -> Path:
        return self.root / "workspaces" / wid

    def _container_name(self, wid: str) -> str:
        return f"wb-{wid}"

    def _history(self, wid: str) -> History:
        return History(self._workspace_dir(wid) / "history.sqlite3")

    def create_workspace(self, name: str, no_net: bool = False) -> Dict:
        wid = str(uuid.uuid4())[:8]
        wdir = self._workspace_dir(wid)
        wdir.mkdir(parents=True, exist_ok=True)
        (wdir / "name.txt").write_text(name, encoding="utf-8")
        self.client.images.pull(settings.docker_image)
        host_config = self.client.api.create_host_config(
            binds={str(wdir): {"bind": "/workspace", "mode": "rw"}},
            network_mode=None if not no_net else "none",
            security_opt=["no-new-privileges:true"]
        )
        container = self.client.api.create_container(
            image=settings.docker_image,
            name=self._container_name(wid),
            command=["sh", "-c", "while :; do sleep 86400; done"],
            tty=True,
            host_config=host_config,
            working_dir="/workspace",
            user=f"{settings.nonroot_uid}:{settings.nonroot_gid}"
        )
        cid = container.get("Id")
        self.client.api.start(cid)
        self.exec(wid, ["sh", "-lc", settings.install_cmd])
        self._history(wid).append("create", {"name": name, "no_net": no_net})
        return {"id": wid, "name": name, "container": self._container_name(wid), "path": str(wdir)}

    def list_workspaces(self) -> List[Dict]:
        out = []
        base = self.root / "workspaces"
        if not base.exists():
            return out
        for p in base.iterdir():
            if not p.is_dir():
                continue
            wid = p.name
            name = (p / "name.txt").read_text(encoding="utf-8") if (p / "name.txt").exists() else wid
            out.append({"id": wid, "name": name, "container": self._container_name(wid), "path": str(p)})
        return out

    def exec(self, wid: str, cmd: List[str], cwd: Optional[str] = "/workspace", env: Dict[str,str] = {}) -> Dict:
        cname = self._container_name(wid)
        envlist = [f"{k}={v}" for k,v in env.items()]
        exec_id = self.client.api.exec_create(container=cname, cmd=cmd, workdir=cwd,
                                              user=f"{settings.nonroot_uid}:{settings.nonroot_gid}",
                                              environment=envlist, tty=False)
        out = self.client.api.exec_start(exec_id, stream=False, demux=True)
        exit_code = self.client.api.exec_inspect(exec_id)["ExitCode"]
        stdout, stderr = out if isinstance(out, tuple) else (out, b"")
        self._history(wid).append("exec", {"cmd": cmd, "cwd": cwd, "env": env, "exit": exit_code})
        return {"exit_code": exit_code,
                "stdout": (stdout or b"").decode("utf-8", errors="replace"),
                "stderr": (stderr or b"").decode("utf-8", errors="replace")}

    def attach_hint(self, wid: str) -> str:
        return f"docker exec -it {self._container_name(wid)} {settings.default_shell}"

    def clone(self, wid: str, repo: str, branch: Optional[str], into: Optional[str]) -> Dict:
        cmd = ["sh", "-lc", f"git clone {shlex.quote(repo)} {shlex.quote(into or '')}".strip()]
        r = self.exec(wid, cmd)
        if r["exit_code"] != 0:
            return r
        if branch:
            repo_dir = into or Path(repo).name.removesuffix(".git")
            r2 = self.exec(wid, ["sh", "-lc", f"cd {shlex.quote(repo_dir)} && git checkout {shlex.quote(branch)}"])
            return {"clone": r, "checkout": r2}
        return r

    def apply_patch(self, wid: str, diff_text: str, title: str, message: Optional[str]) -> Dict:
        patch_path = self._workspace_dir(wid) / "llm.patch"
        patch_path.write_text(diff_text, encoding="utf-8")
        r = self.exec(wid, ["sh","-lc", "git rev-parse --is-inside-work-tree || (echo 'not a git repo in /workspace' >&2; exit 2)"])
        if r["exit_code"] != 0:
            return r
        r2 = self.exec(wid, ["sh","-lc", "git checkout -b llm-patch-$(date +%s)"])
        if r2["exit_code"] != 0:
            return r2
        r3 = self.exec(wid, ["sh","-lc", "git apply --index /workspace/llm.patch"])
        if r3["exit_code"] != 0:
            return r3
        msg = message or title
        r4 = self.exec(wid, ["sh","-lc", f"git commit -m {shlex.quote(msg)}"])
        return {"status": "applied", "steps": [r, r2, r3, r4]}
"""))
w("engine/engine/github.py", textwrap.dedent("""
from __future__ import annotations
import os, requests
from typing import Dict

GITHUB_API = os.environ.get("GITHUB_API", "https://api.github.com")

class GH:
    def __init__(self, token: str | None = None):
        tok = token or os.environ.get("GITHUB_TOKEN")
        if not tok:
            raise RuntimeError("GITHUB_TOKEN required")
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"})

    def create_pr(self, repo: str, head: str, base: str, title: str, body: str) -> Dict:
        r = self.s.post(f"{GITHUB_API}/repos/{repo}/pulls",
                        json={"title": title, "head": head, "base": base, "body": body})
        r.raise_for_status()
        return r.json()
"""))
w("engine/engine/main.py", textwrap.dedent("""
from __future__ import annotations
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from typing import List
from .config import settings
from .docker_manager import DockerManager
from .models import *
from .history import History
from .github import GH

mgr = DockerManager(settings.root_dir)
app = FastAPI(title="Workbench Engine", version="0.1.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

@app.get("/ping")
def ping():
    return {"ok": True}

@app.post("/workspaces", response_model=WorkspaceInfo)
def create_ws(req: WorkspaceCreate):
    return mgr.create_workspace(req.name, no_net=req.no_net)

@app.get("/workspaces", response_model=List[WorkspaceInfo])
def list_ws():
    return mgr.list_workspaces()

@app.post("/workspaces/{wid}/exec", response_model=ExecResult)
def exec_cmd(wid: str, req: ExecRequest):
    return mgr.exec(wid, req.cmd, cwd=req.cwd, env=req.env)

@app.post("/workspaces/{wid}/clone")
def clone_repo(wid: str, req: CloneRequest):
    return mgr.clone(wid, req.repo, req.branch, req.into)

@app.post("/workspaces/{wid}/apply_patch")
def apply_patch(wid: str, req: PatchRequest):
    return mgr.apply_patch(wid, req.diff, req.title, req.message)

@app.get("/workspaces/{wid}/attach_hint")
def attach_hint(wid: str):
    return {"cmd": mgr.attach_hint(wid)}

@app.post("/workspaces/{wid}/pr")
def open_pr(wid: str, req: PRRequest):
    gh = GH()
    return gh.create_pr(repo=req.repo, head="HEAD", base=req.base, title=req.title, body=req.body)

@app.get("/workspaces/{wid}/history")
def history(wid: str):
    return History(settings.root_dir / "workspaces" / wid / "history.sqlite3").all()

def main():
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
"""))

# --- CLI ---
w("cli/pyproject.toml", textwrap.dedent("""
[project]
name = "wb-cli"
version = "0.1.0"
description = "Workbench CLI"
readme = "README.md"
requires-python = ">=3.10"
dependencies = ["typer>=0.12", "requests>=2.32"]

[project.scripts]
wb = "wb_cli.main:app"
"""))
w("cli/README.md", "Workbench CLI\n")
w("cli/wb_cli/__init__.py", "")
w("cli/wb_cli/main.py", textwrap.dedent("""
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
    typer.echo("Run this to attach:\n" + r["cmd"])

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
"""))

print("OK: files written.")

# 2) create & activate two editable packages (engine + cli)
# python3 -m pip install -e engine -e cli

# 3) run engine (new terminal) and use the CLI
# terminal A:
#   uvicorn engine.engine.main:app --reload
# terminal B:
#   wb ping && wb ws create --name myspace && wb ws list
#   wb ws attach --id <id>   # prints docker exec command to run for a shell
