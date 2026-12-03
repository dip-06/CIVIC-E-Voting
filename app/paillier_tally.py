
import base64
import json
import math
import secrets

SHAMIR_PRIME = 2**1279 - 1

def generate_keypair(bits: int = 2048):
    """Return (n, p, q). Primes come from the `cryptography` library."""
    from cryptography.hazmat.primitives.asymmetric import rsa

    while True:
        nums = rsa.generate_private_key(public_exponent=65537, key_size=bits).private_numbers()
        p, q = nums.p, nums.q
        n = p * q
        if p != q and math.gcd(n, (p - 1) * (q - 1)) == 1:
            return n, p, q


def encrypt(n: int, m: int) -> int:
    if not 0 <= m < n:
        raise ValueError("plaintext out of range")
    n2 = n * n
    while True:
        r = secrets.randbelow(n - 1) + 1
        if math.gcd(r, n) == 1:
            break
    return ((1 + m * n) * pow(r, n, n2)) % n2


def decrypt(n: int, p: int, q: int, c: int) -> int:
    lam = math.lcm(p - 1, q - 1)
    mu = pow(lam, -1, n)
    u = pow(c, lam, n * n)
    return (((u - 1) // n) * mu) % n


def split_secret(secret: int, threshold: int, shares: int):
    if not 2 <= threshold <= shares:
        raise ValueError("need 2 <= threshold <= shares")
    if not 0 <= secret < SHAMIR_PRIME:
        raise ValueError("secret too large for the Shamir field")
    coeffs = [secret] + [secrets.randbelow(SHAMIR_PRIME) for _ in range(threshold - 1)]
    out = []
    for x in range(1, shares + 1):
        y = 0
        for c in reversed(coeffs):
            y = (y * x + c) % SHAMIR_PRIME
        out.append((x, y))
    return out


def combine_shares(shares):
    xs = [x for x, _ in shares]
    if len(set(xs)) != len(xs):
        raise ValueError("duplicate shares")
    secret = 0
    for i, (xi, yi) in enumerate(shares):
        num, den = 1, 1
        for j, (xj, _) in enumerate(shares):
            if i != j:
                num = (num * -xj) % SHAMIR_PRIME
                den = (den * (xi - xj)) % SHAMIR_PRIME
        secret = (secret + yi * num * pow(den, -1, SHAMIR_PRIME)) % SHAMIR_PRIME
    return secret


def recover_private_key(n: int, shares):
    """Rebuild (p, q) from shares of p. Raises ValueError if the shares are
    too few or wrong (p must divide n exactly)."""
    p = combine_shares(shares)
    if p < 2 or n % p != 0:
        raise ValueError("shares do not reconstruct a valid key (not enough or wrong shares)")
    return p, n // p


def encode_ballot(n: int, choice: int, num_candidates: int) -> str:
    """Voter side: one Paillier ciphertext per candidate, packed as base64 JSON."""
    if not 0 <= choice < num_candidates:
        raise ValueError("choice out of range")
    cts = [encrypt(n, 1 if i == choice else 0) for i in range(num_candidates)]
    payload = {"c": [format(c, "x") for c in cts]}
    return base64.b64encode(json.dumps(payload).encode()).decode()


def decode_ballot(n: int, encoded: str, num_candidates: int):
    """Return list of ciphertext ints, or None if the ballot is malformed
    (e.g. the old placeholder 'SampleCiphertext' ballots)."""
    try:
        data = json.loads(base64.b64decode(encoded, validate=True))
        cts = [int(h, 16) for h in data["c"]]
    except Exception:
        return None
    n2 = n * n
    if len(cts) != num_candidates or any(not 0 < c < n2 for c in cts):
        return None
    return cts


def sum_ballots(n: int, num_candidates: int, encoded_ballots):
    """Homomorphic sum. Returns (encrypted_totals, counted, skipped).
    1 is the identity element (it encrypts 0)."""
    n2 = n * n
    totals = [1] * num_candidates
    counted = skipped = 0
    for enc in encoded_ballots:
        cts = decode_ballot(n, enc, num_candidates)
        if cts is None:
            skipped += 1
            continue
        totals = [(t * c) % n2 for t, c in zip(totals, cts)]
        counted += 1
    return totals, counted, skipped
