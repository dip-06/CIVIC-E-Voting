import json
import secrets
from typing import Dict, List, Tuple
from phe import paillier
import hashlib
import os
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import math

GENESIS_HASH = "0" * 64  # the hash "before" the first vote

KEY_DIR = Path(__file__).parent.parent / "keys"
PRIVATE_KEY_PATH = KEY_DIR / "election_private_key.pem"
PUBLIC_KEY_PATH = KEY_DIR / "election_public_key.pem"


def row_hash(encrypted_ballot: str, previous_hash: str) -> str:
    payload = (encrypted_ballot + previous_hash).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def merkle_root(hashes: list[str]) -> str:
    if not hashes:
        return GENESIS_HASH
    level = list(hashes)
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        level = [
            hashlib.sha256((level[i] + level[i + 1]).encode("utf-8")).hexdigest()
            for i in range(0, len(level), 2)
        ]
    return level[0]


def ensure_election_keypair() -> None:
    KEY_DIR.mkdir(exist_ok=True)
    if PRIVATE_KEY_PATH.exists() and PUBLIC_KEY_PATH.exists():
        return

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with open(PRIVATE_KEY_PATH, "wb") as f:
        f.write(
            private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )
    with open(PUBLIC_KEY_PATH, "wb") as f:
        f.write(
            private_key.public_key().public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )


def get_election_public_key_pem() -> str:
    ensure_election_keypair()
    return PUBLIC_KEY_PATH.read_text()

KEYS_DIR = Path("keys")
BLIND_PRIV_PATH = KEYS_DIR / "blind_signing_private.pem"
BLIND_PUB_PATH = KEYS_DIR / "blind_signing_public.pem"


def ensure_blind_signing_keypair() -> None:
    KEYS_DIR.mkdir(parents=True, exist_ok=True)
    if BLIND_PRIV_PATH.exists() and BLIND_PUB_PATH.exists():
        return

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )

    BLIND_PRIV_PATH.write_bytes(priv_pem)
    BLIND_PUB_PATH.write_bytes(pub_pem)


def get_blind_signing_public_params() -> dict[str, str | int]:
    ensure_blind_signing_keypair()
    pub_pem = BLIND_PUB_PATH.read_bytes()
    public_key = serialization.load_pem_public_key(pub_pem)
    numbers = public_key.public_numbers()
    return {
        "n": str(numbers.n),
        "e": numbers.e,
        "public_key_pem": pub_pem.decode("utf-8"),
    }


def sign_blinded_value(blinded_int: int) -> int:
    ensure_blind_signing_keypair()
    private_key = serialization.load_pem_private_key(
        BLIND_PRIV_PATH.read_bytes(),
        password=None,
    )
    priv_nums = private_key.private_numbers()
    n = priv_nums.public_numbers.n
    d = priv_nums.d

    if blinded_int <= 0 or blinded_int >= n:
        raise ValueError("Blinded token must be an integer in range 1 <= m' < n.")
    if math.gcd(blinded_int, n) != 1:
        raise ValueError("Blinded token must be coprime to modulus n.")

    return pow(blinded_int, d, n)


def token_to_message_int(token_str: str, n: int) -> int:
    digest = hashlib.sha256(token_str.encode("utf-8")).digest()
    msg_int = int.from_bytes(digest, byteorder="big") % n
    return msg_int if msg_int > 0 else 1


def verify_unblinded_token(token_str: str, signature_int: int) -> bool:
    ensure_blind_signing_keypair()
    public_key = serialization.load_pem_public_key(BLIND_PUB_PATH.read_bytes())
    pub_nums = public_key.public_numbers()
    n = pub_nums.n
    e = pub_nums.e

    if signature_int <= 0 or signature_int >= n:
        return False

    msg_int = token_to_message_int(token_str, n)
    recovered_msg_int = pow(signature_int, e, n)
    return recovered_msg_int == msg_int


def hash_token(token_str: str) -> str:
    return hashlib.sha256(token_str.encode("utf-8")).hexdigest()

PAILLIER_PRIV_PATH = Path("keys/paillier_private.json")
PAILLIER_PUB_PATH = Path("keys/paillier_public.json")


def _is_probable_prime(n: int, rounds: int = 20) -> bool:
    if n < 2:
        return False
    small_primes = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)
    for sp in small_primes:
        if n == sp:
            return True
        if n % sp == 0:
            return False

    d = n - 1
    s = 0
    while d % 2 == 0:
        d //= 2
        s += 1

    for _ in range(rounds):
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _next_prime(start: int) -> int:
    candidate = start if start % 2 == 1 else start + 1
    while not _is_probable_prime(candidate):
        candidate += 2
    return candidate


