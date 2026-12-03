"""
Committee tally ceremony.

  python scripts/committee_decrypt.py                      # uses all share files
  python scripts/committee_decrypt.py --publish            # also publishes results to the portal (needs ADMIN_API_KEY)
  python scripts/committee_decrypt.py scripts/shares/committee_member_1.json \
        scripts/shares/committee_member_3.json scripts/shares/committee_member_5.json

Steps
  1. fetch the server's encrypted totals
  2. INDEPENDENTLY recompute them from the public ledger (checks the server
     added honestly)
  3. combine >= threshold shares locally to rebuild the key
  4. decrypt ONLY the per-candidate totals (never an individual ballot)

Try it with just 2 shares: it must fail.
"""
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.paillier_tally import decrypt, recover_private_key, sum_ballots  # noqa: E402

BASE = "http://127.0.0.1:8000"


def main():
    publish = "--publish" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--publish"]
    paths = [Path(p) for p in args] or sorted((ROOT / "scripts" / "shares").glob("committee_member_*.json"))
    if not paths:
        print("No share files found. Run scripts/setup_election_keys.py first.")
        sys.exit(1)
    share_files = [json.loads(p.read_text()) for p in paths]
    shares = [(s["x"], int(s["y_hex"], 16)) for s in share_files]
    n = int(share_files[0]["n_hex"], 16)
    threshold = share_files[0]["threshold"]
    print(f"Using {len(shares)} share(s); threshold is {threshold}.")

    server = requests.get(f"{BASE}/tally/encrypted-sum")
    server.raise_for_status()
    server = server.json()
    candidates = server["candidates"]

    # Independent audit of the server's homomorphic sum.
    entries = requests.get(f"{BASE}/ledger/entries").json()
    mine, counted, skipped = sum_ballots(n, len(candidates), [e["encrypted_ballot"] for e in entries])
    if [format(t, "x") for t in mine] == server["encrypted_totals_hex"]:
        print(f"Audit OK: independent recomputation matches the server ({counted} ballots, {skipped} skipped as malformed).")
    else:
        print("AUDIT FAILED: server's encrypted totals differ from the ledger. Stop.")
        sys.exit(2)

    try:
        p, q = recover_private_key(n, shares)
    except ValueError as exc:
        print(f"\nCannot decrypt: {exc}")
        sys.exit(3)

    counts = [decrypt(n, p, q, t) for t in mine]
    print("\n=== FINAL TALLY ===")
    for name, c in zip(candidates, counts):
        print(f"  {name}: {c}")
    if sum(counts) != counted:
        print(f"\nWARNING: totals add up to {sum(counts)} but {counted} ballots were counted. "
              "At least one ballot was not a valid 0/1 vector (see limitations).")
    else:
        print(f"\nTotals add up to the {counted} ballots counted.")

    if publish:
        import os
        if sum(counts) != counted:
            print("Not publishing: totals do not match the ballot count.")
            sys.exit(4)
        r = requests.post(f"{BASE}/portal/results",
                          headers={"X-Admin-Key": os.environ.get("ADMIN_API_KEY", "")},
                          json={"ballots_counted": counted,
                                "results": [{"name": n_, "count": int(c)} for n_, c in zip(candidates, counts)]})
        print("Published to the portal." if r.ok else f"Publish failed: {r.status_code} {r.text}")


if __name__ == "__main__":
    main()
