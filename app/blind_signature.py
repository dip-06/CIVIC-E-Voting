import hashlib
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

KEY_DIR = Path(__file__).parent.parent / "keys"
SIGNING_PRIVATE_KEY_PATH = KEY_DIR / "token_signing_private_key.pem"
SIGNING_PUBLIC_KEY_PATH = KEY_DIR / "token_signing_public_key.pem"


def ensure_signing_keypair() -> None:
    KEY_DIR.mkdir(exist_ok=True)
    if SIGNING_PRIVATE_KEY_PATH.exists() and SIGNING_PUBLIC_KEY_PATH.exists():
        return

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with open(SIGNING_PRIVATE_KEY_PATH, "wb") as f:
        f.write(
            private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )
    with open(SIGNING_PUBLIC_KEY_PATH, "wb") as f:
        f.write(
            private_key.public_key().public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )


def _load_private_numbers():
    ensure_signing_keypair()
    with open(SIGNING_PRIVATE_KEY_PATH, "rb") as f:
        private_key = serialization.load_pem_private_key(f.read(), password=None)
    numbers = private_key.private_numbers()
    n = numbers.public_numbers.n
    e = numbers.public_numbers.e
    d = numbers.d
    return n, e, d


def get_signing_public_numbers():
    ensure_signing_keypair()
    with open(SIGNING_PUBLIC_KEY_PATH, "rb") as f:
        public_key = serialization.load_pem_public_key(f.read())
    numbers = public_key.public_numbers()
    return numbers.n, numbers.e


def get_signing_public_key_pem() -> str:
    ensure_signing_keypair()
    return SIGNING_PUBLIC_KEY_PATH.read_text()


def hash_to_int(token: str, n: int) -> int:
    digest = hashlib.sha256(token.encode("utf-8")).digest()
    return int.from_bytes(digest, "big") % n


def blind_sign(blinded_value: int) -> int:
    n, e, d = _load_private_numbers()
    if not (0 <= blinded_value < n):
        raise ValueError("blinded value out of range for this modulus")
    return pow(blinded_value, d, n)


def verify_signature(token: str, signature: int) -> bool:
    n, e = get_signing_public_numbers()
    h = hash_to_int(token, n)
    return pow(signature, e, n) == h