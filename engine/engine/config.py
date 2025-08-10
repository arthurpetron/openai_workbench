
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