def ensure_paillier_keypair(key_size: int = 2048) -> None:
    Path("keys").mkdir(parents=True, exist_ok=True)
    if PAILLIER_PRIV_PATH.exists() and PAILLIER_PUB_PATH.exists():
        return

    pub_key, priv_key = paillier.generate_paillier_keypair(n_length=key_size)
    PAILLIER_PUB_PATH.write_text(json.dumps({"n": str(pub_key.n)}), encoding="utf-8")
    PAILLIER_PRIV_PATH.write_text(
        json.dumps(
            {
                "n": str(priv_key.public_key.n),
                "p": str(priv_key.p),
                "q": str(priv_key.q),
            }
        ),
        encoding="utf-8",
    )


def get_paillier_public_key() -> paillier.PaillierPublicKey:
    ensure_paillier_keypair()
    data = json.loads(PAILLIER_PUB_PATH.read_text(encoding="utf-8"))
    return paillier.PaillierPublicKey(n=int(data["n"]))


def _load_paillier_private_key() -> paillier.PaillierPrivateKey:
    ensure_paillier_keypair()
    data = json.loads(PAILLIER_PRIV_PATH.read_text(encoding="utf-8"))
    pub = paillier.PaillierPublicKey(n=int(data["n"]))
    return paillier.PaillierPrivateKey(
        public_key=pub,
        p=int(data["p"]),
        q=int(data["q"]),
    )


def split_tally_private_key(threshold: int = 3, total_shares: int = 5) -> dict:
    if not (2 <= threshold <= total_shares):
        raise ValueError("threshold must be between 2 and total_shares.")

    priv = _load_paillier_private_key()
    secret_bytes = json.dumps({"p": str(priv.p), "q": str(priv.q)}).encode("utf-8")
    secret_int = int.from_bytes(secret_bytes, byteorder="big")

    prime = _next_prime(secret_int + secrets.randbelow(10**6) + 2)
    coeffs = [secret_int] + [secrets.randbelow(prime - 1) + 1 for _ in range(threshold - 1)]

    shares = []
    for x in range(1, total_shares + 1):
        y = 0
        x_pow = 1
        for c in coeffs:
            y = (y + c * x_pow) % prime
            x_pow = (x_pow * x) % prime
        shares.append({"index": x, "value": str(y)})

    return {
        "threshold": threshold,
        "total_shares": total_shares,
        "prime": str(prime),
        "shares": shares,
    }


def reconstruct_paillier_private_key(
    prime_str: str,
    shares: List[Tuple[int, int]],
) -> paillier.PaillierPrivateKey:
    prime = int(prime_str)
    if len(shares) < 2:
        raise ValueError("At least 2 shares are required.")

    secret_int = 0
    k = len(shares)
    for i in range(k):
        xi, yi = shares[i]
        num = 1
        den = 1
        for j in range(k):
            if i == j:
                continue
            xj, _ = shares[j]
            num = (num * (-xj % prime)) % prime
            den = (den * ((xi - xj) % prime)) % prime
        lagrange_coeff = (num * pow(den, -1, prime)) % prime
        secret_int = (secret_int + (yi % prime) * lagrange_coeff) % prime

    byte_len = (secret_int.bit_length() + 7) // 8
    payload = json.loads(secret_int.to_bytes(byte_len, byteorder="big").decode("utf-8"))
    pub = paillier.PaillierPublicKey(n=int(payload["n"]) if "n" in payload else get_paillier_public_key().n)
    return paillier.PaillierPrivateKey(
        public_key=pub,
        p=int(payload["p"]),
        q=int(payload["q"]),
    )


def aggregate_and_decrypt_tally(
    encrypted_ballots: List[str],
    candidate_ids: List[int],
    priv_key: paillier.PaillierPrivateKey,
) -> Dict[int, int]:
    pub_key = priv_key.public_key
    totals_enc: Dict[int, paillier.EncryptedNumber | None] = {cid: None for cid in candidate_ids}

    for raw_ballot in encrypted_ballots:
        ballot_map = json.loads(raw_ballot)
        for cid in candidate_ids:
            key = str(cid)
            if key not in ballot_map:
                raise ValueError(f"Ballot missing encrypted entry for candidate_id={cid}.")
            item = ballot_map[key]
            enc_num = paillier.EncryptedNumber(
                pub_key,
                int(item["ciphertext"]),
                int(item["exponent"]),
            )
            totals_enc[cid] = enc_num if totals_enc[cid] is None else totals_enc[cid] + enc_num

    results: Dict[int, int] = {}
    for cid in candidate_ids:
        if totals_enc[cid] is None:
            results[cid] = 0
        else:
            results[cid] = int(priv_key.decrypt(totals_enc[cid]))
    return results
