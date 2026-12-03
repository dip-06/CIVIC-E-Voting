const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const short = h => h ? h.slice(0, 10) + '…' + h.slice(-6) : '–';
const toast = (m, c = '') => `<div class="toast ${c}">${esc(m)}</div>`;
const LS = (k, v) => v === undefined ? JSON.parse(localStorage.getItem(k) || 'null') : v === null ? localStorage.removeItem(k) : localStorage.setItem(k, JSON.stringify(v));
const S = { role: sessionStorage.civic_role || null, jwt: sessionStorage.civic_jwt || null, me: null, keys: null, choice: null, cur: 'home' };
const PAGES = ['home', 'auth', 'voter', 'candidate', 'admin', 'audit', 'verify'];

async function api(p, o = {}) {
  const h = { ...(o.body ? { 'Content-Type': 'application/json' } : {}), ...(S.jwt && !o.anon ? { Authorization: 'Bearer ' + S.jwt } : {}) };
  const r = await fetch(p, { ...o, headers: h });
  let d = null; try { d = await r.json(); } catch (e) {}
  if (!r.ok) { const x = d && d.detail; throw new Error(Array.isArray(x) ? x.map(i => i.msg).join('; ') : (x || r.statusText)); }
  return d;
}
const post = (p, b, o = {}) => api(p, { method: 'POST', body: JSON.stringify(b), ...o });

function go(p) {
  S.cur = p; PAGES.forEach(x => $(x).classList.toggle('hidden', x !== p));
  const items = [['home', '◫ &nbsp; Overview']];
  if (S.jwt) items.push(S.role === 'admin' ? ['admin', '♙ &nbsp; Admin portal'] : S.role === 'candidate' ? ['candidate', '♙ &nbsp; Candidate portal'] : ['voter', '♙ &nbsp; Voter portal']);
  items.push(['audit', '▤ &nbsp; Audit & results'], ['verify', '⌁ &nbsp; Verification']);
  $('nav').innerHTML = items.map(([k, l]) => `<button class="nav ${k === p ? 'active' : ''}" data-page="${k}">${l}</button>`).join('');
  $('who').innerHTML = S.jwt && S.me ? `● ${esc(S.me.email)} · <a href="#" class="link" data-act="logout">Log out</a>` : '● DEMO ENVIRONMENT';
  window.scrollTo(0, 0);
  ({ home: loadHome, admin: renderAdmin, voter: renderVoter, candidate: renderCand, audit: renderAudit }[p] || (() => {}))();
}
function logout() { S.jwt = null; S.me = null; delete sessionStorage.civic_jwt; go('home'); }
async function loadMe() {
  try { S.me = await api('/portal/me'); } catch (e) { logout(); throw e; }
}
async function getKeys() {
  if (!S.keys) {
    const [sign, tally] = await Promise.all([api('/tokens/signing-public-key', { anon: true }), api('/tally/public-key', { anon: true })]);
    S.keys = { nSign: big(sign.n_hex), eSign: BigInt(sign.e), nP: big(tally.n_hex), cands: tally.candidates };
  }
  return S.keys;
}

// ---------- home
async function loadHome() {
  try {
    const [st, ent] = await Promise.all([api('/portal/status', { anon: true }), api('/ledger/entries', { anon: true })]);
    $('phase').textContent = st.results_published ? '● RESULTS PUBLISHED' : st.ballot_ready ? '● VOTING OPEN' : st.nominations_open ? '● NOMINATIONS OPEN' : '● NOMINATIONS CLOSED';
    $('st-c').textContent = st.candidates + ' registered'; $('st-b').textContent = ent.length;
    $('st-r').textContent = st.results_published ? 'Published' : 'Pending';
  } catch (e) { $('phase').textContent = '● SERVER UNREACHABLE'; }
}

