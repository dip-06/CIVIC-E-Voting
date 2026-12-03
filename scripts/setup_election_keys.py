import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.paillier_tally import generate_keypair, split_secret  # noqa: E402

PUBLIC_FILE = ROOT / "tally_public_key.json"
SHARES_DIR = ROOT / "scripts" / "shares"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", default="Alice,Bob,Carol")
    ap.add_argument("--threshold", type=int, default=3)
    ap.add_argument("--shares", type=int, default=5)
    ap.add_argument("--force", action="store_true", help="overwrite an existing election key")
    args = ap.parse_args()

    if PUBLIC_FILE.exists() and not args.force:
        print("tally_public_key.json already exists. Changing keys would make "
              "existing ballots undecryptable. Use --force to overwrite.")
        sys.exit(1)

    candidates = [c.strip() for c in args.candidates.split(",") if c.strip()]
    print("Generating 2048-bit Paillier key (a few seconds)...")
    n, p, q = generate_keypair()

    shares = split_secret(p, args.threshold, args.shares)

    PUBLIC_FILE.write_text(json.dumps({
        "n_hex": format(n, "x"),
        "candidates": candidates,
        "threshold": args.threshold,
        "total_shares": args.shares,
    }, indent=2))

    SHARES_DIR.mkdir(parents=True, exist_ok=True)
    for old in SHARES_DIR.glob("committee_member_*.json"):
        old.unlink()
    for x, y in shares:
        (SHARES_DIR / f"committee_member_{x}.json").write_text(json.dumps({
            "x": x,
            "y_hex": format(y, "x"),
            "n_hex": format(n, "x"),
            "threshold": args.threshold,
            "total_shares": args.shares,
        }, indent=2))

    print(f"\nCandidates : {candidates}")
    print(f"Public key : {PUBLIC_FILE}")
    print(f"Shares     : {args.shares} files in {SHARES_DIR} (any {args.threshold} can decrypt)")
    print("The full private key was not saved anywhere.")


if __name__ == "__main__":
    main()
