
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