// ---------- login
const acts = {
  pickRole(el) {
    S.role = el.dataset.role; sessionStorage.civic_role = S.role;
    if (S.jwt) return go(S.role);
    $('auth-title').textContent = { candidate: 'Candidate sign-in', admin: 'Administrator sign-in' }[S.role] || 'Voter sign-in';
    $('a1').classList.remove('hidden'); $('a2').classList.add('hidden'); $('a-msg').innerHTML = ''; go('auth');
  },
  async sendOtp() {
    try { await post('/auth/register', { email: $('a-email').value.trim() }, { anon: true }); $('a1').classList.add('hidden'); $('a2').classList.remove('hidden'); $('a-msg').innerHTML = toast('Code sent.'); }
    catch (e) { $('a-msg').innerHTML = toast(e.message, 'error'); }
  },
  async verifyOtp() {
    try {
      const r = await post('/auth/verify-otp', { email: $('a-email').value.trim(), code: $('a-otp').value.trim() }, { anon: true });
      S.jwt = r.access_token; sessionStorage.civic_jwt = S.jwt; await loadMe();
      if (S.role === 'admin' && !S.me.is_admin) { logout(); go('auth'); return $('a-msg').innerHTML = toast('This email is not an authorised administrator.', 'error'); }
      go(S.role);
    } catch (e) { $('a-msg').innerHTML = toast(e.message, 'error'); }
  },
  logout() { logout(); },
  async saveProfile() {
    try { await post('/portal/voter-profile', { full_name: $('p-name').value.trim(), dob: $('p-dob').value }); renderVoter(); }
    catch (e) { $('p-msg').innerHTML = toast(e.message, 'error'); }
  },
  async saveCandidate() {
    try { await post('/portal/candidate-profile', { name: $('c-name').value.trim(), party: $('c-party').value.trim(), manifesto: $('c-man').value.trim() }); renderCand(); }
    catch (e) { $('c-msg').innerHTML = toast(e.message, 'error'); }
  },
  async finalize() {
    const out = $('f-out'), say = t => { out.innerHTML = toast(t, 'pending'); return new Promise(r => setTimeout(r, 60)); };
    const t = +$('f-t').value, cnt = +$('f-n').value;
    if (!(t >= 2 && cnt >= t && cnt <= 9)) return out.innerHTML = toast('Threshold must be at least 2 and not more than the number of shares (max 9).', 'error');
    if (!confirm('Close nominations and generate the election key? New candidates will no longer be able to register.')) return;
    try {
      await say('Generating a 2048-bit election key in this browser (a few seconds)…');
      const p = randomPrime(1024); await tick(); let q; do { q = randomPrime(1024); } while (q === p);
      const n = p * q;
      if (gcd(n, (p - 1n) * (q - 1n)) !== 1n) throw new Error('Unlucky key. Please try again.');
      const shares = shamirSplit(p, t, cnt);
      await say('Registering the public key with the server…');
      const r = await post('/portal/admin/finalize', { n_hex: hex(n), threshold: t, total_shares: cnt });
      S.keys = null;
      S.shareFiles = shares.map(([x, y]) => ({ name: `committee_member_${x}.json`, text: JSON.stringify({ x: Number(x), y_hex: hex(y), n_hex: hex(n), threshold: t, total_shares: cnt }, null, 2) }));
      S.shareFiles.forEach((f, i) => setTimeout(() => download(f), 500 * i));
      out.innerHTML = toast('Nominations closed. Ballot finalised for: ' + r.candidates.join(', ')) +
        toast(`Save all ${cnt} share files now (they are downloading). They are shown only once, the server never sees them, and the election cannot be tallied without ${t} of them.`, 'pending') +
        S.shareFiles.map((f, i) => `<button class="btn secondary" data-act="dlshare" data-i="${i}" style="margin-top:8px">Download ${f.name}</button>`).join('');
    } catch (e) { out.innerHTML = toast(e.message, 'error'); }
  },
  async setNominations(el) {
    try { await post('/portal/admin/nominations', { open: el.dataset.open === '1' }); renderAdmin(); }
    catch (e) { $('f-out').innerHTML = toast(e.message, 'error'); }
  },
  dlshare(el) { download(S.shareFiles[+el.dataset.i]); },
  async reopen() {
    if (!confirm('Reopen nominations? The current election key will be discarded.')) return;
    try { await post('/portal/admin/reopen', {}); S.keys = null; renderAdmin(); } catch (e) { $('f-out').innerHTML = toast(e.message, 'error'); }
  },
  async tally() {
    const out = $('t-out'), say = t => { out.innerHTML = toast(t, 'pending'); return tick(); };
    const files = $('t-files').files;
    if (!files.length) return out.innerHTML = toast('Select the committee share files first.', 'error');
    try {
      await say('Reading shares (they never leave this browser)…');
      const sh = []; for (const f of files) sh.push(JSON.parse(await f.text()));
      const n = big(sh[0].n_hex), thr = sh[0].threshold;
      if (sh.some(x => x.n_hex !== sh[0].n_hex)) throw new Error('These share files belong to different elections.');
      if (sh.length < thr) throw new Error(`At least ${thr} shares are needed; you selected ${sh.length}.`);
      await say('Fetching the encrypted totals and re-adding every public ballot…');
      const [srv, ent, key] = await Promise.all([api('/tally/encrypted-sum', { anon: true }), api('/ledger/entries', { anon: true }), api('/tally/public-key', { anon: true })]);
      if (big(key.n_hex) !== n) throw new Error('These shares do not match the current election key.');
      const mine = sumBallots(n, key.candidates.length, ent.map(e => e.encrypted_ballot));
      if (mine.totals.map(hex).join() !== srv.encrypted_totals_hex.join()) throw new Error("AUDIT FAILED: the server's encrypted totals differ from the public ledger.");
      await say('Audit passed. Rebuilding the key and decrypting only the totals…');
      const p = shamirCombine(sh.map(x => [BigInt(x.x), big(x.y_hex)]));
      if (p < 2n || n % p !== 0n) throw new Error('The shares do not rebuild a valid key (wrong shares).');
      const counts = mine.totals.map(c => paillierDecrypt(n, p, n / p, c));
      const total = counts.reduce((a, c) => a + c, 0n), ok = total === BigInt(mine.counted);
      S.tally = { ballots_counted: mine.counted, results: key.candidates.map((name, i) => ({ name, count: Number(counts[i]) })) };
      out.innerHTML = toast(`Audit passed: the server's sum matches all ${mine.counted} public ballots (${mine.skipped} malformed skipped).`) +
        `<div class="stat" style="margin-top:14px">${S.tally.results.map(r => `<div class="row" style="margin:6px 0"><b>${esc(r.name)}</b><b>${r.count}</b></div>`).join('')}</div>` +
        (ok ? `<button class="btn" data-act="publish" style="margin-top:14px">Publish results to candidates and voters →</button>` : toast('Totals do not add up to the ballot count: an invalid ballot exists. Publishing is blocked.', 'error'));
    } catch (e) { out.innerHTML = toast(e.message, 'error'); }
  },
  async publish() {
    try { await post('/portal/admin/results', S.tally); $('t-out').innerHTML += toast('Published. Candidates and voters can now see the results.'); $('t-out').querySelector('[data-act=publish]').remove(); }
    catch (e) { $('t-out').innerHTML += toast(e.message, 'error'); }
  },
  pick(el) {
    S.choice = +el.dataset.i;
    document.querySelectorAll('.pick').forEach(c => { const on = +c.dataset.i === S.choice; c.classList.toggle('selected', on); c.lastElementChild.textContent = on ? '●' : '○'; });
  },
  async cast() {
    const msg = t => $('cast-msg').innerHTML = toast(t, 'pending');
    if (S.choice === null) return $('cast-msg').innerHTML = toast('Choose a candidate first.', 'error');
    const k = await getKeys();
    if (!confirm(`Cast your vote for ${k.cands[S.choice]}? This cannot be undone.`)) return;
    const email = S.me.email, ck = 'civic:cred:' + email;
    try {
      let cred = LS(ck);
      if (!cred) {                       // blind-signature token: the only step tied to your login
        msg('Securing your anonymity (blinding your token)…'); await tick();
        const token = randHex(32), h = (await sha256Big(token)) % k.nSign, { r, blinded } = blind(h, k.nSign, k.eSign);
        const res = await post('/tokens/request', { blinded_token_hex: hex(blinded) });
        cred = { token, sig: hex(unblind(big(res.blind_signature_hex), r, k.nSign)) }; LS(ck, cred);
      }
      const cts = [];
      for (let i = 0; i < k.cands.length; i++) { msg(`Encrypting ballot ${i + 1} of ${k.cands.length}…`); await tick(); cts.push(paillierEncrypt(k.nP, i === S.choice ? 1n : 0n)); }
      msg('Casting anonymously (no login attached)…'); await tick();
      const res = await post('/votes/cast-anonymous', { token: cred.token, signature_hex: cred.sig, encrypted_ballot: btoa(JSON.stringify({ c: cts.map(hex) })) }, { anon: true });
      LS('civic:receipt:' + email, { sequence: res.sequence, row_hash: res.row_hash, at: new Date().toISOString() }); LS(ck, null);
      renderVoter();
    } catch (e) { $('cast-msg').innerHTML = toast(e.message, 'error'); }
  },
};
function download(f) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([f.text], { type: 'application/json' })); a.download = f.name;
  document.body.appendChild(a); a.click(); a.remove();
}
const tick = () => new Promise(r => setTimeout(r, 30));
document.addEventListener('click', e => {
  const a = e.target.closest('[data-act]'); if (a) { e.preventDefault(); return acts[a.dataset.act](a); }
  const n = e.target.closest('[data-page]'); if (n) go(n.dataset.page);
});

