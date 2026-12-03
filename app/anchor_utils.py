import base64
from datetime import datetime, timezone
import json
import os
from typing import Any, Dict, List, Optional
import requests


def anchor_merkle_root_github(merkle_root: str, entry_count: int) -> Dict[str, Any]:
    token = os.getenv("GITHUB_TOKEN", "").strip()
    repo = os.getenv("GITHUB_REPO", "").strip()
    branch = os.getenv("GITHUB_BRANCH", "main").strip()
    path = os.getenv("GITHUB_ANCHOR_PATH", "anchors/merkle_roots.json").strip()

    if not token or not repo:
        raise ValueError("GITHUB_TOKEN and GITHUB_REPO must be set for GitHub anchoring.")

    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2026-03-10",
    }

    existing_sha: Optional[str] = None
    records: List[Dict[str, Any]] = []

    get_resp = requests.get(url, headers=headers, params={"ref": branch}, timeout=15)
    if get_resp.status_code == 200:
        data = get_resp.json()
        existing_sha = data.get("sha")
        raw_content = base64.b64decode(data["content"]).decode("utf-8")
        records = json.loads(raw_content)
    elif get_resp.status_code != 404:
        get_resp.raise_for_status()

    anchored_at = datetime.now(timezone.utc).isoformat()
    records.append(
        {
            "merkle_root": merkle_root,
            "entry_count": entry_count,
            "anchored_at": anchored_at,
        }
    )

    encoded_content = base64.b64encode(
        json.dumps(records, indent=2).encode("utf-8")
    ).decode("utf-8")

    payload: Dict[str, Any] = {
        "message": f"Anchor Merkle root {merkle_root[:12]} ({entry_count} entries)",
        "content": encoded_content,
        "branch": branch,
    }
    if existing_sha:
        payload["sha"] = existing_sha

    put_resp = requests.put(url, headers=headers, json=payload, timeout=15)
    put_resp.raise_for_status()
    result = put_resp.json()

    return {
        "provider": "github",
        "repo": repo,
        "branch": branch,
        "path": path,
        "merkle_root": merkle_root,
        "entry_count": entry_count,
        "anchored_at": anchored_at,
        "commit_sha": result.get("commit", {}).get("sha"),
        "commit_url": result.get("commit", {}).get("html_url"),
    }