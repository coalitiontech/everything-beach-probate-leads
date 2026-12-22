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
  // 'LOT 7, SAMPLE DUNES, PHASE ONE, as recorded...' -> 'Lot 7, Sample Dunes'. Metes and bounds give nothing readable.
  const legalShort = (t) => { const m = String(t || '').match(/\b(?:lot|unit)\s+(?:no\.?\s*)?[a-z]?-?\d*[a-z]?,?\s+(?:of\s+)?[^,;:]{3,45}/i); return m && !/^the land|^parcel|^begin|^commenc/i.test(t) ? title(m[0]).trim() : ''; };
  const adr = (a) => title(a).replace(/,?\s+(?:Al|Alabama)\.?,?\s+(\d{5})(-\d{4})?/i, ', AL $1');
  const first = (name) => String(name || '').replace(/^(Mr|Mrs|Ms|Dr)\.?\s+/i, '').split(/\s+/)[0];

  const data = window.__DATA__ || { meta: {}, leads: [] };
  const META = data.meta || {};
  const RULES = META.rules || [];
  const FC_RULES = META.fcRules || [];
  const RULE = {};
  RULES.concat(FC_RULES).forEach((f) => f.rules.forEach((r) => { RULE[r.id] = { ...r, factor: f.factor }; }));
  const CORE = new Set(['Orange Beach', 'Gulf Shores', 'Fort Morgan']);

  const STATUS_KEY = 'eb-probate-status-v1';
  const SENDER_KEY = 'eb-probate-sender-v1';
  const STATUSES = ['New', 'Letter sent', 'Called attorney', 'Spoke with family', 'Valuation sent', 'Listing appointment', 'Listed', 'Not selling', 'Do not contact', 'Spoke with owner'];
  const STATUS_FOR = (l) => STATUSES.filter((s) => (l.fc ? !['Called attorney', 'Spoke with family'].includes(s) : s !== 'Spoke with owner'));
  let status = {};
  try { status = JSON.parse(localStorage.getItem(STATUS_KEY) || '{}'); } catch (e) { status = {}; }
  const saveStatus = () => { try { localStorage.setItem(STATUS_KEY, JSON.stringify(status)); } catch (e) { /* storage full */ } };
  const statusOf = (l) => (status[l.id] && status[l.id].s) || 'New';
  let sender = { name: '', phone: '', email: '', brokerage: 'Everything Beach' };
  try { sender = { ...sender, ...JSON.parse(localStorage.getItem(SENDER_KEY) || '{}') }; } catch (e) { /* defaults */ }

  // Days to a sale are counted when the page is opened, in the county's time zone, so they never go stale.
  const localToday = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Chicago', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
  const daysTo = (d) => Math.round((Date.parse(d + 'T12:00:00Z') - Date.parse(localToday() + 'T12:00:00Z')) / 864e5);
  const saleWords = (l) => {
    if (!l.saleDate) return 'Date not readable';
    const n = daysTo(l.saleDate);
    return n < 0 ? 'Sale date passed' : n === 0 ? 'Sale is today' : n === 1 ? 'Sale is tomorrow' : `Sale in ${n} days`;
  };

  // The time rule follows the calendar, so a lead cannot stay at grade A until its sale day. The same limits are in score_foreclosure().
  const rescore = (l) => {
    if (!l.saleDate) return;
    const n = daysTo(l.saleDate);
    l.ruleIds = (l.ruleIds || []).map((r) => (/^f_t\d+$/.test(r) ? (n >= 30 ? 'f_t30' : n >= 14 ? 'f_t14' : n >= 7 ? 'f_t7' : 'f_t0') : r));
    l.score = Math.max(0, Math.min(100, l.ruleIds.reduce((t, r) => t + (RULE[r] ? RULE[r].pts : 0), 0)));
    l.grade = (META.grades.find((g) => l.score >= g.min) || { grade: 'D' }).grade;
    if (n < 0) l.grade = 'D';
    else if ((n < 7 || !CORE.has(l.area)) && 'AB'.includes(l.grade)) l.grade = 'C';
  };

  // ------------------------------------------------------------ derived fields
  for (const l of data.leads) {
    const p = l.property;
    l.fc = l.leadType === 'foreclosure';
    l.typeLabel = l.fc ? 'Foreclosure sale' : 'Probate estate';
    l.src = (l.seenIn || []).slice(-1)[0] || {};
    if (l.fc) {
      rescore(l);
      l.mailKind = !l.rollMatchesBorrower ? 'Not known' : l.ownerOutOfState ? 'Out of state' : l.ownerOccupied ? 'At the property' : 'Elsewhere in Alabama';
      l.reps = [];
      l.repRole = '';
      l.kindShort = l.kind;
      l.keyDate = l.saleDate || '';
      l.place = adr(l.address || '').replace(/,?\s*AL \d{5}$/, '') || legalShort(l.legalText) || (p && p.site ? title(p.site) : '');
      l.name = l.place || 'Address not read';
      continue;
    }
    l.keyDate = l.opened;
    l.name = l.decedent;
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
    { k: 'grade', t: 'Grade', v: (l) => (l.fc && l.saleDate && daysTo(l.saleDate) < 0 ? -1000 : ({ A: 3, B: 2, C: 1 }[l.grade] || 0) * 1000) + l.score, r: (l) => `<span class="grade g-${l.grade}">${l.grade}</span> <span class="sc">${l.score}</span>` },
    { k: 'date', t: 'Opened / sale', v: (l) => l.keyDate, r: (l) => (l.fc ? `${l.saleDate ? short(l.saleDate) : 'Check notice'}<span class="l2">${saleWords(l)}</span>` : `${short(l.opened)}<span class="l2">${esc(l.openedBasis)}</span>`) },
    { k: 'name', t: 'Lead', v: (l) => l.name, r: (l) => `<span class="who">${l.fc ? '' : 'Estate of '}${esc(l.name)}</span><span class="l2">${l.fc ? 'Foreclosure &middot; ' + esc(l.kind) : 'Case ' + esc(l.caseNo) + ' &middot; ' + esc(l.kindShort)}</span>` },
    { k: 'site', t: 'Property', v: (l) => (l.fc ? l.area + l.place : l.property ? l.property.site : ''), r: (l) => (l.fc ? `${esc(l.town || l.area)}<span class="l2">${esc([l.propertyType, l.matchConfidence === 'Building' ? 'unit not resolved' : l.property ? 'parcel found' : 'not in city layers'].filter(Boolean).join(' \u00b7 '))}</span>` : l.property ? `${esc(title(l.property.site) || 'No street address')}<span class="l2">${esc(l.property.area)}${l.propertyType ? ' &middot; ' + esc(l.propertyType) : ''}${l.matches.length > 1 ? ' &middot; ' + l.matches.length + ' parcels' : ''}</span>` : '<span class="muted">None found</span>') },
    { k: 'value', t: 'Appraised / tax bill', num: 1, v: (l) => (l.property && l.property.value) || 0, r: (l) => (l.property && (l.property.value || l.property.mailCity) ? `${money(l.property.value)}<span class="l2">${l.property.mailCity ? esc(title(l.property.mailCity)) + ', ' + esc(l.property.mailState) : ''}${l.ownerOutOfState ? ' <span class="tag">out of state</span>' : ''}</span>` : '') },
    { k: 'rep', t: 'Write to', v: (l) => l.reps.join(', '), r: (l) => (l.fc ? `Property owner<span class="l2">${l.rollMatchesBorrower ? 'at the tax bill address' : 'address not confirmed'}</span>` : l.reps.length ? `${esc(l.reps[0])}${l.reps.length > 1 ? ` <span class="muted">+${l.reps.length - 1}</span>` : ''}<span class="l2">${esc(l.petitionerRelation ? l.petitionerRelation + ' of decedent' : l.repRole)}</span>` : '<span class="muted">Not named</span>') },
    { k: 'atty', t: 'Attorney / lender', v: (l) => (l.fc ? l.lender : l.attorney && l.attorney.name) || '', r: (l) => (l.fc ? (l.lender ? `${esc(l.lender)}<span class="l2">Lender</span>` : `<span class="muted">${/vendor/i.test(l.kind) ? 'Private seller' : 'Not read'}</span>`) : l.attorney && l.attorney.name ? `${esc(l.attorney.name)}<span class="l2">${esc(l.attorney.phone || l.attorney.city || '')}</span>` : '<span class="muted">None listed</span>') },
    { k: 'src', t: 'Source', v: (l) => l.src.date || '', r: (l) => `<a href="${esc(pdfLink(l.src))}" target="_blank" rel="noopener" onclick="event.stopPropagation()">${esc((l.src.paper || '').replace(/^The /, ''))}</a><span class="l2">${short(l.src.date)}${l.src.page ? ', p. ' + l.src.page : ''}</span>` },
    { k: 'status', t: 'Status', v: (l) => statusOf(l), r: (l) => (statusOf(l) === 'New' ? '<span class="muted">New</span>' : `<span class="status">${esc(statusOf(l))}</span>`) },
  ];
  const pdfLink = (s) => (s && s.pdf ? encodeURI(s.pdf) + (s.page ? '#page=' + s.page : '') : '#');

  // ------------------------------------------------------------ filters
  const GROUPS = {
    type: { el: 'f-type', key: (l) => l.typeLabel, order: ['Probate estate', 'Foreclosure sale'] },
    grade: { el: 'f-grade', key: (l) => l.grade, order: ['A', 'B', 'C', 'D'], label: { A: 'A  (70+)', B: 'B  (55-69)', C: 'C  (40-54)', D: 'D  (under 40, or no parcel)' } },
    area: { el: 'f-area', key: (l) => l.area, order: ['Orange Beach', 'Gulf Shores', 'Fort Morgan', 'Foley / Elberta', 'Rest of Baldwin County', 'No parcel found'] },
    kind: { el: 'f-kind', key: (l) => l.kindShort, order: ['Letters testamentary', 'Letters of administration', 'Ancillary letters', 'Will petition', 'Small estate', 'Settlement', 'Mortgage', "Vendor's lien", "Condo or owners' association lien"] },
    mail: { el: 'f-mail', key: (l) => l.mailKind, order: ['Out of state', 'Elsewhere in Alabama', 'At the property', 'Not known', 'No parcel'] },
    status: { el: 'f-status', key: (l) => statusOf(l), order: STATUSES, def: STATUSES.filter((s) => s !== 'Do not contact') },
  };
  // A value the lists above do not name still gets a checkbox, so no lead can be hidden by accident.
  for (const c of Object.values(GROUPS)) for (const l of data.leads) { const k = c.key(l); if (!c.order.includes(k)) c.order.push(k); }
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
      const hay = [l.name, l.decedent, l.caseNo, l.address, l.legalText, l.lender, l.town, l.typeLabel, l.reps.join(' '), (l.notified || []).join(' '), l.attorney && l.attorney.name, l.attorney && l.attorney.firm, p.site, p.owner, p.subdivision, p.pid, ...(l.matches || []).map((m) => m.site)].join(' ').toUpperCase();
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
  let sort = { k: 'grade', dir: 'desc' };
  let view = [];
  let selected = null;
  function compute() {
    view = data.leads.filter((l) => passes(l));
    const col = COLS.find((c) => c.k === sort.k);
    const m = sort.dir === 'asc' ? 1 : -1;
    view.sort((a, b) => {
      const x = col.v(a), y = col.v(b);
      const d = typeof x === 'number' && typeof y === 'number' ? x - y : String(x || '').localeCompare(String(y || ''));
      return d * m || String(b.keyDate).localeCompare(String(a.keyDate));
    });
  }
  function renderHead() {
    $('head').innerHTML = COLS.map((c) => `<th data-k="${c.k}"${c.num ? ' class="num"' : ''}${sort.k === c.k ? ` data-dir="${sort.dir}"` : ''}>${c.t}</th>`).join('');
  }
  function renderRows() {
    $('rows').innerHTML = view.map((l) => `<tr data-id="${esc(l.id)}"${selected === l.id ? ' class="sel"' : ''}>` +
      COLS.map((c) => `<td${c.num ? ' class="num"' : ''}>${c.r ? c.r(l) : esc(c.v(l))}</td>`).join('') + '</tr>').join('')
      || `<tr><td colspan="${COLS.length}" class="muted" style="padding:18px 10px">No leads match these filters.</td></tr>`;
  }
  function renderFigs() {
    const all = data.leads;
    const estates = all.filter((l) => !l.fc);
    const sales = all.filter((l) => l.fc);
    const cells = [
      [estates.length, `Probate estates opened since ${short(META.windowStart)}`],
      [estates.filter((l) => CORE.has(l.area)).length, 'Estates with a beach town parcel'],
      [sales.length, 'Foreclosure notices, all of Baldwin County'],
      [sales.filter((l) => CORE.has(l.area)).length, 'Foreclosures in the beach towns'],
      [all.filter((l) => l.grade === 'A' || l.grade === 'B').length, 'Grade A or B'],
      [all.filter((l) => statusOf(l) !== 'New').length, 'Worked so far'],
    ];
    $('figs').innerHTML = cells.map(([b, s]) => `<div><b>${b}</b><span>${s}</span></div>`).join('');
    $('count').innerHTML = `Showing <b>${view.length}</b> of ${all.length} leads`;
  }
  const issueDates = (META.editions || []).map((e) => e.date).sort();
  function renderMeta() {
    $('asof').innerHTML = `Snapshot <b>${fmt(META.asOf)}</b><br>Issues read: ${short(issueDates[0])} to ${short(issueDates[issueDates.length - 1])}`;
    $('notes').innerHTML = `<div class="note">This is a fixed snapshot taken ${fmt(META.asOf)}; it does not refresh. Estates are matched to property by the decedent's name and foreclosures by the parcel, lot or address printed in the notice, so <b>confirm the parcel</b> before you write. Sales are often postponed on the courthouse steps: <b>confirm the sale date</b> with the lender's attorney or in the latest paper.</div>`;
    $('footer').innerHTML = `<b>Sources.</b> Probate and foreclosure notices: Gulf Coast Media legal pages (Baldwin Times, Islander, Onlooker, Courier e-editions, ${(META.editions || []).length} issues). Property: City of Gulf Shores and City of Orange Beach parcel layers (Baldwin County Revenue Commission roll). Attorney phone and email: Alabama State Bar member directory.<br>
      <b>Use.</b> These notices are public. Write to a personal representative care of the estate attorney, and to an owner in foreclosure as "Property Owner" in a plain envelope. Do not promise to stop or delay a sale, and do not charge for foreclosure help. Honor any request to stop. Check phone numbers against the National Do Not Call Registry before calling.<br>
      <b>Names.</b> Borrowers are not named here. Decedents and personal representatives are, because the letter has to reach them.`;
  }
  function render() { compute(); renderFilters(); renderHead(); renderRows(); renderFigs(); }

  // ------------------------------------------------------------ letters
  const signature = () => [sender.name || '[Your name]', sender.brokerage || 'Everything Beach', sender.phone || '[Phone]', sender.email || '[Email]'].join('\n');
  function ownerLetter(l) {
    const p = l.property || {};
    const to = p.mail && p.mail.length ? mailLines(p).join('\n') : l.address ? adr(l.address) : '[Mailing address: look up the parcel first]';
    const where = l.address ? title(l.address).replace(/,.*$/, '') : l.place || 'your property';
    const town = l.town ? ` in ${l.town}` : '';
    return `Property Owner\n${to}\n\nDear Property Owner,\n\n` +
      `I am a local real estate agent with ${sender.brokerage || 'Everything Beach'}, and I am writing about ${where}${town}. A public notice in the newspaper lists it for a foreclosure sale${l.saleDate ? ` on ${fmt(l.saleDate)}` : ''}. If that has already been settled, please disregard this letter.\n\n` +
      `Some owners in this position choose to sell the home themselves. If you would like to know what that could look like, I can give you:\n` +
      `  - a written opinion of what the property would likely sell for today, at no charge\n` +
      `  - an honest answer about whether there is enough time to list it\n\n` +
      `I cannot stop or delay a foreclosure sale, and a listing does not change the date. Please keep talking with your loan servicer. A HUD-approved housing counselor can go over your options for free at 800-569-4287, and an attorney can explain your rights.\n\n` +
      `There is no obligation and no fee for either item above. If you would rather not hear from me again, tell me and I will take you off my list.\n\nSincerely,\n\n${signature()}`;
  }
  function letterTo(l, who) {
    if (l.fc) return ownerLetter(l);
    const p = l.property || {};
    const a = l.attorney || {};
    const rep = l.reps[0] || '';
    const dec = l.decedent.replace(/,?\s+(Jr|Sr|II|III|IV)\.?$/i, '');
    const place = p.site ? `${title(p.site)} in ${p.area}` : `property in ${p.area || 'south Baldwin County'}`;
    const sig = signature();
    const addr = (lines) => lines.filter(Boolean).join('\n');
    if (who === 'attorney') {
      return addr([a.name || 'Estate attorney', a.firm, a.address && a.address.replace(/, (?=[A-Z][a-z]+, [A-Z]{2} \d{5})/, '\n')]) +
        `\n\nRe: Estate of ${l.decedent}, Baldwin County Probate Case No. ${l.caseNo}\n\nDear ${a.name ? 'Attorney ' + a.name.split(/\s+/).pop().replace(/,$/, '') : 'Counsel'},\n\n` +
        `I am a local real estate agent with ${sender.brokerage || 'Everything Beach'} in Gulf Shores and Orange Beach. County records show the estate may include ${place}.\n\n` +
        `If it would help with the inventory or a later sale, I can provide a written broker opinion of value at no charge, and I am familiar with selling estate property through the Baldwin County Probate Court, including court-approved sales and out-of-state personal representatives.\n\n` +
        `If it is appropriate, please pass my contact information to ${rep || 'the personal representative'}. I will not contact the family directly unless you indicate that is welcome.\n\nThank you,\n\n${sig}`;
    }
    const to = rep ? `${rep}\n${l.repRole === 'Petitioner' ? 'Petitioner' : 'Personal Representative'}, Estate of ${l.decedent}` : `Personal Representative\nEstate of ${l.decedent}`;
    const care = a.name ? `c/o ${a.name}${a.firm ? ', ' + a.firm : ''}\n${(a.address || '').replace(/, (?=[A-Z][a-z]+, [A-Z]{2} \d{5})/, '\n')}` : l.property ? addr(mailLines(l.property)) : '[Mailing address: not in the notice, check the probate file]';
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
    const seen = (l.seenIn || []).map((s) => `<a href="${esc(pdfLink(s))}" target="_blank" rel="noopener">${esc(s.paper)}, ${short(s.date)}${s.page ? ' p. ' + s.page : ''}</a>`).join('<br>');
    const head = l.fc ? { h: esc(l.name), s: `Foreclosure sale &middot; ${esc(l.kind)}` } : { h: `Estate of ${esc(l.decedent)}`, s: `Case ${esc(l.caseNo)} &middot; ${esc(l.kind)}` };
    const contacts = l.fc ? `<section><h4>Sale</h4>${dl([
        ['Sale date', l.saleDate ? `<b>${fmt(l.saleDate)}</b><br><span class="muted">${saleWords(l)}</span>` : `<b>Not readable in print</b><br><span class="muted">${l.printedSaleDate ? 'The last date that can be read is ' + fmt(l.printedSaleDate) + ', which had passed while the notice was still running. ' : ''}Open the notice to check.</span>`],
        ['Postponed', l.postponed ? 'Yes, at least once' : l.saleDateUnclear ? 'Probably. Check the notice' : 'No postponement found in the text read'],
        ['Place', 'Baldwin County Courthouse, Bay Minette'],
        ['Lender', l.lender ? esc(l.lender) : `<span class="muted">${/vendor/i.test(l.kind) ? 'A private seller who financed the sale' : 'Not read from the notice'}</span>`],
        ['Lien', esc(l.kind)],
      ])}</section>
      <section><h4>Contact</h4>${dl([
        ['Write to', 'Property Owner <span class="muted">(borrowers are not named on this page)</span>'],
        ['Mailing address', p && p.mail && p.mail.length ? mailLines(p).map(esc).join('<br>') + '<br><span class="muted">Tax bill address. The roll owner is the borrower in the notice.' + (p.layer.startsWith('Orange') ? ' This roll is from December 2023, so check that the address is current.' : '') + '</span>'
          : p && l.matchConfidence !== 'Building' ? '<span class="muted">The tax roll shows a different owner from the notice, so its mailing address is not used. Check the county parcel viewer.</span>'
            : '<span class="muted">Not confirmed. Check the county parcel viewer.</span>'],
        ['Phone / email', '<span class="muted">Not published in the notice or the tax roll.</span>'],
      ])}</section>` : null;
    $('drawer').innerHTML = `
      <header><button class="x" data-close aria-label="Close">&times;</button>
        <h2>${head.h}</h2>
        <div>${head.s} &middot; grade ${l.grade}, score ${l.score}</div></header>
      ${contacts || `<section><h4>Contacts</h4>${dl([
        [esc(l.repRole || 'Personal rep'), l.reps.length ? l.reps.map(esc).join('<br>') + (l.petitionerRelation ? `<br><span class="muted">${esc(l.petitionerRelation)} of the decedent</span>` : '') : '<span class="muted">Not named in the notice</span>'],
        ['Heirs notified', (l.notified || []).length ? l.notified.map(esc).join('<br>') : ''],
        ['Estate attorney', a.name ? esc(a.name) + (a.firm ? `<br><span class="muted">${esc(a.firm)}</span>` : '') : ''],
        ['Attorney address', esc(a.address || '')],
        ['Attorney phone', a.phone ? `<a href="tel:${esc(a.phone.replace(/\D/g, ''))}">${esc(a.phone)}</a>` : ''],
        ['Attorney email', a.email ? `<a href="mailto:${esc(a.email)}">${esc(a.email)}</a>` : ''],
        ['Tax bill mails to', p ? mailLines(p).map(esc).join('<br>') + `<br><span class="muted">as "${esc(title(p.owner))}"</span>` : ''],
        ['Family phone / email', '<span class="muted">Not published in probate or tax records. Reach the family through the attorney.</span>'],
      ])}</section>`}
      <section><h4>Draft outreach</h4>
        ${l.fc ? '<div class="muted" style="margin-bottom:8px">Send in a plain envelope. Nothing on the outside should mention foreclosure.' + (l.saleDate && daysTo(l.saleDate) < 0 ? ' <b>The sale date has passed: check what happened before writing.</b>' : '') + '</div>' : '<div class="seg" id="lseg"><button data-w="rep" class="on">To personal rep (c/o attorney)</button><button data-w="attorney">To estate attorney</button></div>'}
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
        <select data-status>${STATUS_FOR(l).map((s) => `<option${(st.s || 'New') === s ? ' selected' : ''}>${s}</option>`).join('')}</select>
        <textarea data-note rows="3" placeholder="Notes (saved in this browser)" style="margin-top:6px">${esc(st.n || '')}</textarea></section>
      <section><h4>Property</h4>${p ? dl([
        ['Address', esc(title(p.site) || 'No street address on the roll')],
        ['Area', esc(p.area)],
        ['Type', esc(l.propertyType || '')],
        ['Appraised value', money(p.value)],
        ['Subdivision', esc(title(p.subdivision))],
        ['Owner on roll', l.fc ? (l.matchConfidence === 'Building' ? '' : l.rollMatchesBorrower ? 'Same as the borrower in the notice' : 'Different from the notice') : esc(p.owner)],
        [l.fc ? 'Matched by' : 'Name match', l.fc ? esc(l.matchConfidence) + (l.matchConfidence === 'Building' ? ' <span class="muted">(the unit is not in the layer)</span>' : '') : esc(l.matchConfidence) + (l.matchConfidence !== 'Exact' ? ' <span class="muted">(verify)</span>' : '')],
        ['Homestead', l.fc && l.matchConfidence === 'Building' ? '' : p.homestead ? 'Yes (' + esc(p.homestead) + ')' : p.layer.startsWith('Orange') ? 'No' : '<span class="muted">Not published</span>'],
        ['Flood zone', esc(p.flood || '')],
        ['Legal', esc(p.legal || '')],
        ['Parcel', p.pin ? `PIN ${esc(p.pin)} &middot; ${esc(p.pid)}` : ''],
        ['Record', esc(p.layer)],
      ]) + (others.length ? `<div class="other"><b>Other parcels under this name</b>${others.map((m) => `<div>${esc(title(m.site) || 'No address')}, ${esc(m.area)} &middot; ${money(m.value)} <span class="muted">(${esc(String(m.confidence || '').toLowerCase())} match, PIN ${esc(m.pin)})</span></div>`).join('')}</div>` : '')
        : l.fc ? dl([['Address', esc(adr(l.address || '') || 'Not read from the notice')], ['Area', esc(l.town || l.area)]]) + '<div class="muted">Not found in the Gulf Shores or Orange Beach parcel layers, which cover the south of the county.</div>'
        : '<div class="muted">No Gulf Shores or Orange Beach parcel is recorded under this name. The property may be held in a trust, under a spouse, or outside the beach towns.</div>'}</section>
      ${l.fc ? `<section><h4>Foreclosure notice</h4>${dl([
        ['First seen', fmt(l.opened)],
        ['Printed in', seen],
        ['Legal description', esc(l.legalText || '')],
      ])}<div class="muted" style="margin-top:8px">The full notice is in the paper. It names the borrower, so the text is not copied here.</div></section>` : `<section><h4>Probate notice</h4>${dl([
        ['Opened', fmt(l.opened) + ` <span class="muted">(${esc(l.openedBasis.toLowerCase())})</span>`],
        ['Hearing', l.hearing ? fmt(l.hearing) : ''],
        ['Published', (l.runDates || []).map(short).join(', ')],
        ['Seen in', (l.seenIn || []).map((s) => `<a href="${esc(pdfLink(s))}" target="_blank" rel="noopener">${esc(s.paper)}, ${short(s.date)}${s.page ? ' p. ' + s.page : ''}</a>`).join('<br>')],
        ['Court', 'Baldwin County Probate Court, Bay Minette'],
      ])}<div class="quote" style="margin-top:8px">${esc(l.noticeText)}</div></section>`}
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
    if ($('lseg')) $('lseg').onclick = (e) => { const w = e.target.dataset.w; if (!w) return; who = w; $('lseg').querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.w === w)); fill(); };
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
    const csv = rows.map((r) => r.map((v) => { let s = v == null ? '' : String(v); if (/^[=+@-]/.test(s) && Number.isNaN(Number(s))) s = "'" + s; return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; }).join(',')).join('\r\n');
    const el = document.createElement('a');
    el.href = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv' }));
    el.download = name; el.click(); setTimeout(() => URL.revokeObjectURL(el.href), 2000);
  }
  function exportCsv() {
    const head = ['Lead type', 'Grade', 'Score', 'Sale date', 'Postponed', 'Lender', 'Notice address', 'Opened', 'Opened basis', 'Case no.', 'Decedent', 'Estate type', 'Personal reps / petitioners', 'Relation', 'Heirs notified',
      'Attorney', 'Firm', 'Attorney address', 'Attorney phone', 'Attorney email', 'Property address', 'Area', 'Property type', 'Appraised', 'Owner on roll',
      'Tax mailing address', 'Tax mailing city', 'Tax mailing state', 'Tax mailing ZIP', 'Out of state', 'Homestead', 'Match basis', 'Parcel PIN', 'Parcel ID', 'Other parcels',
      'Newspaper', 'Published', 'Notice PDF', 'Status', 'Notes', 'Score reasons'];
    download(`everything-beach-leads-${today()}.csv`, [head].concat(view.map((l) => {
      const p = l.property || {}, a = l.attorney || {};
      return [l.typeLabel, l.grade, l.score, l.fc ? l.saleDate || 'Check notice' : '', l.fc ? (l.postponed ? 'Yes' : l.saleDateUnclear ? 'Probably' : 'None found') : '', l.lender || '', l.address || '', l.opened, l.openedBasis, l.caseNo, l.decedent, l.kind, l.reps.join('; '), l.petitionerRelation || '', (l.notified || []).join('; '),
        a.name, a.firm, a.address, a.phone, a.email, title(p.site), p.area, l.propertyType, p.value, p.owner, (p.mail || []).join(' '), p.mailCity, p.mailState, p.mailZip,
        l.ownerOutOfState ? 'Yes' : 'No', p.homestead || '', l.matchConfidence || '', p.pin, p.pid, (l.matches || []).filter((m) => m.pin !== p.pin).map((m) => m.site).join('; '),
        l.src.paper, l.fc ? [...new Set((l.seenIn || []).map((x) => x.date))].join(' ') : (l.runDates || []).join(' '), l.src.pdf, statusOf(l), (status[l.id] || {}).n || '', (l.ruleIds || []).map((r) => RULE[r] && `${RULE[r].pts} ${RULE[r].label}`).join('; ')];
    })));
  }
  function exportMail() {
    const head = ['Lead', 'Name', 'Line 2', 'Address', 'City', 'State', 'ZIP', 'Kind'];
    const rows = [];
    for (const l of view) {
      if (statusOf(l) === 'Do not contact') continue;
      if (l.fc) {   // only a confirmed tax bill address, and only with a week or more left: a letter needs time to arrive
        const o = l.property;
        if (o && o.mail && o.mail.length && o.mailZip && l.saleDate && daysTo(l.saleDate) >= 7) rows.push([l.name, 'Property Owner', '', title(o.mail.join(' ')), title(o.mailCity), o.mailState, o.mailZip, 'Foreclosure: owner tax bill address']);
        continue;
      }
      const a = l.attorney || {};
      const m = (a.address || '').match(/^(.*), ([^,]+), ([A-Z]{2}) (\d{5})$/);
      if (m) rows.push([l.caseNo, l.reps[0] ? `${l.reps[0]}, Personal Representative` : 'Personal Representative', `Estate of ${l.decedent}, c/o ${a.name}${a.firm ? ', ' + a.firm : ''}`, m[1], m[2], m[3], m[4], 'Personal rep c/o attorney']);
      const p = l.property;
      if (p && p.mail && p.mail.length) rows.push([l.caseNo, `Estate of ${l.decedent}`, '', title(p.mail.join(' ')), title(p.mailCity), p.mailState, p.mailZip, 'Tax mailing address']);
    }
    download(`everything-beach-mailing-${today()}.csv`, [head].concat(rows));
  }

  // ------------------------------------------------------------ Sources tab
  const yn = (v) => (v === true ? '<span class="yes">Yes</span>' : v === false ? '<span class="no">No</span>' : `<span class="no">${esc(v)}</span>`);
  function renderSources() {
    const eds = (META.editions || []).slice().sort((x, y) => y.date.localeCompare(x.date) || x.paper.localeCompare(y.paper));
    const used = (META.sources || []);
    const rowsUsed = used.map((s) => `<tr><td><b>${esc(s.name)}</b><br><span class="muted">${esc(s.role)}</span></td>
      <td><a href="${esc(s.home)}" target="_blank" rel="noopener">${esc(s.publisher)}</a>${s.endpoint ? `<br><code>${esc(s.endpoint)}</code>` : ''}</td>
      <td>${esc(s.coverage)}</td><td>${esc(s.asOf)}</td><td class="num">${esc(s.count)}</td></tr>`).join('');
    const edRows = eds.map((e) => `<tr><td>${fmt(e.date)}</td><td>${esc(e.paper)}</td><td class="num">${e.estateNotices}</td><td class="num">${e.saleNotices || 0}</td><td><a href="${esc(encodeURI(e.url))}" target="_blank" rel="noopener">PDF</a></td></tr>`).join('');
    const fields = [
      ['Decedent, case number, estate type, date opened', true, false, false, false],
      ['Personal representative, petitioner, heirs notified', true, false, false, false],
      ['Estate attorney name, firm, mailing address', true, false, false, false],
      ['Attorney phone and email', false, false, false, true],
      ['Foreclosure sale date and postponements', false, true, false, false],
      ['Lender and type of lien', false, true, false, false],
      ['Property address', false, 'Most notices', true, false],
      ['Appraised value, subdivision', false, false, true, false],
      ['Owner tax mailing address (out-of-state flag)', false, false, true, false],
      ['Homestead exemption', false, false, 'Orange Beach roll only', false],
      ['Family or owner phone and email', false, false, false, false],
    ];
    const matrix = fields.map(([f, ...v]) => `<tr><td>${esc(f)}</td>${v.map((x) => `<td>${yn(x)}</td>`).join('')}</tr>`).join('');
    const D = META.dropped || {};
    const nFc = data.leads.filter((l) => l.fc).length;
    const skipped = (META.notUsed || []).map((s) => `<tr><td><b>${esc(s.name)}</b><br><a href="${esc(s.home)}" target="_blank" rel="noopener">${esc(s.home.replace(/^https?:\/\//, '').replace(/\/$/, ''))}</a></td><td>${esc(s.why)}</td><td>${esc(s.use)}</td></tr>`).join('');
    $('view-sources').innerHTML = `
      <h2>Sources</h2>
      <p class="lede">${data.leads.length - nFc} estates opened between ${fmt(META.windowStart)} and ${fmt(META.asOf)} and ${nFc} foreclosure notices, read from ${eds.length} newspaper issues and matched against ${((META.parcels || {}).gulfShores || 0).toLocaleString()} Gulf Shores and ${((META.parcels || {}).orangeBeach || 0).toLocaleString()} Orange Beach parcels. Snapshot taken ${fmt(META.asOf)}; it does not refresh.</p>
      <h3>Sources used</h3>
      <table><thead><tr><th>Source</th><th>Publisher and endpoint</th><th>Coverage</th><th>As of</th><th class="num">Records</th></tr></thead><tbody>${rowsUsed}</tbody></table>
      <h3>What each source provides</h3>
      <table><thead><tr><th>Field</th><th>Probate notices</th><th>Foreclosure notices</th><th>Parcel rolls</th><th>State Bar directory</th></tr></thead><tbody>${matrix}</tbody></table>
      <h3>Newspaper issues read</h3>
      <p>Alabama law requires the personal representative to publish notice of appointment once a week for three weeks, and lenders to do the same before a foreclosure sale (some run longer), so each one appears in several issues. The Islander, Onlooker and Courier share one legal section. Estates are merged by case number and foreclosures by the mortgage's recording number.</p>
      <table style="max-width:640px"><thead><tr><th>Issue</th><th>Paper</th><th class="num">Estate</th><th class="num">Foreclosure</th><th>File</th></tr></thead><tbody>${edRows}</tbody></table>
      <h3>Checked and not used</h3>
      <table><thead><tr><th>Source</th><th>Why not</th><th>Manual use</th></tr></thead><tbody>${skipped}</tbody></table>
      <h3>How a lead is built</h3>
      <ul>
        <li><b>Foreclosures.</b> A notice is kept while its sale is still ahead on ${fmt(META.asOf)}. Of ${META.salesParsed || 0} notices found, ${D.passed || 0} had a sale date already passed (${D.passedBeach || 0} of them known to be in the beach towns), ${D.stale || 0} stopped running weeks ago with no readable date, and ${D.noProperty || 0} are split across newspaper columns so that their property could not be read safely. All of these are left out, so a few live sales may be missing: check the paper's legal pages too. When a column break hides part of a notice, the missing part is taken from another week or left blank.</li>
        <li><b>Foreclosure property.</b> Matched by parcel number, then lot or unit with the subdivision name, then street address. When a condo unit is not in the parcel layer, the building is shown without a value or mailing address.</li>
        <li><b>No notice of default.</b> Alabama lenders do not record a public notice of default before a sale, so the printed sale notice is the earliest public sign these sources give.</li>
        <li><b>Window.</b> An estate is in the snapshot when its letters were granted (or its petition filed) between ${fmt(META.windowStart)} and ${fmt(META.asOf)}. Notices without either date use the first publication date.</li>
        <li><b>Estate property.</b> The decedent's first and last name are compared with every owner listed on each parcel. A different middle initial rules a parcel out. Matches on initials alone are kept only inside Gulf Shores, Orange Beach and Fort Morgan.</li>
        <li><b>Area.</b> Gulf Shores parcels carry the city name. Orange Beach parcels are placed by their map location.</li>
        <li><b>Contacts.</b> Probate notices name the representative and the attorney, not the family's phone or email. Attorney phone and email come from the State Bar's public member directory. Write to the family care of the attorney.</li>
      </ul>`;
  }

  // ------------------------------------------------------------ Scoring tab
  function renderScoring() {
    const hits = {}, grades = {};
    for (const l of data.leads) { (l.ruleIds || []).forEach((r) => { hits[r] = (hits[r] || 0) + 1; }); grades[l.grade] = (grades[l.grade] || 0) + 1; }
    const maxG = Math.max(1, ...Object.values(grades));
    const G = META.grades || [];
    const gradeRows = G.map((g, i) => {
      const hi = i === 0 ? 100 : G[i - 1].min - 1;
      const c = grades[g.grade] || 0;
      return `<tr><td><span class="grade g-${g.grade}">${g.grade}</span></td><td>${g.min}-${hi}</td><td>${esc(g.meaning)}</td><td class="num" style="width:230px"><span class="gbar" style="width:${Math.round((120 * c) / maxG)}px"></span>${c}</td></tr>`;
    }).join('');
    const countOf = { p: data.leads.filter((l) => !l.fc).length || 1, f: data.leads.filter((l) => l.fc).length || 1 };
    const table = (rules, n) => rules.map((f) => `<tr class="grp"><td colspan="4">${esc(f.factor)}<span>${esc(f.why)}</span></td></tr>` +
      f.rules.map((r) => `<tr><td>${esc(r.label)}</td><td class="muted">${esc(r.detail || '')}</td><td class="pts${r.pts < 0 ? ' neg' : ''}">${r.pts > 0 ? '+' : ''}${r.pts}</td><td class="num">${hits[r.id] || 0} <span class="muted">(${Math.round((100 * (hits[r.id] || 0)) / n)}%)</span></td></tr>`).join('')).join('');
    const best = (fc) => data.leads.filter((l) => l.fc === fc).sort((x, y) => y.score - x.score)[0];
    const example = (ex) => (ex ? `<p><b>${ex.fc ? esc(ex.name) : 'Estate of ' + esc(ex.decedent)}</b>${ex.fc ? `, sale ${ex.saleDate ? fmt(ex.saleDate) : 'date not read'}` : `, case ${esc(ex.caseNo)}`}${ex.property ? `: ${esc(title(ex.property.site))}, ${esc(ex.property.area)}${ex.property.value ? ', appraised ' + money(ex.property.value) : ''}` : ''}.</p>
      <table style="max-width:560px"><tbody>${(ex.ruleIds || []).map((r) => RULE[r]).filter(Boolean).map((r) => `<tr><td>${esc(r.label)}</td><td class="pts${r.pts < 0 ? ' neg' : ''}">${r.pts > 0 ? '+' : ''}${r.pts}</td></tr>`).join('')}
      <tr class="grp"><td>Score</td><td class="pts">${ex.score} &middot; grade ${ex.grade}</td></tr></tbody></table>` : '');
    const ruleHead = '<thead><tr><th>Rule</th><th>Condition</th><th class="num">Points</th><th class="num">Leads matching</th></tr></thead>';
    $('view-scoring').innerHTML = `
      <h2>Scoring</h2>
      <p class="lede">Every lead is scored from 0 to 100 on how likely it is to produce a beach listing. Estates and foreclosures use separate rules. An estate with no matched parcel is always grade D, and a foreclosure outside the beach towns, or with its sale under a week away, is never above C. A sale date that has passed is grade D.</p>
      <h3>Grades</h3>
      <table><thead><tr><th>Grade</th><th>Score</th><th>What to do</th><th class="num">Leads now</th></tr></thead><tbody>${gradeRows}</tbody></table>
      <h3>Probate rules</h3>
      <table>${ruleHead}<tbody>${table(RULES, countOf.p)}</tbody></table>
      <h3>Foreclosure rules</h3>
      <p>Days to the sale are counted when you open the page, so grades fall as a sale gets close. Value and mailing address are only known inside the two city parcel layers.</p>
      <table>${ruleHead}<tbody>${table(FC_RULES, countOf.f)}</tbody></table>
      <h3>Worked examples</h3>
      ${example(best(false))}${example(best(true))}
      <h3>Outreach guidance</h3>
      <ul>
        <li>Write first, by mail, to the personal representative care of the estate attorney. The dashboard drafts both that letter and a short note to the attorney.</li>
        <li>Wait at least two weeks after letters are granted before any phone call, and only call the attorney's office, not the family, unless invited.</li>
        <li>For a foreclosure, look at the time left first. Under two weeks is rarely enough to list and close. Address the owner as "Property Owner", never by name, and never say or imply that you can stop or delay the sale: federal rules on mortgage relief services cover that kind of promise.</li>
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
    sort = sort.k === k ? { k, dir: sort.dir === 'asc' ? 'desc' : 'asc' } : { k, dir: ['score', 'grade', 'value', 'src'].includes(k) ? 'desc' : 'asc' };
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