// ---------- voter portal
const initials = n => n.split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase();
const candRow = (c, extra = '') => `<div class="candidate ${extra}" ${extra ? '' : 'style="cursor:default"'}><div class="avatar">${esc(initials(c.name))}</div><div style="flex:1"><b>${esc(c.name)}</b><div class="tiny muted">${esc(c.party || '')}</div>${c.manifesto ? `<p class="small muted" style="margin:6px 0 0">${esc(c.manifesto)}</p>` : ''}</div></div>`;

async function renderVoter() {
  const b = $('voter-body');
  try {
    await loadMe(); $('who').innerHTML = `● ${esc(S.me.email)} · <a href="#" class="link" data-act="logout">Log out</a>`;
    const me = S.me;
    if (!me.profile) {
      b.innerHTML = `<div class="eyebrow">Voter registration / First time</div><h1>Register as a voter</h1><p class="intro">Your email is verified. Add your details to complete registration.</p>
      <div class="card" style="margin-top:22px"><label for="p-name">Full name</label><input class="field" id="p-name"><label for="p-dob">Date of birth</label><input class="field" id="p-dob" type="date">
      <button class="btn" data-act="saveProfile" style="margin-top:16px">Complete registration →</button><div id="p-msg"></div></div>`; return;
    }
    const [st, cands] = await Promise.all([api('/portal/status', { anon: true }), api('/portal/candidates', { anon: true })]);
    const receipt = LS('civic:receipt:' + me.email), cred = LS('civic:cred:' + me.email);
    let vote;
    if (receipt) vote = `<div class="card" style="text-align:center"><div style="font-size:40px;color:#174b32">✓</div><div class="eyebrow">Ballot submission / complete</div><h2>Your vote is recorded.</h2>
      <div class="stat" style="text-align:left;margin-top:16px"><div class="eyebrow">Ledger entry</div><p class="small">#${receipt.sequence}</p><div class="eyebrow">Record hash</div><p class="tiny" style="overflow-wrap:anywhere">${esc(receipt.row_hash)}</p></div>
      <button class="btn secondary" data-page="audit" style="margin-top:14px">See it in the audit trail →</button></div>`;
    else if (!st.ballot_ready) vote = toast('Voting has not opened yet: candidate nominations are still open.', 'pending');
    else if (me.has_claimed_token && !cred) vote = toast('A ballot token was already issued to your account. For privacy it is stored only on the device you voted from, and the server cannot re-issue or look it up.', 'pending');
    else {
      const k = await getKeys(); S.choice = null;
      vote = `<div class="card"><div class="eyebrow">Ballot</div><h2>Choose one candidate</h2><p class="small muted">Encrypted in your browser before it leaves your device.</p>
      ${k.cands.map((n, i) => `<div data-act="pick" data-i="${i}" class="candidate pick"><div class="avatar">${esc(initials(n))}</div><div style="flex:1"><b>${esc(n)}</b><div class="tiny muted">${esc((cands.find(c => c.name === n) || {}).party || '')}</div></div><b>○</b></div>`).join('')}
      <button class="btn" data-act="cast" style="margin-top:12px">Confirm and cast vote</button><div id="cast-msg"></div></div>`;
    }
    b.innerHTML = `<div class="eyebrow">Voter portal / Profile</div><h1>Welcome, ${esc(me.profile.full_name.split(' ')[0])}.</h1>
    <div class="card" style="margin-top:20px"><div class="grid"><div class="stat"><div class="eyebrow">Name</div><div class="value">${esc(me.profile.full_name)}</div></div><div class="stat"><div class="eyebrow">Date of birth</div><div class="value">${esc(me.profile.dob)}</div></div><div class="stat"><div class="eyebrow">Voting status</div><div class="value">${receipt ? 'Voted' : me.has_claimed_token ? 'Token issued' : 'Not yet voted'}</div></div></div><p class="tiny muted" style="margin:12px 0 0">${esc(me.email)}</p></div>
    <div class="card" style="margin-top:16px"><div class="eyebrow">Candidates on the poll</div>${cands.length ? cands.map(c => candRow(c)).join('') : '<p class="small muted">No candidates have registered yet.</p>'}</div>
    <div style="margin-top:16px">${vote}</div>`;
  } catch (e) { b.innerHTML = toast(e.message, 'error'); }
}

