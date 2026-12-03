import itertools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.paillier_tally import (  # noqa: E402
    decrypt, encode_ballot, generate_keypair, recover_private_key,
    split_secret, sum_ballots,
)


def main():
    print("keygen..."); n, p, q = generate_keypair()
    cands = 3
    choices = [0, 0, 1, 2, 0, 1, 2, 2, 2]
    ballots = [encode_ballot(n, c, cands) for c in choices] + ["U2FtcGxlQ2lwaGVydGV4dA=="]

    totals, counted, skipped = sum_ballots(n, cands, ballots)
    assert (counted, skipped) == (9, 1), (counted, skipped)
    result = [decrypt(n, p, q, t) for t in totals]
    assert result == [3, 2, 4], result
    print("homomorphic sum OK:", result, "| malformed skipped:", skipped)

    shares = split_secret(p, 3, 5)
    for combo in itertools.combinations(shares, 3):
        assert recover_private_key(n, list(combo))[0] == p
    print("all 10 combinations of 3-of-5 shares recover the key")

    for combo in itertools.combinations(shares, 2):
        try:
            recover_private_key(n, list(combo)); raise SystemExit("2 shares should fail!")
        except ValueError:
            pass
    print("all 2-share combinations correctly fail")
    print("\nALL TESTS PASSED")


if __name__ == "__main__":
    main()
