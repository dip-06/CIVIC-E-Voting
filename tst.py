import requests

resp = requests.post("http://127.0.0.1:8000/ledger/publish-root", timeout=20)
resp.raise_for_status()
data = resp.json()
print("Merkle root:", data["merkle_root"])
print("Commit URL: ", data["external_anchor"]["commit_url"])