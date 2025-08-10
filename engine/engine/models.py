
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
