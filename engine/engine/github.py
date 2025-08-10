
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