// ---------- admin portal
async function renderAdmin() {
  const b = $('admin-body');
  try {
    await loadMe(); $('who').innerHTML = `● ${esc(S.me.email)} · <a href="#" class="link" data-act="logout">Log out</a>`;
    if (!S.me.is_admin) { b.innerHTML = toast('This account is not an authorised administrator.', 'error'); return; }
    const [st, ent] = await Promise.all([api('/portal/status', { anon: true }), api('/ledger/entries', { anon: true })]);
    b.innerHTML = `<div class="eyebrow">Administration / Election control</div><h1>${esc(S.me.admin_name)}</h1>
    <div class="card" style="margin-top:20px"><div class="grid"><div class="stat"><div class="eyebrow">Administrator</div><div class="value">${esc(S.me.admin_name)}</div></div><div class="stat"><div class="eyebrow">Email</div><div class="value tiny">${esc(S.me.email)}</div></div><div class="stat"><div class="eyebrow">Ballots on ledger</div><div class="value">${ent.length}</div></div></div>
    <p class="tiny muted" style="margin:12px 0 0">Administrator details are fixed by the system and cannot be edited here.</p></div>
    <div class="card" style="margin-top:16px"><div class="eyebrow">Election setup</div><h2>Nominations and ballot</h2>
    <div class="row"><div><b>Candidate nominations</b><p class="small muted" style="margin:4px 0 0">${st.candidates} candidate${st.candidates === 1 ? '' : 's'} registered</p></div><span class="badge">${st.ballot_ready ? '● CLOSED (ballot finalised)' : st.nominations_open ? '● OPEN' : '● CLOSED'}</span></div>
    ${st.ballot_ready ? `<p class="small muted">Voting is open.</p>${ent.length === 0 ? '<button class="btn secondary" data-act="reopen">Undo: reopen nominations</button>' : ''}`
      : `<button class="btn ${st.nominations_open ? '' : 'secondary'}" data-act="setNominations" data-open="${st.nominations_open ? 0 : 1}" style="margin-top:14px">${st.nominations_open ? 'Turn nominations OFF' : 'Turn nominations ON'}</button>
      <div class="divider"></div><b>Finalise ballot and open voting</b>
      <p class="small muted">Generates the election key in this browser and fixes the candidate list. At least 2 candidates are required.</p>
      <div class="row" style="justify-content:flex-start"><div><label for="f-t">Shares needed to tally</label><input class="field" id="f-t" type="number" value="3" min="2" max="9" style="width:120px"></div><div><label for="f-n">Total shares</label><input class="field" id="f-n" type="number" value="5" min="2" max="9" style="width:120px"></div></div>
      <button class="btn" data-act="finalize" style="margin-top:14px">Finalise ballot &amp; open voting</button>`}
    <div id="f-out"></div></div>
    <div class="card" style="margin-top:16px"><div class="eyebrow">Tally</div><h2>Count the votes</h2>
    <p class="small muted">Select at least the threshold number of committee share files (from <code>scripts\shares</code>). They are read inside this browser and are never uploaded. The page re-adds every public ballot to check the server, decrypts only the per-candidate totals, then lets you publish.</p>
    ${st.ballot_ready ? `<input class="field" id="t-files" type="file" accept=".json" multiple><button class="btn" data-act="tally" style="margin-top:14px">Run tally</button>` : toast('The ballot has not been finalised yet, so there is nothing to tally.', 'pending')}
    <div id="t-out" style="margin-top:6px"></div>${st.results_published ? toast('Results are currently published. Publishing again replaces them.') : ''}</div>`;
  } catch (e) { b.innerHTML = toast(e.message, 'error'); }
}

