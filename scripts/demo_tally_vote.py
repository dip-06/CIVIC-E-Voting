import hashlib
import math
import secrets
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.paillier_tally import encode_ballot  # noqa: E402

BASE = "http://127.0.0.1:8000"

CHOICES = [0, 0, 1, 2, 0]


def cast_one_vote(i, choice, n_sign, e_sign, n_paillier, num_candidates, stamp):
    email = f"tally_voter{i}_{stamp}@example.edu"
    requests.post(f"{BASE}/auth/register", json={"email": email}).raise_for_status()
    code = input(f"[voter {i}] OTP for {email} (see server console): ").strip()
    r = requests.post(f"{BASE}/auth/verify-otp", json={"email": email, "code": code})
    r.raise_for_status()
    jwt = r.json()["access_token"]

    token = secrets.token_hex(32)
    h = int.from_bytes(hashlib.sha256(token.encode()).digest(), "big") % n_sign
    while True:
        blind = secrets.randbelow(n_sign - 3) + 2
        if math.gcd(blind, n_sign) == 1:
            break
    blinded = (h * pow(blind, e_sign, n_sign)) % n_sign

    r = requests.post(
        f"{BASE}/tokens/request",
        json={"blinded_token_hex": format(blinded, "x")},
        headers={"Authorization": f"Bearer {jwt}"},
    )
    r.raise_for_status()
    signature = (int(r.json()["blind_signature_hex"], 16) * pow(blind, -1, n_sign)) % n_sign

    ballot = encode_ballot(n_paillier, choice, num_candidates)
    r = requests.post(
        f"{BASE}/votes/cast-anonymous",
        json={"token": token, "signature_hex": format(signature, "x"), "encrypted_ballot": ballot},
    )
    print(f"[voter {i}] cast status={r.status_code}")
    r.raise_for_status()


def main():
    key = requests.get(f"{BASE}/tally/public-key")
    key.raise_for_status()
    key = key.json()
    n_paillier = int(key["n_hex"], 16)
    candidates = key["candidates"]

    sign = requests.get(f"{BASE}/tokens/signing-public-key").json()
    n_sign, e_sign = int(sign["n_hex"], 16), sign["e"]

    print(f"Candidates: {candidates}")
    expected = [0] * len(candidates)
    stamp = int(time.time())
    for i, choice in enumerate(CHOICES, start=1):
        cast_one_vote(i, choice % len(candidates), n_sign, e_sign, n_paillier, len(candidates), stamp)
        expected[choice % len(candidates)] += 1

    print("\nDone. Expected tally from this run:",
          dict(zip(candidates, expected)))
    print("Now run: python scripts/committee_decrypt.py")


if __name__ == "__main__":
    main()
