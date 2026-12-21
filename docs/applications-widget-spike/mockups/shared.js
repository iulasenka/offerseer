// Spike only: page shell, sample filtering and counts shared by both options.
(() => {
  const FUNNEL = ['Applied', 'Acknowledged', 'Screening', 'Interviewing', 'Final round', 'Offer', 'Accepted'];
  const START = ['Saved', 'Approached'], PAUSED = ['On hold', 'Ghosted'];
  const CLOSED = ['Rejected', 'Withdrawn', 'Position closed', 'Not pursued'];
  const ALL = [...START, ...FUNNEL, ...PAUSED, ...CLOSED];
  const COLOR = { Saved: '#6A4BB8', Approached: '#6A4BB8', Applied: '#6990DC', Acknowledged: '#4F7FDA', Screening: '#3268CF',
    Interviewing: '#2457C5', 'Final round': '#1B459E', Offer: '#123172', Accepted: '#17803D', 'On hold': '#B5600D', Ghosted: '#B5600D',
    Rejected: '#5F6779', Withdrawn: '#5F6779', 'Position closed': '#5F6779', 'Not pursued': '#5F6779' };
  const CHANNEL = { company_site: 'Company website', job_board: 'Job board', referral: 'Referral', recruiter: 'Recruiter', network: 'Network', other: 'Other' };
  const OPTIONS = [['option-a-tabs', 'A · Status tabs'], ['option-b-bar', 'B · Proportion bar']];

  const query = new URLSearchParams(location.search);
  const initial = () => ({ stages: [], mode: 'exact', q: '', channel: '', days: '' });
  let state = { ...initial(), mode: query.get('mode') === 'reached' ? 'reached' : 'exact', channel: query.get('channel') || '',
    stages: (query.get('stages') || '').split(',').filter(s => ALL.includes(s)) };
  let option;

  const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const dot = s => `<span class="dot" style="background:${COLOR[s]}" aria-hidden="true"></span>`;
  // "Ever reached": it has been in that stage, or, on the path Applied → Accepted, got further (skipped steps count).
  function reached(a, s) {
    const seen = a.history;
    if (seen.includes(s)) return true;
    if (!FUNNEL.includes(s)) return false; // Saved, Approached, paused and closed stages aren't steps on the path
    const fromRecruiter = seen[0] === 'Approached';
    const applied = !fromRecruiter || seen.includes('Applied') || seen.includes('Acknowledged');
    // A recruiter's screening doesn't prove you applied.
    if ((s === 'Applied' || s === 'Acknowledged') && !applied) return false;
    if (seen.some(x => FUNNEL.indexOf(x) > FUNNEL.indexOf(s))) return true;
    // Same rule as the Dashboard: a rejection, hold or ghosting implies you applied, even if it's the first record.
    return s === 'Applied' && !fromRecruiter && seen.some(x => [...PAUSED, ...CLOSED].includes(x) && x !== 'Not pursued');
  }
  const matches = (a, s) => state.mode === 'reached' ? reached(a, s) : a.current_stage === s;
  const selected = a => !state.stages.length || state.stages.some(s => matches(a, s));
  const date = v => {
    if (!v) return '—';
    const [, m, d] = v.split('-').map(Number);
    return `${d} ${['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m - 1]}`;
  };
  const tint = s => START.includes(s) ? '#F1EDFA' : PAUSED.includes(s) ? '#FBEFE3' : CLOSED.includes(s) ? '#EEF0F4' : s === 'Accepted' ? '#E1F1E7' : '#EAF0FC';

  function context() {
    const q = state.q.trim().toLowerCase();
    const since = state.days && new Date(Date.parse(SAMPLE_TODAY) - state.days * 864e5).toISOString().slice(0, 10);
    // Counts follow search, channel and date, but not the stage selection (FR-2.7).
    const base = SAMPLE.filter(a => (!state.channel || a.channel === state.channel) && (!since || (a.applied_on && a.applied_on >= since)) &&
      (!q || [a.company, a.role_title, a.via, a.location].some(v => v?.toLowerCase().includes(q))));
    const now = Object.fromEntries(ALL.map(s => [s, base.filter(a => a.current_stage === s).length]));
    const count = s => base.filter(a => matches(a, s)).length;
    const countAny = stages => base.filter(a => stages.some(s => matches(a, s))).length; // each application once
    const sum = stages => stages.reduce((n, s) => n + now[s], 0);
    return { state, base, now, count, countAny, sum, total: base.length, rows: base.filter(selected), selected,
      on: s => state.stages.includes(s), FUNNEL, START, PAUSED, CLOSED, ALL, COLOR, dot, esc };
  }

  function render() {
    const key = document.activeElement?.dataset?.key;
    const c = context();
    document.querySelector('#widget').innerHTML = option.render(c);
    document.querySelector('#rows').innerHTML = c.rows.map(a => `<tr>
      <td><strong>${esc(a.company)}</strong><span class="role">${esc(a.role_title)}</span>${a.via ? `<small>${esc(a.via)}</small>` : ''}</td>
      <td class="optional">${CHANNEL[a.channel] || esc(a.channel)}</td>
      <td><span class="chip" style="background:${tint(a.current_stage)};${PAUSED.includes(a.current_stage) ? 'border:1px dashed #B5600D' : ''}">${dot(a.current_stage)}${a.current_stage}</span>${a.closed_from_stage && a.current_stage !== 'Not pursued' ? `<small>from ${a.closed_from_stage}</small>` : ''}</td>
      <td class="date optional">${date(a.applied_on)}</td><td class="date">${date(a.last_activity_at)}</td></tr>`).join('');
    document.querySelector('.empty').hidden = c.rows.length > 0;
    document.querySelector('.match').textContent = `${c.rows.length} of ${SAMPLE.length}`;
    document.querySelector('.clear').disabled = JSON.stringify(state) === JSON.stringify(initial());
    if (key) document.querySelector(`[data-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  window.mount = o => {
    option = o;
    const here = location.pathname.split('/').pop();
    document.body.innerHTML = `<nav class="nav" aria-label="Main">
      <div class="brand">OfferSeer<small>Private · stored on this device</small></div>
      <div class="item">Dashboard</div><div class="item on">Applications<span>70</span></div>
      ${['Review queue', 'Documents', 'Interviews', 'Skill gaps', 'Connections', 'Privacy &amp; AI', 'Settings'].map(t => `<div class="item">${t}</div>`).join('')}
      <div class="switcher"><b>Spike options</b>${OPTIONS.map(([f, t]) => `<a href="${f}.html" class="${here === f + '.html' ? 'on' : ''}">${t}</a>`).join('')}</div></nav>
      <main><div class="content">
        <div class="head"><div><h1>Applications</h1><p class="sub">70 in total: 64 applied, 3 saved, 2 recruiter approaches, 1 not pursued</p></div>
          <div class="actions"><button class="btn">Export CSV</button><button class="btn p">+ Add application</button></div></div>
        <div class="notice"><span><b>1 possible duplicate</b> found</span><button>Review</button></div>
        <div id="widget"></div>
        <div class="workspace">
          <section class="card list">
            <div class="toolbar"><input type="search" aria-label="Search" placeholder="Company, role, referrer…">
              <select id="channel" aria-label="Channel"><option value="">All channels</option>${Object.entries(CHANNEL).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select>
              <select id="days" aria-label="Applied"><option value="">Any time</option>${[7, 30, 90].map(n => `<option value="${n}">Last ${n} days</option>`).join('')}</select>
              <button class="clear">Clear</button><span class="match" role="status"></span></div>
            <div class="scroll"><table aria-label="Applications"><thead><tr><th>Company · role</th><th class="optional">Channel</th><th>Stage</th><th class="optional">Applied</th><th>Last activity</th></tr></thead>
              <tbody id="rows"></tbody></table><p class="empty">No applications match these filters.</p></div>
          </section></div></div></main>`;

    const search = document.querySelector('input[type=search]'), channel = document.querySelector('#channel'), days = document.querySelector('#days');
    channel.value = state.channel;
    search.oninput = () => { state.q = search.value; render(); };
    channel.onchange = () => { state.channel = channel.value; render(); };
    days.onchange = () => { state.days = days.value; render(); };
    document.querySelector('.clear').onclick = () => { state = initial(); search.value = channel.value = days.value = ''; render(); };
    document.querySelector('#widget').addEventListener('click', e => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.dataset.mode) state.mode = b.dataset.mode;
      if (b.dataset.stage) {
        const s = b.dataset.stage;
        state.stages = state.stages.includes(s) ? state.stages.filter(x => x !== s) : [...state.stages, s];
      }
      if ('all' in b.dataset) state.stages = [];
      option.click?.(b, state);
      render();
    });
    render();
  };
})();