// ---------- candidate portal
async function renderCand() {
  const b = $('cand-body');
  try {
    await loadMe(); $('who').innerHTML = `● ${esc(S.me.email)} · <a href="#" class="link" data-act="logout">Log out</a>`;
    const [st, res] = await Promise.all([api('/portal/status', { anon: true }), api('/portal/results', { anon: true })]), c = S.me.candidate;
    if (!c) {
      b.innerHTML = st.nominations_open ? `<div class="eyebrow">Candidate registration / New application</div><h1>Register as a candidate</h1><p class="intro">Your email is verified. Submit your details; you will appear on the voters' portal immediately.</p>
      <div class="card" style="margin-top:22px"><label for="c-name">Full name</label><input class="field" id="c-name"><label for="c-party">Party / Independent</label><input class="field" id="c-party"><label for="c-man">Manifesto</label><textarea class="field" id="c-man" rows="5" maxlength="1500" placeholder="Your goals and plans (at least 20 characters)"></textarea>
      <button class="btn" data-act="saveCandidate" style="margin-top:16px">Register as candidate →</button><div id="c-msg"></div></div>` : `<h1>Nominations closed</h1>${toast(st.ballot_ready ? 'The ballot has been finalised, so new candidates cannot register.' : 'Nominations are currently closed by the administrator.', 'pending')}`;
      return;
    }
    const mine = res.published && res.results.find(r => r.name === c.name);
    b.innerHTML = `<div class="eyebrow">Candidate portal / Profile</div><h1>${esc(c.name)}</h1>
    <div class="card" style="margin-top:20px"><div class="badge">● ON THE VOTERS' PORTAL</div><p class="small muted" style="margin:14px 0 4px"><b>${esc(c.party)}</b> · ${esc(S.me.email)}</p><p class="small">${esc(c.manifesto)}</p></div>
    <div class="card" style="margin-top:16px"><div class="eyebrow">Your result</div>${mine ? `<div class="election-title">${mine.count} vote${mine.count === 1 ? '' : 's'}</div><p class="small muted">Out of ${res.ballots_counted} ballots counted.</p>` : '<p class="small muted">Results appear here after the committee decrypts and publishes the tally.</p>'}</div>`;
  } catch (e) { b.innerHTML = toast(e.message, 'error'); }
}

