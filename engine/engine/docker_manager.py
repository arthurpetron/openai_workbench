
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
