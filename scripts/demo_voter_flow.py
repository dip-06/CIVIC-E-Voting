import hashlib
import math
import random
import sys
import requests

BASE = "http://127.0.0.1:8000"


def log(label, value=""):
    print(f"\n[{label}] {value}")


def main():
    email = "voter_demo@example.edu"

    
    requests.post(f"{BASE}/auth/register", json={"email": email})
    code = input(f"Enter the OTP just printed in the server console for {email}: ").strip()

    resp = requests.post(f"{BASE}/auth/verify-otp", json={"email": email, "code": code})
    resp.raise_for_status()
    access_token = resp.json()["access_token"]
    log("Got JWT", access_token[:24] + "...")

    # 3. Fetch the server's token-signing public key (n, e)
    resp = requests.get(f"{BASE}/tokens/signing-public-key")
    resp.raise_for_status()
    key = resp.json()
    n = int(key["n_hex"], 16)
    e = key["e"]
    log("Signing modulus n bit-length", n.bit_length())

    token = hex(random.getrandbits(256))[2:]
    h = int.from_bytes(hashlib.sha256(token.encode()).digest(), "big") % n

    while True:
        r = random.randrange(2, n - 1)
        if math.gcd(r, n) == 1:
            break

    blinded = (h * pow(r, e, n)) % n
    log("Voter's private token (never sent to server)", token)
    log("Blinded value sent to server", hex(blinded)[:40] + "...")

    headers = {"Authorization": f"Bearer {access_token}"}
    resp = requests.post(
        f"{BASE}/tokens/request",
        json={"blinded_token_hex": format(blinded, "x")},
        headers=headers,
    )
    if resp.status_code != 200:
        print("Token request failed:", resp.status_code, resp.text)
        sys.exit(1)
    blind_sig = int(resp.json()["blind_signature_hex"], 16)
    log("Received blind signature from server")

    r_inv = pow(r, -1, n)
    signature = (blind_sig * r_inv) % n
    log("Unblinded signature computed locally")

    resp = requests.post(
        f"{BASE}/votes/cast-anonymous",
        json={
            "token": token,
            "signature_hex": format(signature, "x"),
            "encrypted_ballot": "U2FtcGxlQ2lwaGVydGV4dA==",
        },
    )
    log("Cast anonymous vote", f"status={resp.status_code}")
    print(resp.json())

    if resp.status_code == 200:
        print("\n✅ Success — voted with ZERO identity information in this request.")

    resp2 = requests.post(
        f"{BASE}/votes/cast-anonymous",
        json={
            "token": token,
            "signature_hex": format(signature, "x"),
            "encrypted_ballot": "QW5vdGhlcg==",
        },
    )
    log("Attempted double-spend of same token", f"status={resp2.status_code}")
    print(resp2.json())
    if resp2.status_code == 409:
        print("✅ Correctly rejected — one token can't vote twice.")


if __name__ == "__main__":
    main()