// ---------- audit & results
async function renderAudit() {
  const b = $('audit-body');
  try {
    const [ent, mk, res] = await Promise.all([api('/ledger/entries', { anon: true }), api('/ledger/merkle-root', { anon: true }), api('/portal/results', { anon: true })]);
    const mine = S.me && LS('civic:receipt:' + S.me.email), max = res.published ? Math.max(1, ...res.results.map(r => r.count)) : 1;
    b.innerHTML = `<div class="grid"><div class="stat"><div class="eyebrow">Ballots recorded</div><div class="value">${ent.length}</div></div><div class="stat"><div class="eyebrow">Chain head</div><div class="value tiny" style="font-family:monospace">${esc(short(ent.length ? ent[ent.length - 1].row_hash : ''))}</div></div><div class="stat"><div class="eyebrow">Merkle root</div><div class="value tiny" style="font-family:monospace">${esc(short(mk.merkle_root))}</div></div></div>
    <div class="card" style="margin-top:15px"><div class="eyebrow">Election results</div>${res.published ? res.results.map(r => `<div style="margin:14px 0"><div class="row"><b>${esc(r.name)}</b><b>${r.count}</b></div><div class="bar"><i style="width:${r.count / max * 100}%"></i></div></div>`).join('') + `<p class="tiny muted">${res.ballots_counted} ballots counted. Tally computed on encrypted ballots, decrypted only in total by a 3-of-5 committee.</p>` : '<p class="small muted">Results will appear after the committee decrypts and publishes the tally.</p>'}</div>
    <div class="card" style="padding:0;margin-top:15px;overflow:hidden"><div class="table-row row"><b class="eyebrow">Public ledger</b><span class="tiny muted">${ent.length} ENTRIES</span></div>${ent.map(e => { const m = mine && mine.sequence === e.sequence && mine.row_hash === e.row_hash; return `<div class="table-row ${m ? 'mine' : ''}"><div class="row"><b class="small">Entry #${e.sequence}${m ? ' · YOUR VOTE ✓' : ''}</b><span class="tiny muted">encrypted ballot</span></div><div class="tiny" style="font-family:monospace;color:#315a3d;overflow-wrap:anywhere">${esc(e.row_hash)}<br>prev ${esc(short(e.previous_hash))}</div></div>`; }).join('') || '<div class="table-row small muted">No ballots yet.</div>'}</div>`;
  } catch (e) { b.innerHTML = toast(e.message, 'error'); }
}

if (S.jwt) loadMe().then(() => go('home')).catch(() => go('home')); else go('home');
