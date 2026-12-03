// Pure BigInt helpers (no DOM). Everything secret happens HERE, in the browser.
const big = h => BigInt('0x' + h), hex = b => b.toString(16);
function gcd(a, b) { while (b) { [a, b] = [b, a % b]; } return a; }
function modPow(b, e, m) { let r = 1n; b %= m; while (e > 0n) { if (e & 1n) r = r * b % m; b = b * b % m; e >>= 1n; } return r; }
function modInv(a, m) {
  let [r0, r1, s0, s1] = [a % m, m, 1n, 0n];
  while (r1) { const q = r0 / r1; [r0, r1] = [r1, r0 - q * r1]; [s0, s1] = [s1, s0 - q * s1]; }
  if (r0 !== 1n) throw new Error('no inverse');
  return ((s0 % m) + m) % m;
}
function randBelow(n) {
  const a = crypto.getRandomValues(new Uint8Array(Math.ceil(n.toString(2).length / 8) + 16));
  let x = 0n; for (const v of a) x = (x << 8n) | BigInt(v);
  return x % n;
}
function randHex(bytes) { return [...crypto.getRandomValues(new Uint8Array(bytes))].map(b => b.toString(16).padStart(2, '0')).join(''); }
async function sha256Big(text) {
  const d = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text)));
  return big([...d].map(b => b.toString(16).padStart(2, '0')).join(''));
}
function paillierEncrypt(n, m) {
  const n2 = n * n; let r;
  do { r = randBelow(n - 1n) + 1n; } while (gcd(r, n) !== 1n);
  return ((1n + m * n) * modPow(r, n, n2)) % n2;
}
function blind(h, n, e) {
  let r; do { r = randBelow(n - 3n) + 2n; } while (gcd(r, n) !== 1n);
  return { r, blinded: h * modPow(r, e, n) % n };
}
function unblind(s, r, n) { return s * modInv(r, n) % n; }

// ---- tally helpers (admin/committee): everything runs locally in the browser
const SHAMIR_P = 2n ** 1279n - 1n;
function shamirCombine(shares) {
  let s = 0n;
  for (let i = 0; i < shares.length; i++) {
    let num = 1n, den = 1n; const [xi, yi] = shares[i];
    for (let j = 0; j < shares.length; j++) if (i !== j) {
      const xj = shares[j][0];
      num = (num * -xj) % SHAMIR_P; den = (den * (xi - xj)) % SHAMIR_P;
    }
    den = ((den % SHAMIR_P) + SHAMIR_P) % SHAMIR_P;
    s = (s + yi * num * modInv(den, SHAMIR_P)) % SHAMIR_P;
  }
  return ((s % SHAMIR_P) + SHAMIR_P) % SHAMIR_P;
}
function paillierDecrypt(n, p, q, c) {
  const lam = (p - 1n) * (q - 1n) / gcd(p - 1n, q - 1n), mu = modInv(lam, n);
  return (((modPow(c, lam, n * n) - 1n) / n) * mu) % n;
}
function decodeBallot(n, enc, k) {
  try {
    const c = JSON.parse(atob(enc)).c.map(h => BigInt('0x' + h)), n2 = n * n;
    return c.length === k && c.every(x => x > 0n && x < n2) ? c : null;
  } catch (e) { return null; }
}
function sumBallots(n, k, list) {
  const n2 = n * n; let t = Array(k).fill(1n), counted = 0, skipped = 0;
  for (const e of list) {
    const c = decodeBallot(n, e, k);
    if (!c) { skipped++; continue; }
    t = t.map((v, i) => v * c[i] % n2); counted++;
  }
  return { totals: t, counted, skipped };
}

// ---- election key generation (admin, in the browser: the private prime never leaves it)
const SMALL_PRIMES = [3n, 5n, 7n, 11n, 13n, 17n, 19n, 23n, 29n, 31n, 37n, 41n, 43n, 47n, 53n, 59n, 61n, 67n, 71n, 73n, 79n, 83n, 89n, 97n];
function isProbablePrime(n, rounds = 40) {
  if (n < 2n) return false; if (n % 2n === 0n) return n === 2n;
  for (const p of SMALL_PRIMES) { if (n === p) return true; if (n % p === 0n) return false; }
  let d = n - 1n, s = 0; while ((d & 1n) === 0n) { d >>= 1n; s++; }
  for (let i = 0; i < rounds; i++) {
    let x = modPow(randBelow(n - 3n) + 2n, d, n), comp = x !== 1n && x !== n - 1n;
    for (let r = 1; comp && r < s; r++) { x = x * x % n; if (x === n - 1n) comp = false; }
    if (comp) return false;
  }
  return true;
}
function randomPrime(bits) {
  for (;;) {
    const b = crypto.getRandomValues(new Uint8Array(bits / 8));
    b[0] |= 0xC0; b[b.length - 1] |= 1;
    let c = 0n; for (const v of b) c = (c << 8n) | BigInt(v);
    if (isProbablePrime(c)) return c;
  }
}
function shamirSplit(secret, t, count) {
  const co = [secret]; for (let i = 1; i < t; i++) co.push(randBelow(SHAMIR_P));
  const out = [];
  for (let x = 1n; x <= BigInt(count); x++) { let y = 0n; for (let i = co.length - 1; i >= 0; i--) y = (y * x + co[i]) % SHAMIR_P; out.push([x, y]); }
  return out;
}
