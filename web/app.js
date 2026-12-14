(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const money = (n) => (n ? '$' + Math.round(n).toLocaleString('en-US') : '');
  const fmt = (d) => (d ? new Date(d + 'T12:00:00Z').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' }) : '');
  const short = (d) => (d ? new Date(d + 'T12:00:00Z').toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' }) : '');
  const today = () => new Date().toISOString().slice(0, 10);
  const SMALL = new Set(['of', 'and', 'the', 'at', 'in', 'on', 'for', 'de', 'la']);
  const title = (s) => String(s || '').toLowerCase().replace(/\b([a-z])([a-z']*)/g, (m, a, b, i) => (i && SMALL.has(m) ? m : a.toUpperCase() + b))
    .replace(/\b(Ii|Iii|Iv)\b/g, (m) => m.toUpperCase()).replace(/\bMc([a-z])/g, (m, c) => 'Mc' + c.toUpperCase())
    .replace(/\b(Po)\b/g, 'PO').replace(/\b(Llc|Pc|Lp)\b/g, (m) => m.toUpperCase()).replace(/\b(Ne|Nw|Se|Sw|E|W|N|S)\b$/g, (m) => m.toUpperCase());
  const first = (name) => String(name || '').replace(/^(Mr|Mrs|Ms|Dr)\.?\s+/i, '').split(/\s+/)[0];

  const data = window.__DATA__ || { meta: {}, leads: [] };
  const META = data.meta || {};
  const RULES = META.rules || [];
  const RULE = {};
  RULES.forEach((f) => f.rules.forEach((r) => { RULE[r.id] = { ...r, factor: f.factor }; }));
  const CORE = new Set(['Orange Beach', 'Gulf Shores', 'Fort Morgan']);

  const STATUS_KEY = 'eb-probate-status-v1';
  const SENDER_KEY = 'eb-probate-sender-v1';
  const STATUSES = ['New', 'Letter sent', 'Called attorney', 'Spoke with family', 'Valuation sent', 'Listing appointment', 'Listed', 'Not selling', 'Do not contact'];
  let status = {};
  try { status = JSON.parse(localStorage.getItem(STATUS_KEY) || '{}'); } catch (e) { status = {}; }
  const saveStatus = () => { try { localStorage.setItem(STATUS_KEY, JSON.stringify(status)); } catch (e) { /* storage full */ } };
  const statusOf = (l) => (status[l.id] && status[l.id].s) || 'New';
  let sender = { name: '', phone: '', email: '', brokerage: 'Everything Beach' };
  try { sender = { ...sender, ...JSON.parse(localStorage.getItem(SENDER_KEY) || '{}') }; } catch (e) { /* defaults */ }

  // ------------------------------------------------------------ derived fields
  for (const l of data.leads) {
    const p = l.property;
    l.area = p ? p.area : 'No parcel found';
    l.mailKind = !p ? 'No parcel' : l.ownerOutOfState ? 'Out of state' : l.ownerOccupied ? 'At the property' : 'Elsewhere in Alabama';
    l.reps = (l.personalReps && l.personalReps.length ? l.personalReps : l.petitioners) || [];
    l.repRole = l.personalReps && l.personalReps.length ? (l.prRole || 'Personal Representative') : l.petitioners && l.petitioners.length ? 'Petitioner' : '';
    l.kindShort = /ancillary/i.test(l.kind) ? 'Ancillary letters' : /administration/i.test(l.kind) ? 'Letters of administration'
      : /testamentary/i.test(l.kind) ? 'Letters testamentary' : /petition/i.test(l.kind) ? 'Will petition'
        : /summary/i.test(l.kind) ? 'Small estate' : 'Settlement';
    l.src = (l.seenIn || [])[0] || {};
  }
  const mailLines = (p) => (p ? [...(p.mail || []).map(title), `${title(p.mailCity)}, ${p.mailState} ${p.mailZip}`.trim()] : []);

  // ------------------------------------------------------------ columns
  const COLS = [
    { k: 'grade', t: 'Grade', v: (l) => l.score, r: (l) => `<span class="grade g-${l.grade}" title="Score ${l.score}">${l.grade}</span>` },
    { k: 'score', t: 'Score', num: 1, v: (l) => l.score },
    { k: 'opened', t: 'Opened', v: (l) => l.opened, r: (l) => `${short(l.opened)}<span class="l2">${esc(l.openedBasis)}</span>` },
    { k: 'decedent', t: 'Estate of', v: (l) => l.decedent, r: (l) => `<span class="who">${esc(l.decedent)}</span><span class="l2">Case ${esc(l.caseNo)} &middot; ${esc(l.kindShort)}</span>` },
    { k: 'site', t: 'Beach property', v: (l) => (l.property ? l.property.site : ''), r: (l) => (l.property ? `${esc(title(l.property.site) || 'No street address')}<span class="l2">${esc(l.property.area)}${l.propertyType ? ' &middot; ' + esc(l.propertyType) : ''}${l.matches.length > 1 ? ' &middot; ' + l.matches.length + ' parcels' : ''}</span>` : '<span class="muted">None found</span>') },
    { k: 'value', t: 'Appraised', num: 1, v: (l) => (l.property && l.property.value) || 0, r: (l) => money(l.property && l.property.value) },
    { k: 'mail', t: 'Tax bill mails to', v: (l) => (l.property ? l.property.mailState + l.property.mailCity : ''), r: (l) => (l.property ? `${esc(title(l.property.mailCity))}, ${esc(l.property.mailState)}${l.ownerOutOfState ? ' <span class="tag">out of state</span>' : ''}` : '') },
    { k: 'rep', t: 'Personal rep / petitioner', v: (l) => l.reps.join(', '), r: (l) => (l.reps.length ? `${esc(l.reps[0])}${l.reps.length > 1 ? ` <span class="muted">+${l.reps.length - 1}</span>` : ''}<span class="l2">${esc(l.petitionerRelation ? l.petitionerRelation + ' of decedent' : l.repRole)}</span>` : '<span class="muted">Not named</span>') },
    { k: 'atty', t: 'Estate attorney', v: (l) => (l.attorney && l.attorney.name) || '', r: (l) => (l.attorney && l.attorney.name ? `${esc(l.attorney.name)}<span class="l2">${esc(l.attorney.phone || l.attorney.city || '')}</span>` : '<span class="muted">None listed</span>') },
    { k: 'src', t: 'Source', v: (l) => l.src.date || '', r: (l) => `<a href="${esc(pdfLink(l.src))}" target="_blank" rel="noopener" onclick="event.stopPropagation()">${esc(l.src.paper || '')}</a><span class="l2">${short(l.src.date)}${l.src.page ? ', p. ' + l.src.page : ''}</span>` },
    { k: 'status', t: 'Status', v: (l) => statusOf(l), r: (l) => (statusOf(l) === 'New' ? '<span class="muted">New</span>' : `<span class="status">${esc(statusOf(l))}</span>`) },
  ];
  const pdfLink = (s) => (s && s.pdf ? encodeURI(s.pdf) + (s.page ? '#page=' + s.page : '') : '#');

  // ------------------------------------------------------------ filters
  const GROUPS = {
    grade: { el: 'f-grade', key: (l) => l.grade, order: ['A', 'B', 'C', 'D'], label: { A: 'A  (70+)', B: 'B  (55-69)', C: 'C  (40-54)', D: 'D  (no beach parcel)' }, def: ['A', 'B', 'C'] },
    area: { el: 'f-area', key: (l) => l.area, order: ['Orange Beach', 'Gulf Shores', 'Fort Morgan', 'Foley / Elberta', 'No parcel found'] },
    kind: { el: 'f-kind', key: (l) => l.kindShort, order: ['Letters testamentary', 'Letters of administration', 'Ancillary letters', 'Will petition', 'Small estate', 'Settlement'] },
    mail: { el: 'f-mail', key: (l) => l.mailKind, order: ['Out of state', 'Elsewhere in Alabama', 'At the property', 'No parcel'] },
    status: { el: 'f-status', key: (l) => statusOf(l), order: STATUSES, def: STATUSES.filter((s) => s !== 'Do not contact') },
  };
  const F = {};
  function resetFilters() {
    for (const [g, c] of Object.entries(GROUPS)) F[g] = new Set(c.def || c.order);
    F.q = ''; F.dfrom = ''; F.dto = '';
    ['q', 'dfrom', 'dto'].forEach((id) => { $(id).value = ''; });
  }
  function passes(l, skip) {
    for (const g of Object.keys(GROUPS)) if (g !== skip && !F[g].has(GROUPS[g].key(l))) return false;
    if (F.dfrom && l.opened < F.dfrom) return false;
    if (F.dto && l.opened > F.dto) return false;
    if (F.q) {
      const p = l.property || {};
      const hay = [l.decedent, l.caseNo, l.reps.join(' '), (l.notified || []).join(' '), l.attorney && l.attorney.name, l.attorney && l.attorney.firm, p.site, p.owner, p.subdivision, p.pid, ...(l.matches || []).map((m) => m.site)].join(' ').toUpperCase();
      if (!F.q.split(/\s+/).every((w) => hay.includes(w))) return false;
    }
    return true;
  }
  function renderFilters() {
    for (const [g, c] of Object.entries(GROUPS)) {
      const counts = {};
      for (const l of data.leads) if (passes(l, g)) { const k = c.key(l); counts[k] = (counts[k] || 0) + 1; }
      $(c.el).innerHTML = c.order.map((k) => `<label class="opt"><input type="checkbox" data-g="${g}" value="${esc(k)}"${F[g].has(k) ? ' checked' : ''}>${esc((c.label && c.label[k]) || k)}<span class="n">${counts[k] || 0}</span></label>`).join('');
    }
  }

  // ------------------------------------------------------------ table
  let sort = { k: 'score', dir: 'desc' };
  let view = [];
  let selected = null;
  function compute() {
    view = data.leads.filter((l) => passes(l));
    const col = COLS.find((c) => c.k === sort.k);
    const m = sort.dir === 'asc' ? 1 : -1;
    view.sort((a, b) => {
      const x = col.v(a), y = col.v(b);
      const d = typeof x === 'number' && typeof y === 'number' ? x - y : String(x || '').localeCompare(String(y || ''));
      return d * m || b.opened.localeCompare(a.opened);
    });
  }
  function renderHead() {
    $('head').innerHTML = COLS.map((c) => `<th data-k="${c.k}"${c.num ? ' class="num"' : ''}${sort.k === c.k ? ` data-dir="${sort.dir}"` : ''}>${c.t}</th>`).join('');
  }
  function renderRows() {
    $('rows').innerHTML = view.map((l) => `<tr data-id="${esc(l.id)}"${selected === l.id ? ' class="sel"' : ''}>` +
      COLS.map((c) => `<td${c.num ? ' class="num"' : ''}>${c.r ? c.r(l) : esc(c.v(l))}</td>`).join('') + '</tr>').join('')
      || `<tr><td colspan="${COLS.length}" class="muted" style="padding:18px 10px">No estates match these filters.</td></tr>`;
  }
  function renderFigs() {
    const all = data.leads;
    const beach = all.filter((l) => l.property);
    const cells = [
      [all.length, 'Estates opened, last 30 days'],
      [beach.length, 'With a beach-market parcel'],
      [beach.filter((l) => CORE.has(l.area)).length, 'In Gulf Shores, Orange Beach, Fort Morgan'],
      [beach.filter((l) => l.ownerOutOfState).length, 'Owner mail out of state'],
      [all.filter((l) => l.grade === 'A' || l.grade === 'B').length, 'Grade A or B'],
      [all.filter((l) => statusOf(l) !== 'New').length, 'Worked so far'],
    ];
    $('figs').innerHTML = cells.map(([b, s]) => `<div><b>${b}</b><span>${s}</span></div>`).join('');
    $('count').innerHTML = `Showing <b>${view.length}</b> of ${all.length} estates`;
  }
  function renderMeta() {
    $('asof').innerHTML = `Snapshot <b>${fmt(META.asOf)}</b><br>Estates opened ${short(META.windowStart)} to ${short(META.asOf)}`;
    $('notes').innerHTML = `<div class="note">This is a fixed 30-day snapshot; it does not refresh. Every row comes from a published Baldwin County probate notice. Leads are matched to property by the decedent's name, so <b>confirm the parcel</b> before you write. The Orange Beach roll dates from December 2023.</div>`;
    $('footer').innerHTML = `<b>Sources.</b> Probate notices: Gulf Coast Media legal pages (Baldwin Times, Islander, Onlooker, Courier e-editions, ${(META.editions || []).length} issues). Property: City of Gulf Shores and City of Orange Beach parcel layers (Baldwin County Revenue Commission roll). Attorney phone and email: Alabama State Bar member directory.<br>
      <b>Use.</b> Probate notices are public, and so is this contact information. Write to the personal representative care of the estate attorney, keep the tone respectful, and honor any request to stop. Check phone numbers against the National Do Not Call Registry before calling a family member.`;
  }
  function render() { compute(); renderFilters(); renderHead(); renderRows(); renderFigs(); }

  // ------------------------------------------------------------ letters
  function letterTo(l, who) {
    const p = l.property || {};
    const a = l.attorney || {};
    const rep = l.reps[0] || '';
    const dec = l.decedent.replace(/,?\s+(Jr|Sr|II|III|IV)\.?$/i, '');
    const place = p.site ? `${title(p.site)} in ${p.area}` : `property in ${p.area || 'south Baldwin County'}`;
    const sig = [sender.name || '[Your name]', sender.brokerage || 'Everything Beach', sender.phone || '[Phone]', sender.email || '[Email]'].join('\n');
    const addr = (lines) => lines.filter(Boolean).join('\n');
    if (who === 'attorney') {
      return addr([a.name || 'Estate attorney', a.firm, a.address && a.address.replace(/, (?=[A-Z][a-z]+, [A-Z]{2} \d{5})/, '\n')]) +
        `\n\nRe: Estate of ${l.decedent}, Baldwin County Probate Case No. ${l.caseNo}\n\nDear ${a.name ? 'Attorney ' + a.name.split(/\s+/).pop().replace(/,$/, '') : 'Counsel'},\n\n` +
        `I am a local real estate agent with ${sender.brokerage || 'Everything Beach'} in Gulf Shores and Orange Beach. County records show the estate may include ${place}.\n\n` +
        `If it would help with the inventory or a later sale, I can provide a written broker opinion of value at no charge, and I am familiar with selling estate property through the Baldwin County Probate Court, including court-approved sales and out-of-state personal representatives.\n\n` +
        `Please feel free to pass my contact information to ${rep || 'the personal representative'} if appropriate. I will not contact the family directly unless you indicate that is welcome.\n\nThank you,\n\n${sig}`;
    }
    const to = rep ? `${rep}\n${l.repRole === 'Petitioner' ? 'Petitioner' : 'Personal Representative'}, Estate of ${l.decedent}` : `Personal Representative\nEstate of ${l.decedent}`;
    const care = a.name ? `c/o ${a.name}${a.firm ? ', ' + a.firm : ''}\n${(a.address || '').replace(/, (?=[A-Z][a-z]+, [A-Z]{2} \d{5})/, '\n')}` : addr(mailLines(p));
    const far = l.ownerOutOfState ? ' Managing a beach property from out of state can be a lot on top of everything else.' : '';
    const condo = l.propertyType === 'Condo' ? ' With a condo there are also HOA dues and any rental bookings to think about.' : '';
    return `${to}\n${care}\n\nDear ${rep ? first(rep) : 'Personal Representative'},\n\n` +
      `I was sorry to learn of the passing of ${dec}. Please accept my condolences to you and your family.\n\n` +
      `I am writing because the estate's public probate notice names you as ${l.repRole === 'Petitioner' ? 'the petitioner' : 'personal representative'}, and county records show ${first(dec)} owned ${place}.${far}${condo}\n\n` +
      `Whenever the time is right, and with no obligation, I am glad to help in any of these ways:\n` +
      `  - a written opinion of the property's current market value for the estate's records\n` +
      `  - an outline of how an estate sale works in Baldwin County, and how long it usually takes\n` +
      `  - local contacts for securing, maintaining or renting the property if the family keeps it\n\n` +
      `There is no need to reply if now is not a good time. If you would rather not hear from me again, just say so and I will take you off my list.\n\nWith sympathy,\n\n${sig}`;
  }

  // ------------------------------------------------------------ drawer
  function openDrawer(id) {
    const l = data.leads.find((x) => x.id === id);
    if (!l) return;
    selected = id;
    document.querySelectorAll('#rows tr').forEach((tr) => tr.classList.toggle('sel', tr.dataset.id === id));
    const p = l.property;
    const a = l.attorney || {};
    const st = status[l.id] || {};
    const dl = (pairs) => '<dl>' + pairs.filter((x) => x[1] !== '' && x[1] != null && x[1] !== false).map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('') + '</dl>';
    const maps = p ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(p.lat && p.lon ? p.lat + ',' + p.lon : p.site + ', ' + p.area + ', AL')}` : '';
    const others = (l.matches || []).filter((m) => !p || m.pin !== p.pin);
    const reasons = (l.ruleIds || []).map((rid) => RULE[rid]).filter(Boolean);
    $('drawer').innerHTML = `
      <header><button class="x" data-close aria-label="Close">&times;</button>
        <h2>Estate of ${esc(l.decedent)}</h2>
        <div>Case ${esc(l.caseNo)} &middot; ${esc(l.kind)} &middot; grade ${l.grade}, score ${l.score}</div></header>
      <section><h4>Contacts</h4>${dl([
        [esc(l.repRole || 'Personal rep'), l.reps.length ? l.reps.map(esc).join('<br>') + (l.petitionerRelation ? `<br><span class="muted">${esc(l.petitionerRelation)} of the decedent</span>` : '') : '<span class="muted">Not named in the notice</span>'],
        ['Heirs notified', (l.notified || []).length ? l.notified.map(esc).join('<br>') : ''],
        ['Estate attorney', a.name ? esc(a.name) + (a.firm ? `<br><span class="muted">${esc(a.firm)}</span>` : '') : ''],
        ['Attorney address', esc(a.address || '')],
        ['Attorney phone', a.phone ? `<a href="tel:${esc(a.phone.replace(/\D/g, ''))}">${esc(a.phone)}</a>` : ''],
        ['Attorney email', a.email ? `<a href="mailto:${esc(a.email)}">${esc(a.email)}</a>` : ''],
        ['Tax bill mails to', p ? mailLines(p).map(esc).join('<br>') + `<br><span class="muted">as "${esc(title(p.owner))}"</span>` : ''],
        ['Family phone / email', '<span class="muted">Not published in probate or tax records. Reach the family through the attorney.</span>'],
      ])}</section>
      <section><h4>Draft outreach</h4>
        <div class="seg" id="lseg"><button data-w="rep" class="on">To personal rep (c/o attorney)</button><button data-w="attorney">To estate attorney</button></div>
        <textarea class="letter" id="letter"></textarea>
        <div class="acts" style="margin-top:8px"><button class="btn" data-copy>Copy letter</button><button class="btn ghost" data-sender>Sender details</button></div>
        <div id="senderbox" hidden style="margin-top:10px">${dl([
          ['Your name', `<input type="text" data-s="name" value="${esc(sender.name)}">`],
          ['Brokerage', `<input type="text" data-s="brokerage" value="${esc(sender.brokerage)}">`],
          ['Phone', `<input type="text" data-s="phone" value="${esc(sender.phone)}">`],
          ['Email', `<input type="text" data-s="email" value="${esc(sender.email)}">`],
        ])}<div class="muted" style="margin-top:6px">Saved in this browser only.</div></div>
      </section>
      <section><h4>Outreach status</h4>
        <select data-status>${STATUSES.map((s) => `<option${(st.s || 'New') === s ? ' selected' : ''}>${s}</option>`).join('')}</select>
        <textarea data-note rows="3" placeholder="Notes (saved in this browser)" style="margin-top:6px">${esc(st.n || '')}</textarea></section>
      <section><h4>Property</h4>${p ? dl([
        ['Address', esc(title(p.site) || 'No street address on the roll')],
        ['Area', esc(p.area)],
        ['Type', esc(l.propertyType || '')],
        ['Appraised value', money(p.value)],
        ['Subdivision', esc(title(p.subdivision))],
        ['Owner on roll', esc(p.owner)],
        ['Name match', esc(l.matchConfidence) + (l.matchConfidence !== 'Exact' ? ' <span class="muted">(verify)</span>' : '')],
        ['Homestead', p.homestead ? 'Yes (' + esc(p.homestead) + ')' : p.layer.startsWith('Orange') ? 'No' : '<span class="muted">Not published</span>'],
        ['Flood zone', esc(p.flood || '')],
        ['Legal', esc(p.legal || '')],
        ['Parcel', `PIN ${esc(p.pin)} &middot; ${esc(p.pid)}`],
        ['Record', esc(p.layer)],
      ]) + (others.length ? `<div class="other"><b>Other parcels under this name</b>${others.map((m) => `<div>${esc(title(m.site) || 'No address')}, ${esc(m.area)} &middot; ${money(m.value)} <span class="muted">(${esc(m.confidence.toLowerCase())} match, PIN ${esc(m.pin)})</span></div>`).join('')}</div>` : '')
        : '<div class="muted">No Gulf Shores or Orange Beach parcel is recorded under this name. The property may be held in a trust, under a spouse, or outside the beach towns.</div>'}</section>
      <section><h4>Probate notice</h4>${dl([
        ['Opened', fmt(l.opened) + ` <span class="muted">(${esc(l.openedBasis.toLowerCase())})</span>`],
        ['Hearing', l.hearing ? fmt(l.hearing) : ''],
        ['Published', (l.runDates || []).map(short).join(', ')],
        ['Seen in', (l.seenIn || []).map((s) => `<a href="${esc(pdfLink(s))}" target="_blank" rel="noopener">${esc(s.paper)}, ${short(s.date)}${s.page ? ' p. ' + s.page : ''}</a>`).join('<br>')],
        ['Court', 'Baldwin County Probate Court, Bay Minette'],
      ])}<div class="quote" style="margin-top:8px">${esc(l.noticeText)}</div></section>
      <section><h4>Why grade ${l.grade}</h4><ol>${reasons.map((r) => `<li><b class="${r.pts < 0 ? 'neg' : ''}">${r.pts > 0 ? '+' : ''}${r.pts}</b><span>${esc(r.label)}</span></li>`).join('')}</ol></section>
      <section class="acts">
        ${p ? `<a class="btn ghost" href="${maps}" target="_blank" rel="noopener">Map</a>` : ''}
        <a class="btn ghost" href="${esc(pdfLink(l.src))}" target="_blank" rel="noopener">Notice in newspaper</a>
        <a class="btn ghost" href="https://isv.kcsgis.com/al.baldwin_revenue/" target="_blank" rel="noopener">County parcel viewer</a>
      </section>`;
    const d = $('drawer');
    d.classList.add('open'); d.setAttribute('aria-hidden', 'false');
    let who = 'rep';
    const fill = () => { $('letter').value = letterTo(l, who); };
    fill();
    d.querySelector('[data-close]').onclick = closeDrawer;
    $('lseg').onclick = (e) => { const w = e.target.dataset.w; if (!w) return; who = w; $('lseg').querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.w === w)); fill(); };
    d.querySelector('[data-copy]').onclick = (e) => navigator.clipboard.writeText($('letter').value).then(() => { e.target.textContent = 'Copied'; setTimeout(() => { e.target.textContent = 'Copy letter'; }, 1500); });
    d.querySelector('[data-sender]').onclick = () => { $('senderbox').hidden = !$('senderbox').hidden; };
    d.querySelectorAll('[data-s]').forEach((inp) => { inp.oninput = () => { sender[inp.dataset.s] = inp.value; try { localStorage.setItem(SENDER_KEY, JSON.stringify(sender)); } catch (e) { /* ignore */ } fill(); }; });
    d.querySelector('[data-status]').onchange = (e) => { status[l.id] = { ...(status[l.id] || {}), s: e.target.value, t: Date.now() }; saveStatus(); render(); };
    d.querySelector('[data-note]').onchange = (e) => { status[l.id] = { ...(status[l.id] || {}), n: e.target.value, t: Date.now() }; saveStatus(); };
  }
  function closeDrawer() {
    $('drawer').classList.remove('open'); $('drawer').setAttribute('aria-hidden', 'true');
    selected = null; document.querySelectorAll('#rows tr.sel').forEach((tr) => tr.classList.remove('sel'));
  }

  // ------------------------------------------------------------ exports
  function download(name, rows) {
    const csv = rows.map((r) => r.map((v) => { const s = v == null ? '' : String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }).join(',')).join('\r\n');
    const el = document.createElement('a');
    el.href = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv' }));
    el.download = name; el.click(); setTimeout(() => URL.revokeObjectURL(el.href), 2000);
  }
  function exportCsv() {
    const head = ['Grade', 'Score', 'Opened', 'Opened basis', 'Case no.', 'Decedent', 'Estate type', 'Personal reps / petitioners', 'Relation', 'Heirs notified',
      'Attorney', 'Firm', 'Attorney address', 'Attorney phone', 'Attorney email', 'Property address', 'Area', 'Property type', 'Appraised', 'Owner on roll',
      'Tax mailing address', 'Tax mailing city', 'Tax mailing state', 'Tax mailing ZIP', 'Out of state', 'Homestead', 'Name match', 'Parcel PIN', 'Parcel ID', 'Other parcels',
      'Newspaper', 'Published', 'Notice PDF', 'Status', 'Notes', 'Score reasons'];
    download(`everything-beach-probate-leads-${today()}.csv`, [head].concat(view.map((l) => {
      const p = l.property || {}, a = l.attorney || {};
      return [l.grade, l.score, l.opened, l.openedBasis, l.caseNo, l.decedent, l.kind, l.reps.join('; '), l.petitionerRelation || '', (l.notified || []).join('; '),
        a.name, a.firm, a.address, a.phone, a.email, title(p.site), p.area, l.propertyType, p.value, p.owner, (p.mail || []).join(' '), p.mailCity, p.mailState, p.mailZip,
        l.ownerOutOfState ? 'Yes' : 'No', p.homestead || '', l.matchConfidence || '', p.pin, p.pid, (l.matches || []).filter((m) => m.pin !== p.pin).map((m) => m.site).join('; '),
        l.src.paper, (l.runDates || []).join(' '), l.src.pdf, statusOf(l), (status[l.id] || {}).n || '', (l.ruleIds || []).map((r) => RULE[r] && `${RULE[r].pts} ${RULE[r].label}`).join('; ')];
    })));
  }
  function exportMail() {
    const head = ['Lead', 'Name', 'Line 2', 'Address', 'City', 'State', 'ZIP', 'Kind'];
    const rows = [];
    for (const l of view) {
      if (statusOf(l) === 'Do not contact') continue;
      const a = l.attorney || {};
      const m = (a.address || '').match(/^(.*), ([^,]+), ([A-Z]{2}) (\d{5})$/);
      if (m) rows.push([l.caseNo, l.reps[0] ? `${l.reps[0]}, Personal Representative` : 'Personal Representative', `Estate of ${l.decedent}, c/o ${a.name}${a.firm ? ', ' + a.firm : ''}`, m[1], m[2], m[3], m[4], 'Personal rep c/o attorney']);
      const p = l.property;
      if (p && p.mail && p.mail.length) rows.push([l.caseNo, `Estate of ${l.decedent}`, '', title(p.mail.join(' ')), title(p.mailCity), p.mailState, p.mailZip, 'Tax mailing address']);
    }
    download(`everything-beach-probate-mailing-${today()}.csv`, [head].concat(rows));
  }

  // ------------------------------------------------------------ Sources tab
  const yn = (v) => (v === true ? '<span class="yes">Yes</span>' : v === false ? '<span class="no">No</span>' : `<span class="no">${esc(v)}</span>`);
  function renderSources() {
    const eds = (META.editions || []).slice().sort((x, y) => y.date.localeCompare(x.date) || x.paper.localeCompare(y.paper));
    const used = (META.sources || []);
    const rowsUsed = used.map((s) => `<tr><td><b>${esc(s.name)}</b><br><span class="muted">${esc(s.role)}</span></td>
      <td><a href="${esc(s.home)}" target="_blank" rel="noopener">${esc(s.publisher)}</a>${s.endpoint ? `<br><code>${esc(s.endpoint)}</code>` : ''}</td>
      <td>${esc(s.coverage)}</td><td>${esc(s.asOf)}</td><td class="num">${esc(s.count)}</td></tr>`).join('');
    const edRows = eds.map((e) => `<tr><td>${fmt(e.date)}</td><td>${esc(e.paper)}</td><td class="num">${e.estateNotices}</td><td><a href="${esc(encodeURI(e.url))}" target="_blank" rel="noopener">PDF</a></td></tr>`).join('');
    const fields = [
      ['Decedent name, case number, estate type', true, false, false],
      ['Date letters granted or petition filed', true, false, false],
      ['Personal representative / petitioner names', true, false, false],
      ['Heirs notified (will petitions)', true, false, false],
      ['Estate attorney name, firm, mailing address', true, false, false],
      ['Attorney phone and email', false, false, true],
      ['Property address, value, subdivision', false, true, false],
      ['Owner tax mailing address (out-of-state flag)', false, true, false],
      ['Homestead exemption', false, 'Orange Beach roll only', false],
      ['Family phone / email', false, false, false],
    ];
    const matrix = fields.map(([f, a, b, c]) => `<tr><td>${esc(f)}</td><td>${yn(a)}</td><td>${yn(b)}</td><td>${yn(c)}</td></tr>`).join('');
    const skipped = (META.notUsed || []).map((s) => `<tr><td><b>${esc(s.name)}</b><br><a href="${esc(s.home)}" target="_blank" rel="noopener">${esc(s.home.replace(/^https?:\/\//, '').replace(/\/$/, ''))}</a></td><td>${esc(s.why)}</td><td>${esc(s.use)}</td></tr>`).join('');
    $('view-sources').innerHTML = `
      <h2>Sources</h2>
      <p class="lede">${data.leads.length} estates opened between ${fmt(META.windowStart)} and ${fmt(META.asOf)}, read from ${eds.length} newspaper issues and matched against ${((META.parcels || {}).gulfShores || 0).toLocaleString()} Gulf Shores and ${((META.parcels || {}).orangeBeach || 0).toLocaleString()} Orange Beach parcels. Snapshot taken ${fmt(META.asOf)}; it does not refresh.</p>
      <h3>Sources used</h3>
      <table><thead><tr><th>Source</th><th>Publisher and endpoint</th><th>Coverage</th><th>As of</th><th class="num">Records</th></tr></thead><tbody>${rowsUsed}</tbody></table>
      <h3>What each source provides</h3>
      <table><thead><tr><th>Field</th><th>Probate notices</th><th>Parcel rolls</th><th>State Bar directory</th></tr></thead><tbody>${matrix}</tbody></table>
      <h3>Newspaper issues read</h3>
      <p>Alabama law requires the personal representative to publish notice of appointment once a week for three weeks, so each estate appears in several issues. Duplicates are merged by case number.</p>
      <table style="max-width:640px"><thead><tr><th>Issue</th><th>Paper</th><th class="num">Estate notices</th><th>File</th></tr></thead><tbody>${edRows}</tbody></table>
      <h3>Checked and not used</h3>
      <table><thead><tr><th>Source</th><th>Why not</th><th>Manual use</th></tr></thead><tbody>${skipped}</tbody></table>
      <h3>How a lead is built</h3>
      <ul>
        <li><b>Window.</b> An estate is in the snapshot when its letters were granted (or its petition filed) in the 30 days before ${fmt(META.asOf)}. Notices without either date use the first publication date.</li>
        <li><b>Property match.</b> The decedent's first and last name are compared with every owner listed on each parcel. A different middle initial rules a parcel out. Matches on initials alone are kept only inside Gulf Shores, Orange Beach and Fort Morgan.</li>
        <li><b>Area.</b> Gulf Shores parcels carry the city name. Orange Beach parcels are placed by their map location.</li>
        <li><b>Contacts.</b> Probate notices name the representative and the attorney, not the family's phone or email. Attorney phone and email come from the State Bar's public member directory. Write to the family care of the attorney.</li>
      </ul>`;
  }

  // ------------------------------------------------------------ Scoring tab
  function renderScoring() {
    const n = data.leads.length || 1;
    const hits = {}, grades = {};
    for (const l of data.leads) { (l.ruleIds || []).forEach((r) => { hits[r] = (hits[r] || 0) + 1; }); grades[l.grade] = (grades[l.grade] || 0) + 1; }
    const maxG = Math.max(1, ...Object.values(grades));
    const G = META.grades || [];
    const gradeRows = G.map((g, i) => {
      const hi = i === 0 ? 100 : G[i - 1].min - 1;
      const c = grades[g.grade] || 0;
      return `<tr><td><span class="grade g-${g.grade}">${g.grade}</span></td><td>${g.min}-${hi}</td><td>${esc(g.meaning)}</td><td class="num" style="width:230px"><span class="gbar" style="width:${Math.round((120 * c) / maxG)}px"></span>${c}</td></tr>`;
    }).join('');
    const ruleRows = RULES.map((f) => `<tr class="grp"><td colspan="4">${esc(f.factor)}<span>${esc(f.why)}</span></td></tr>` +
      f.rules.map((r) => `<tr><td>${esc(r.label)}</td><td class="muted">${esc(r.detail || '')}</td><td class="pts${r.pts < 0 ? ' neg' : ''}">${r.pts > 0 ? '+' : ''}${r.pts}</td><td class="num">${hits[r.id] || 0} <span class="muted">(${Math.round((100 * (hits[r.id] || 0)) / n)}%)</span></td></tr>`).join('')).join('');
    const ex = data.leads.slice().sort((x, y) => y.score - x.score)[0];
    $('view-scoring').innerHTML = `
      <h2>Scoring</h2>
      <p class="lede">Each estate is scored from 0 to 100 on how likely it is to produce a beach listing. Within a factor the first matching rule applies; the total is capped at 0 and 100. An estate with no matched parcel is always grade D.</p>
      <h3>Grades</h3>
      <table><thead><tr><th>Grade</th><th>Score</th><th>What to do</th><th class="num">Estates now</th></tr></thead><tbody>${gradeRows}</tbody></table>
      <h3>Rules</h3>
      <table><thead><tr><th>Rule</th><th>Condition</th><th class="num">Points</th><th class="num">Estates matching</th></tr></thead><tbody>${ruleRows}</tbody></table>
      ${ex ? `<h3>Worked example</h3>
      <p><b>Estate of ${esc(ex.decedent)}</b>, case ${esc(ex.caseNo)}${ex.property ? `: ${esc(title(ex.property.site))}, ${esc(ex.property.area)}, appraised ${money(ex.property.value)}` : ''}.</p>
      <table style="max-width:560px"><tbody>${(ex.ruleIds || []).map((r) => RULE[r]).map((r) => `<tr><td>${esc(r.label)}</td><td class="pts${r.pts < 0 ? ' neg' : ''}">${r.pts > 0 ? '+' : ''}${r.pts}</td></tr>`).join('')}
      <tr class="grp"><td>Score</td><td class="pts">${ex.score} &middot; grade ${ex.grade}</td></tr></tbody></table>` : ''}
      <h3>Outreach guidance</h3>
      <ul>
        <li>Write first, by mail, to the personal representative care of the estate attorney. The dashboard drafts both that letter and a short note to the attorney.</li>
        <li>Wait at least two weeks after letters are granted before any phone call, and only call the attorney's office, not the family, unless invited.</li>
        <li>Offer something useful (a value opinion, how an estate sale works locally), never pressure. Remove anyone who asks.</li>
      </ul>`;
  }

  // ------------------------------------------------------------ tabs + events
  function showTab() {
    const t = (location.hash || '#leads').slice(1);
    const tab = ['leads', 'sources', 'scoring'].includes(t) ? t : 'leads';
    ['leads', 'sources', 'scoring'].forEach((k) => { $('view-' + k).hidden = k !== tab; });
    document.querySelectorAll('#tabs a').forEach((x) => x.classList.toggle('on', x.dataset.tab === tab));
    if (tab !== 'leads') closeDrawer();
  }
  window.addEventListener('hashchange', showTab);
  $('filters').addEventListener('change', (e) => {
    const t = e.target;
    if (t.dataset.g) { if (t.checked) F[t.dataset.g].add(t.value); else F[t.dataset.g].delete(t.value); }
    else if (t.id === 'dfrom' || t.id === 'dto') F[t.id] = t.value;
    render();
  });
  let qt;
  $('q').addEventListener('input', (e) => { clearTimeout(qt); qt = setTimeout(() => { F.q = e.target.value.trim().toUpperCase(); render(); }, 120); });
  $('reset').onclick = () => { resetFilters(); render(); };
  $('head').onclick = (e) => {
    const k = e.target.dataset.k; if (!k) return;
    sort = sort.k === k ? { k, dir: sort.dir === 'asc' ? 'desc' : 'asc' } : { k, dir: ['score', 'grade', 'opened', 'value', 'src'].includes(k) ? 'desc' : 'asc' };
    render();
  };
  $('rows').onclick = (e) => { const tr = e.target.closest('tr[data-id]'); if (tr) openDrawer(tr.dataset.id); };
  $('csv').onclick = exportCsv;
  $('mail').onclick = exportMail;
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeDrawer(); });

  resetFilters();
  renderMeta();
  renderSources();
  renderScoring();
  showTab();
  render();
})();
