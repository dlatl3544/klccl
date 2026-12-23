/* KCCL 공통 스크립트: 읽기 화면의 보기 전환, 글자 크기, 찾기, 인용 복사, 각주 팝업 */
(function () {
  const $ = s => document.querySelector(s);
  const store = {
    get(k, d) { try { return localStorage.getItem(k) ?? d } catch (e) { return d } },
    set(k, v) { try { localStorage.setItem(k, v) } catch (e) {} }
  };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  // 화면 언어: 영문판(/en/) 쪽은 <html lang="en">
  const EN = document.documentElement.lang === 'en';
  const T = (ko, en) => EN ? en : ko;

  // 색 모드: 라이트 / 다크 / 리딩. 고른 적이 없으면 기기 설정(라이트 또는 다크)을 따른다
  function curTheme() {
    const t = store.get('theme', '');
    if (t) return t;
    return matchMedia && matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  function applyTheme(t) {
    document.documentElement.dataset.theme = t;
    document.querySelectorAll('[data-theme-set]').forEach(b => b.classList.toggle('on', b.dataset.themeSet === t));
    // 좁은 화면의 펼침 칸에 보이는 '지금 색 모드' 이름도 맞춘다
    const on = document.querySelector('.pick-theme [data-theme-set].on'), cur = document.querySelector('.pick-theme .pick-cur');
    if (on && cur) cur.textContent = on.textContent;
  }
  applyTheme(curTheme());
  document.querySelectorAll('[data-theme-set]').forEach(b => b.onclick = () => { store.set('theme', b.dataset.themeSet); applyTheme(b.dataset.themeSet) });

  // 좁은 화면의 펼침 선택 칸(색 모드, 언어): 지금 값 단추를 누르면 아래로 펼치고, 고르거나 바깥을 누르면 닫는다
  const picks = [...document.querySelectorAll('.pick')];
  function closePicks(except) {
    picks.forEach(p => { if (p !== except) { p.classList.remove('open'); const c = p.querySelector('.pick-cur'); if (c) c.setAttribute('aria-expanded', 'false') } });
  }
  picks.forEach(p => {
    const cur = p.querySelector('.pick-cur');
    if (!cur) return;
    cur.addEventListener('click', ev => {
      ev.stopPropagation();
      const open = !p.classList.contains('open');
      closePicks(p); p.classList.toggle('open', open); cur.setAttribute('aria-expanded', String(open));
      if (open) { const first = p.querySelector('.seg .btn.on') || p.querySelector('.seg .btn'); if (first) first.focus() }
    });
    p.querySelectorAll('.seg .btn').forEach(b => b.addEventListener('click', () => closePicks()));
  });
  document.addEventListener('click', ev => { if (!ev.target.closest('.pick')) closePicks() });
  document.addEventListener('keydown', ev => {
    if (ev.key !== 'Escape') return;
    const p = picks.find(x => x.classList.contains('open'));
    if (p) { closePicks(); const c = p.querySelector('.pick-cur'); if (c) c.focus() }
  });
  // 화면이 넓어지면 펼친 칸을 닫아 둔다
  if (window.matchMedia) { const mq = matchMedia('(max-width: 1400px)'); (mq.addEventListener ? mq.addEventListener('change', () => closePicks()) : mq.addListener(() => closePicks())) }

  // SHOP: 갈래 거르기(전체·번역서·연구서 등)
  const prods = $('#prods');
  document.querySelectorAll('.shop-filter .chip').forEach(c => c.onclick = () => {
    document.querySelectorAll('.shop-filter .chip').forEach(x => x.classList.toggle('on', x === c));
    if (prods) prods.querySelectorAll('.prod').forEach(p => p.hidden = !!c.dataset.kind && p.dataset.kind !== c.dataset.kind);
  });

  // 모바일 서가 열기
  const menu = $('#menuBtn');
  // 좁은 화면의 목차 서랍: 열고 닫기(어두운 바탕을 누르거나 '닫기' 단추로도 닫힘)
  const shelfEl = $('#shelf');
  let shade = null;
  function setDrawer(open) {
    if (!shelfEl) return;
    if (!shade) {
      shade = document.createElement('div'); shade.className = 'toc-shade'; document.body.appendChild(shade);
      shade.onclick = () => setDrawer(false);
      const c = document.createElement('button'); c.className = 'btn toc-close'; c.type = 'button';
      c.textContent = document.documentElement.lang === 'en' ? 'Close' : '닫기';
      c.onclick = () => setDrawer(false); shelfEl.prepend(c);
    }
    shelfEl.classList.toggle('open', open); shade.classList.toggle('on', open);
  }
  window.klcclDrawer = setDrawer;
  if (menu) menu.onclick = () => setDrawer(!shelfEl.classList.contains('open'));

  // 읽기 화면의 '목차 보기' 단추: 화면 폭과 관계없이 목차를 왼쪽 팝업(서랍)으로 연다. 본문은 움직이지 않는다
  const toc = $('#tocBtn');
  if (toc && shelfEl) toc.onclick = () => setDrawer(!shelfEl.classList.contains('open'));


  // 서가: 갈래·시대·원어·저자 거르기
  const works = $('#works');
  if (works) {
    const sel = {};
    function runFilter() {
      let n = 0, k = 0, v = 0;
      works.querySelectorAll('.wk').forEach(c => {
        // 성경 권은 한 책이 여러 권을 다룰 수 있어 빈칸으로 나눈 목록 안에 있는지 본다
        const ok = Object.entries(sel).every(([k, v]) => !v || (k === 'bible' ? (c.dataset.bible || '').split(' ').includes(v) : c.dataset[k] === v));
        // v: 보이는 카드의 원문 권수 합(data-v), n: 공개 PDF 파일 수 합(data-n), k: 보이는 카드 수
        c.hidden = !ok; if (ok) { k++; n += +(c.dataset.n || 0); v += +(c.dataset.v || 1); }
      });
      $('#count').textContent = T(`${v}권 - ${n} PDF`, `${v} vols - ${n} PDFs`);
      $('#empty').hidden = k > 0;
    }
    document.querySelectorAll('.chips[data-filter]').forEach(g => g.addEventListener('click', ev => {
      const b = ev.target.closest('button'); if (!b) return;
      if (g.dataset.filter === 'bible') {
        // 구약·신약 두 줄이 한 선택을 나눠 쓴다. 고른 권을 다시 누르면 풀린다
        const off = b.classList.contains('on');
        document.querySelectorAll('.chips[data-filter="bible"] button').forEach(x => x.classList.toggle('on', !off && x === b));
        sel.bible = off ? '' : b.dataset.v; runFilter(); return;
      }
      g.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b));
      sel[g.dataset.filter] = b.dataset.v; runFilter();
    }));
    // '성경권별' 단추: 누르면 구약·신약 권 목록을 펼치고, 다시 누르면 감추며 권 선택도 푼다
    const bt = $('#bibleToggle');
    if (bt) bt.onclick = () => {
      const open = bt.getAttribute('aria-expanded') !== 'true';
      bt.setAttribute('aria-expanded', open);   // 색은 '전체' 단추처럼 늘 금색으로 둔다
      document.querySelectorAll('.filters .bb').forEach(x => x.hidden = !open);
      if (!open) {
        document.querySelectorAll('.chips[data-filter="bible"] button').forEach(x => x.classList.remove('on'));
        sel.bible = ''; runFilter();
      }
    };
    runFilter();
  }

  // 찾기: 제목·구절 색인에서 고르고, "욥 16:2" 같은 구절은 성경 장으로 바로 보낸다
  const sq = $('#sq');
  if (sq && window.KLCCL_SEARCH) {
    const root = document.body.dataset.root || '';
    const box = $('#sr');
    function go() {
      const q = sq.value.trim();
      if (!q) { box.innerHTML = ''; return }
      let html = '';
      // 책 이름 + 장(:절). 영문판은 'Job 16:2', '1 Samuel 3', 'psalms 23' 같은 영어 이름도 받는다
      const m = q.match(/^([가-힣A-Za-z0-9 ]+?)\.?\s*(\d+)(?::(\d+))?$/);
      const B = window.KLCCL_BOOKS || {};
      const bk = m && (B[m[1]] || B[m[1].toLowerCase()] || B[m[1].toLowerCase().replace(/\s+/g, '')]);
      if (bk) {
        const u = `${root}bible/${bk}/${m[2]}.html${m[3] ? '#v' + m[3] : ''}`;
        html += `<a class="res" href="${u}"><b>${esc(q)}</b><span>${T('성경 본문으로 가기 (개역한글판)', 'Go to the Bible text (Korean Revised Version)')}</span></a>`;
      }
      const ws = q.toLowerCase().split(/\s+/);
      const all = window.KLCCL_SEARCH.filter(x => ws.every(w => (x.t + ' ' + x.s + ' ' + (x.x || '')).toLowerCase().includes(w)));
      // 제목·구절에서 찾은 것은 몇 개만 먼저 보이고, 아래에 본문에서 찾은 글이 이어진다
      const lim = box.dataset.all ? 50 : (innerWidth < 700 ? 3 : 6), hit = all.slice(0, lim);
      html += hit.map(x => `<a class="res" href="${root}${x.u}"><b>${esc(x.t)}</b><span>${esc(x.s)}</span></a>`).join('');
      if (all.length > lim) html += `<p><button type="button" class="btn" id="srAll">${T(`제목에서 찾은 것 모두 보기 (${Math.min(all.length, 50)})`, `Show all title matches (${Math.min(all.length, 50)})`)}</button></p>`;
      box.innerHTML = html ? `<h2 class="ft-h">${T('제목·구절', 'Titles & references')}</h2>` + html : '';
      const allBtn = $('#srAll'); if (allBtn) allBtn.onclick = () => { box.dataset.all = '1'; go() };
    }
    sq.addEventListener('input', () => { delete box.dataset.all; go(); ft(); });
    sq.addEventListener('keydown', ev => { if (ev.key === 'Enter') { const a = box.querySelector('a'); if (a) location.href = a.href } });

    // 본문 전체 찾기(Pagefind): 저자 묶음별 색인 여러 개를 합쳐 찾는다(tools/pagefind_build.py)
    const assets = document.body.dataset.assets || root;
    const fr = $('#fr'), frl = $('#frl'), frn = $('#frn'), frm = $('#frm'), sfa = $('#sfa');
    let pf = null, pfLoad = null, shown = [], page = 0, cur = '';
    const PER = 10;
    function loadPF() {
      if (pfLoad) return pfLoad;
      pfLoad = (async () => {
        const groups = await (await fetch(assets + 'pagefind/groups.json')).json();
        const base = new URL(assets, location.href).href;
        const m = await import(base + 'pagefind/' + groups[0] + '/pagefind.js');
        await m.options({ basePath: base + 'pagefind/' + groups[0] + '/', baseUrl: new URL(assets, location.href).pathname, excerptLength: 34 });
        for (const g of groups.slice(1)) await m.mergeIndex(base + 'pagefind/' + g + '/', { language: 'ko' });
        // 저자 거르기 목록
        const f = await m.filters();
        const au = Object.entries(f.author || {}).sort((a, b) => a[0].localeCompare(b[0], 'ko'));
        if (sfa && au.length) {
          sfa.innerHTML = `<option value="">${T('모든 저자', 'All authors')}</option>` + au.map(([k, n]) => `<option value="${esc(k)}">${esc(k)} (${n})</option>`).join('');
          sfa.hidden = false;
        }
        pf = m; return m;
      })().catch(e => { console.log('본문 찾기를 불러오지 못함', e); pfLoad = null; return null });
      return pfLoad;
    }
    // 찾은 글 하나: 제목, 저자·저작, 앞뒤 글(찾은 말은 <mark>). 누르면 그 글을 열고 찾은 말을 표시한다(?q=)
    function card(d, q) {
      const au = (d.filters.author || [])[0] || '', wk = (d.filters.work || [])[0] || '';
      let u = d.url + (d.url.includes('?') ? '&' : '?') + 'q=' + encodeURIComponent(q);
      if (EN && !/[?&]lang=en/.test(u)) u += '&lang=en';
      return `<a class="res ft" href="${esc(u)}"><b>${esc(d.meta.title || '')}</b><span>${esc([au, wk].filter((x, i, a) => x && a.indexOf(x) === i).join(' · '))}</span><p>${d.excerpt}</p></a>`;
    }
    async function more() {
      const q = cur, part = shown.slice(page * PER, (page + 1) * PER);
      page++;
      const ds = await Promise.all(part.map(r => r.data()));
      if (q !== cur) return;
      frl.insertAdjacentHTML('beforeend', ds.map(d => card(d, q)).join(''));
      frm.hidden = page * PER >= shown.length;
    }
    async function ft() {
      const q = sq.value.trim();
      cur = q;
      if (q.length < 2) { fr.hidden = true; frl.innerHTML = ''; return }
      const m = pf || await loadPF();
      if (!m || q !== cur) return;
      const filters = sfa && sfa.value ? { author: sfa.value } : {};
      const r = await m.debouncedSearch(q, { filters }, 250);
      if (r === null || q !== cur) return;
      shown = r.results; page = 0; frl.innerHTML = '';
      fr.hidden = false;
      frn.textContent = shown.length ? T(`${shown.length}편`, `${shown.length} results`) : '';
      if (!shown.length) { frl.innerHTML = `<p class="mini">${T('본문에서 찾은 글이 없습니다.', 'Nothing found in the text.')}</p>`; frm.hidden = true; return }
      await more();
    }
    if (frm) frm.onclick = () => more();
    if (sfa) sfa.onchange = () => ft();
    sq.addEventListener('focus', () => loadPF(), { once: true });
    // 주소에 ?q= 가 있으면 그 말로 바로 찾는다(다른 쪽에서 찾기로 넘어올 때)
    const q0 = new URLSearchParams(location.search).get('q');
    if (q0) { sq.value = q0; go(); ft(); }
  }

  const reader = $('#reader');
  if (!reader) return;   // 읽기 화면이 아니면 여기서 끝

  let mode = store.get('mode', 'both'), fs = +store.get('fs', '17');
  function apply() {
    reader.className = 'reader mode-' + mode;
    document.querySelectorAll('[data-mode]').forEach(b => b.classList.toggle('on', b.dataset.mode === mode));
    document.documentElement.style.setProperty('--fs', fs + 'px');
  }
  apply();

  function toast(t) {
    const el = $('#toast'); el.textContent = t; el.classList.add('show');
    clearTimeout(toast._t); toast._t = setTimeout(() => el.classList.remove('show'), 1600);
  }
  async function copy(t, msg) {
    try { await navigator.clipboard.writeText(t); toast(msg) } catch (e) { toast(T('복사가 허용되지 않았습니다', 'Copying was not allowed')) }
  }

  // 이 설교 안에서 찾기
  function doSearch() {
    const q = $('#q').value.trim();
    reader.querySelectorAll('mark').forEach(m => m.replaceWith(m.textContent));
    reader.querySelectorAll('p,.verse div').forEach(p => p.normalize());
    if (!q) { $('#hits').textContent = ''; return }
    let n = 0;
    const re = new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi');
    reader.querySelectorAll('.row p, .verse div').forEach(p => {
      const w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT), nodes = [];
      while (w.nextNode()) nodes.push(w.currentNode);
      nodes.forEach(t => {
        if (!re.test(t.data)) return; re.lastIndex = 0;
        const span = document.createElement('span');
        span.innerHTML = esc(t.data).replace(re, m => { n++; return `<mark>${m}</mark>` });
        t.replaceWith(...span.childNodes);
      });
    });
    $('#hits').textContent = n ? T(`${n}곳`, `${n} found`) : T('찾는 말이 없습니다', 'Not found');
    const first = reader.querySelector('mark'); if (first) first.scrollIntoView({ block: 'center' });
  }
  $('#q').addEventListener('input', () => { clearTimeout(doSearch._t); doSearch._t = setTimeout(doSearch, 250) });
  // 사이트 찾기(본문 전체 찾기)의 결과에서 넘어오면(?q=말) 이 글 안에서 그 말을 표시하고 첫 곳으로 간다
  { const q0 = new URLSearchParams(location.search).get('q'); if (q0 && $('#q')) { $('#q').value = q0; setTimeout(doSearch, 50) } }

  const info = reader.dataset;   // data-cite-title, data-no, data-vol
  // ---------- 문단별 오류 제보 ----------
  // 문단 머리의 '제보' 단추 → 위치(저자·저작·편·쪽·문단 주소)와 고른 글이 채워진 양식.
  // 보내면 구글 시트(Apps Script 웹 앱, body의 data-report)에 한 줄로 쌓인다. 주소가 없으면 메일로 보낸다.
  // 한 사람(같은 브라우저)은 한 건을 보낸 뒤 1분 동안 다시 보낼 수 없다.
  const 제보간격 = 60 * 1000;
  // 단추를 누르는 순간 고른 글이 풀리는 브라우저가 있어, 문단에서 고른 글을 그때그때 기억해 둔다
  const 마지막고른 = { text: '', node: null };
  document.addEventListener('selectionchange', () => {
    const sel = window.getSelection && window.getSelection();
    const t = sel ? String(sel).trim() : '';
    if (t && sel.anchorNode && sel.anchorNode.parentElement && sel.anchorNode.parentElement.closest('section.row')) { 마지막고른.text = t; 마지막고른.node = sel.anchorNode }
  });
  function 제보남은초() {
    const t = +(store.get('reportAt') || 0);
    return Math.max(0, Math.ceil((t + 제보간격 - Date.now()) / 1000));
  }
  function 제보아이디() {
    let id = store.get('reportId');
    if (!id) { id = Math.random().toString(36).slice(2, 10) + Date.now().toString(36); store.set('reportId', id) }
    return id;
  }
  function openReport(btn) {
    const row = btn.closest('section.row');
    const ko = row && row.querySelector('.ko');
    const 쪽 = btn.dataset.reportP;
    // 문단에서 글을 골라 두었으면 '문제가 되는 곳'에 미리 넣는다(이 문단 안에서 고른 것만)
    const 고른 = 마지막고른.text && row && row.contains(마지막고른.node) ? 마지막고른.text.slice(0, 500) : '';
    const og = document.querySelector('meta[property="og:url"]');
    const 주소 = ((og && og.content) || location.href.split('#')[0].split('?')[0]) + '#p' + 쪽;
    const 위치 = `${info.author}, ${EN ? info.citeTitle : '「' + info.citeTitle + '」'} ${info.label || ''} · ${(info.citePre || '') + 쪽 + (info.citePost || '')}`;
    let dlg = $('#reportDlg');
    if (dlg) dlg.remove();
    const 종류 = EN ? ['Mistranslation', 'Omission', 'Awkward wording', 'Bible reference', 'Terminology', 'Typo', 'Other']
                   : ['오역', '빠진 문장', '어색한 표현', '성경 구절', '용어', '오탈자', '기타'];
    dlg = document.createElement('dialog');
    dlg.id = 'reportDlg'; dlg.className = 'rp-dlg';
    dlg.innerHTML = `<form method="dialog" class="rp-form">
      <div class="rp-head"><b>${T('이 문단의 오류 제보', 'Report an error in this passage')}</b><button type="button" class="rp-x" aria-label="${T('닫기', 'Close')}">×</button></div>
      <div class="rp-where"><span>${T('위치', 'Location')}</span> ${esc(위치)}</div>
      <label class="rp-l">${T('문제가 되는 곳', 'The problem text')}<small>${T('문단에서 글을 골라 두면 자동으로 채워집니다', 'Select text in the passage first to fill this in')}</small>
        <textarea name="quote" rows="2" maxlength="500">${esc(고른)}</textarea></label>
      <div class="rp-l">${T('종류', 'Type')}<div class="rp-kinds">${종류.map((k, i) => `<label><input type="radio" name="kind" value="${esc(k)}"${i === 0 ? ' checked' : ''}><span>${esc(k)}</span></label>`).join('')}</div></div>
      <label class="rp-l">${T('고친 문장 제안', 'Suggested wording')} <small>${T('선택', 'optional')}</small><textarea name="suggest" rows="2" maxlength="1000"></textarea></label>
      <label class="rp-l">${T('까닭', 'Reason')} <small>${T('선택 · 원문 근거나 어색한 까닭', 'optional · evidence from the original, or why it reads oddly')}</small><textarea name="reason" rows="2" maxlength="1500"></textarea></label>
      <label class="rp-l">${T('연락받을 이메일', 'Email for follow-up')} <small>${T('선택 · 반영 여부를 알려 드릴 때만 씁니다', 'optional · used only to tell you about the outcome')}</small><input name="email" type="email" maxlength="120" placeholder="name@example.com"></label>
      <input name="website" class="rp-hp" tabindex="-1" autocomplete="off" aria-hidden="true">
      <p class="rp-msg" role="status"></p>
      <div class="rp-btns"><button type="button" class="btn rp-cancel">${T('취소', 'Cancel')}</button><button type="submit" class="btn on rp-send">${T('보내기', 'Send')}</button></div>
    </form>`;
    document.body.appendChild(dlg);
    const f = dlg.querySelector('form'), msg = dlg.querySelector('.rp-msg'), send = dlg.querySelector('.rp-send');
    const close = () => { dlg.close(); dlg.remove() };
    dlg.querySelector('.rp-x').onclick = close; dlg.querySelector('.rp-cancel').onclick = close;
    dlg.addEventListener('click', ev => { if (ev.target === dlg) close() });   // 바깥(어두운 곳)을 누르면 닫힘
    // 1분 제한: 남은 시간을 보내기 단추에 보인다
    let tick = null;
    function 막기() {
      const n = 제보남은초();
      send.disabled = n > 0;
      send.textContent = n > 0 ? T(`${n}초 뒤에 보낼 수 있습니다`, `Wait ${n}s`) : T('보내기', 'Send');
      if (n > 0 && !tick) tick = setInterval(() => { 막기(); if (!제보남은초()) { clearInterval(tick); tick = null } }, 1000);
    }
    막기();
    f.addEventListener('submit', async ev => {
      ev.preventDefault();
      if (제보남은초() > 0) { 막기(); return }
      const v = Object.fromEntries(new FormData(f));
      if (v.website) { close(); return }   // 자동 입력 봇(숨긴 칸을 채움)
      if (!v.quote.trim() && !v.suggest.trim() && !v.reason.trim()) {
        msg.textContent = T('문제가 되는 곳이나 제안, 까닭 가운데 하나는 적어 주십시오.', 'Fill in at least the problem text, a suggestion, or a reason.');
        return;
      }
      const data = {
        author: info.author || '', work: info.citeTitle || '', unit: info.label || '', page: (info.citePre || '') + 쪽 + (info.citePost || ''),
        url: 주소, kind: v.kind, quote: v.quote.trim(), suggest: v.suggest.trim(), reason: v.reason.trim(), email: v.email.trim(),
        paragraph: ko ? ko.innerText.replace(/^한국어 번역\s*/, '').trim().slice(0, 3000) : '',
        lang: EN ? 'en' : 'ko', client: 제보아이디(), ua: navigator.userAgent.slice(0, 200)
      };
      const 받는곳 = document.body.dataset.report;
      send.disabled = true; msg.textContent = T('보내는 중…', 'Sending…');
      try {
        if (받는곳) {
          // Apps Script 웹 앱의 답(ok, wait, busy, error)을 읽는다. 보낸 글은 도착했는데 답만 읽지 못하는 경우가 있어,
          // 답을 읽지 못하면 다시 보내지 않고(두 번 쌓이지 않게) 받은 것으로 본다
          const opt = { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=utf-8' }, body: JSON.stringify(data) };
          let 답 = 'ok';
          try { 답 = (await (await fetch(받는곳, opt)).text()).trim() } catch (x) { 답 = 'ok' }
          if (답 === 'wait') { store.set('reportAt', String(Date.now())); 막기(); msg.textContent = T('조금 전에 보내신 제보가 있습니다. 1분 뒤에 다시 보내 주십시오.', 'You sent a report a moment ago. Try again in a minute.'); return }
          if (답 === 'busy') { msg.textContent = T('지금 제보가 몰려 받지 못했습니다. 잠시 뒤 다시 보내 주십시오.', 'Too many reports right now. Try again shortly.'); send.disabled = false; return }
          if (답 !== 'ok') throw new Error(답);
        } else {
          // 받는 곳이 아직 없으면 메일 앱으로(내용을 채워서)
          const 메일 = document.body.dataset.email || '';
          const 본문 = `${T('위치', 'Location')}: ${위치}\n${T('주소', 'Link')}: ${주소}\n${T('종류', 'Type')}: ${data.kind}\n${T('문제가 되는 곳', 'Problem text')}: ${data.quote}\n${T('제안', 'Suggestion')}: ${data.suggest}\n${T('까닭', 'Reason')}: ${data.reason}`;
          location.href = `mailto:${메일}?subject=${encodeURIComponent('[KLCCL 제보] ' + 위치)}&body=${encodeURIComponent(본문)}`;
        }
        store.set('reportAt', String(Date.now()));
        f.innerHTML = `<div class="rp-done"><b>${T('보냈습니다. 고맙습니다.', 'Sent. Thank you.')}</b><p>${T('확인한 뒤 번역에 반영하고, 고친 내용은 판 기록에 남깁니다.', 'We will review it, correct the translation, and record the change.')}</p><button type="button" class="btn">${T('닫기', 'Close')}</button></div>`;
        f.querySelector('button').onclick = close;
      } catch (err) {
        msg.textContent = T('보내지 못했습니다. 잠시 뒤 다시 해 보시거나 메일로 보내 주십시오.', 'Could not send. Try again later, or send it by email.');
        send.disabled = false;
      }
    });
    dlg.showModal();
    const first = dlg.querySelector(고른 ? 'textarea[name="suggest"]' : 'textarea[name="quote"]'); if (first) first.focus();
  }

  // 미리보기처럼 스크립트가 다시 실행될 때 처리기가 겹치지 않게 앞의 것을 뗀다
  if (window.__kcclClick) document.removeEventListener('click', window.__kcclClick);
  window.__kcclClick = e => {
    const pop = $('#pop');
    const fn = e.target.closest('sup.fn');
    if (fn) {
      const li = document.getElementById('fn' + fn.dataset.n);
      pop.innerHTML = `<b style="color:var(--gold)">${T('각주', 'Note')} ${fn.dataset.n}</b><br>${li ? li.innerHTML : ''}`;
      const r = fn.getBoundingClientRect(); pop.style.display = 'block';
      pop.style.left = Math.max(8, Math.min(r.left, innerWidth - 360)) + 'px'; pop.style.top = (r.bottom + 8) + 'px';
      return;
    }
    pop.style.display = 'none';
    const c = e.target.closest('[data-cite]');
    if (c) {
      const label = info.label || `제${info.no}${info.unit}`, place = `${info.citePre || ('CO ' + info.vol + ':')}${c.dataset.cite}${info.citePost || ''}`;
      // 인용 표기 끝에 이 문단으로 바로 열리는 주소를 붙인다
      const og = document.querySelector('meta[property="og:url"]');
      let 주소 = (og && og.content) || location.href.split('#')[0];
      if (/[?&]lang=en(&|$)/.test(location.search) && 주소.indexOf('lang=en') < 0) 주소 += '?lang=en';
      주소 += '#p' + c.dataset.cite;
      copy(EN ? `${info.author}, ${info.citeTitle}, ${label}, ${place}. ${info.site} Korean edition (CC0). ${주소}`
              : `${info.author}, 「${info.citeTitle}」 ${label}, ${place}. ${info.site} 한국어판(CC0). ${주소}`, T('인용 표기와 문단 주소를 복사했습니다', 'Citation and link copied'));
    }
    const rp = e.target.closest('[data-report-p]');
    if (rp) openReport(rp);
    const m = e.target.closest('[data-mode]');
    if (m) { mode = m.dataset.mode; store.set('mode', mode); apply() }
    const f = e.target.closest('[data-fs]');
    if (f) { fs = Math.max(14, Math.min(24, fs + +f.dataset.fs)); store.set('fs', fs); apply() }
  };
  document.addEventListener('click', window.__kcclClick);
})();

// 전체화면 읽기(이북처럼): 메뉴를 감추고 본문만. 같은 창에서 다음 편으로 넘어가도 유지한다
(function () {
  const btn = document.getElementById('fsBtn');
  if (!btn) return;
  const root = document.documentElement;
  const exitBtn = document.getElementById('fsExit');
  const ss = { get(k) { try { return sessionStorage.getItem(k) } catch (e) { return null } },
               set(k, v) { try { v ? sessionStorage.setItem(k, v) : sessionStorage.removeItem(k) } catch (e) {} } };
  let usedApi = false;   // 브라우저 전체화면(주소창까지 감춤)을 우리가 켰는지
  function label(on) { btn.textContent = on ? btn.dataset.off : btn.dataset.on; btn.setAttribute('aria-pressed', on); btn.classList.toggle('on', on) }
  function enter(withApi) {
    root.classList.add('fs'); root.classList.remove('fs-ui'); ss.set('fs', '1'); label(true);
    if (withApi) {   // 아이폰 사파리처럼 지원하지 않는 곳에서는 화면 안의 메뉴만 감춘다
      const el = document.documentElement, req = el.requestFullscreen || el.webkitRequestFullscreen;
      if (req && !(document.fullscreenElement || document.webkitFullscreenElement)) {
        try { const r = req.call(el); usedApi = true; if (r && r.catch) r.catch(() => { usedApi = false }) } catch (e) {}
      }
    }
  }
  function leave() {
    root.classList.remove('fs', 'fs-ui'); ss.set('fs', ''); label(false);
    if (document.fullscreenElement || document.webkitFullscreenElement) {
      const ex = document.exitFullscreen || document.webkitExitFullscreen; if (ex) try { ex.call(document) } catch (e) {}
    }
    usedApi = false;
  }
  btn.addEventListener('click', () => root.classList.contains('fs') ? leave() : enter(true));
  exitBtn.addEventListener('click', leave);
  // Esc 등으로 브라우저 전체화면이 풀리면 읽기 모드도 함께 끝낸다
  ['fullscreenchange', 'webkitfullscreenchange'].forEach(ev => document.addEventListener(ev, () => {
    if (usedApi && !(document.fullscreenElement || document.webkitFullscreenElement)) leave();
  }));
  // 앞 쪽에서 전체화면이었으면 이어서 메뉴를 감춘 채로 연다(브라우저 전체화면은 누를 때만 다시 켤 수 있다)
  if (ss.get('fs') === '1') enter(false);
  // 본문을 누르면 도구줄을 보였다 감춘다. 링크, 단추, 각주, 글 고르기는 건드리지 않는다
  const reader = document.getElementById('reader');
  if (reader) reader.addEventListener('click', ev => {
    if (!root.classList.contains('fs')) return;
    if (ev.target.closest('a, button, input, select, sup, .fn, [data-note], .pop')) return;
    const sel = window.getSelection && String(window.getSelection()); if (sel) return;
    root.classList.toggle('fs-ui');
  });
  // 키보드: F 전체화면 켜고 끄기, 전체화면에서 ← → 로 이전·다음 편
  document.addEventListener('keydown', ev => {
    if (ev.target.closest && ev.target.closest('input, textarea, select') || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    if (ev.key === 'f' || ev.key === 'F') { root.classList.contains('fs') ? leave() : enter(true); ev.preventDefault() }
    else if (root.classList.contains('fs') && (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight')) {
      const a = ev.key === 'ArrowRight' ? document.querySelector('.pager a.next') : document.querySelector('.pager a:not(.next)');
      if (a) location.href = a.href;
    }
  });
})();

// 방문자 수(GoatCounter): 바닥글에 오늘과 전체를 보인다. 자리는 늘 보이고, 불러오지 못한 숫자는 '-'로 둔다
(function () {
  const box = document.querySelectorAll('.foot .visits');
  if (!box.length) return;
  box.forEach(b => b.hidden = false);
  if (!window.fetch) return;
  const base = 'https://klccl.goatcounter.com/counter/TOTAL.json';
  // 오늘은 한국 시각 기준 날짜(yyyy-mm-dd)로 묻는다
  const kst = new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
  // 기록이 아직 없으면 GoatCounter가 404를 돌려주므로 0으로 본다. 두 숫자는 따로 불러 하나가 실패해도 다른 하나는 보인다
  const get = (u, key) => fetch(u).then(r => r.status === 404 ? { count: '0' } : r.ok ? r.json() : Promise.reject(r.status))
    .then(j => box.forEach(b => b.querySelector(`[data-v="${key}"]`).textContent = j.count))
    .catch(err => console.warn('[KLCCL] 방문자 수를 불러오지 못했습니다:', key, err));
  get(base + '?start=' + kst, 'today');
  get(base, 'total');
})();

// 소개 팝업: 한국어 홈에만 있는 틀(#introTpl)을 띄운다. '오늘 하루 보지 않기'는 한국 시각 날짜로 기억한다
(function () {
  const tpl = document.getElementById('introTpl');
  if (!tpl) return;
  const kst = () => new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
  let hide = '';
  try { hide = localStorage.getItem('introHide') || '' } catch (e) {}
  if (hide === kst()) return;
  const shade = tpl.content.firstElementChild.cloneNode(true);
  const before = document.activeElement;
  function close(today) {
    if (today) { try { localStorage.setItem('introHide', kst()) } catch (e) {} }
    shade.remove(); document.documentElement.classList.remove('intro-open');
    document.removeEventListener('keydown', onKey);
    if (before && before.focus) before.focus();
  }
  function onKey(ev) {
    if (ev.key === 'Escape') { close(false); return }
    // 탭 키로 초점이 팝업 밖으로 나가지 않게 한다
    if (ev.key === 'Tab') {
      const f = shade.querySelectorAll('a[href], button');
      const first = f[0], last = f[f.length - 1];
      if (ev.shiftKey && document.activeElement === first) { last.focus(); ev.preventDefault() }
      else if (!ev.shiftKey && document.activeElement === last) { first.focus(); ev.preventDefault() }
    }
  }
  shade.addEventListener('click', ev => {
    const b = ev.target.closest('[data-intro]');
    if (b) close(b.dataset.intro === 'today');
    else if (ev.target === shade) close(false);   // 어두운 바탕을 누르면 닫힘
  });
  document.addEventListener('keydown', onKey);
  document.body.appendChild(shade);
  document.documentElement.classList.add('intro-open');
  shade.querySelector('.intro-close').focus({ preventScroll: true });
})();

// 소리로 듣기: 사이트에 음성을 넣지 않고, 휴대폰·브라우저에 있는 음성 엔진(Web Speech API)을 불러 한국어 번역만 읽는다
(function () {
  const btn = document.getElementById('ttsBtn');
  const reader = document.getElementById('reader');
  if (!btn || !reader) return;
  const EN = document.documentElement.lang === 'en';
  const T = (ko, en) => EN ? en : ko;
  const store = {
    get(k, d) { try { return localStorage.getItem(k) ?? d } catch (e) { return d } },
    set(k, v) { try { localStorage.setItem(k, v) } catch (e) {} }
  };
  const synth = window.speechSynthesis;
  function toast(t) {
    const el = document.getElementById('toast'); if (!el) return;
    el.textContent = t; el.classList.add('show');
    clearTimeout(toast._t); toast._t = setTimeout(() => el.classList.remove('show'), 2200);
  }
  // 음성 합성을 지원하지 않는 브라우저에서는 단추를 감춘다
  if (!synth || typeof SpeechSynthesisUtterance === 'undefined') { btn.hidden = true; return }

  // 기기의 한국어 음성 고르기(목록은 늦게 채워지는 브라우저가 있어 바뀔 때마다 다시 고른다)
  let voice = null, koVoices = [];
  // 음성 품질 점수: 신경망(Edge의 Online (Natural)) > 프리미엄 > 향상됨 > 구글 온라인 > 그 밖
  function score(v) {
    const n = v.name || '';
    let s = 0;
    if (/natural|neural/i.test(n)) s += 50;
    if (/online/i.test(n)) s += 10;
    if (/premium|프리미엄/i.test(n)) s += 40;
    if (/enhanced|향상/i.test(n)) s += 30;
    if (/google/i.test(n)) s += 20;
    if (/siri/i.test(n)) s += 15;
    if (/ko-KR/i.test(v.lang)) s += 2;
    if (/sunhi|yuna|유나/i.test(n)) s += 1;   // 같은 등급이면 각 회사의 대표 한국어 음성을 먼저
    if (/compact|eloquence|espeak/i.test(n)) s -= 20;   // 품질이 낮은 음성
    return s;
  }
  function pickVoice() {
    koVoices = synth.getVoices().filter(v => /^ko(-|_|$)/i.test(v.lang))
      .sort((a, b) => score(b) - score(a) || a.name.localeCompare(b.name));
    const saved = store.get('ttsVoice', '');
    voice = koVoices.find(v => v.name === saved) || koVoices[0] || null;
    if (typeof fillVoices === 'function') fillVoices();
  }

  // 읽을 덩이: 제목, 본문 상자(한국어), 한국어 번역 문단. 원문 칸, 각주 목록, 각주 번호는 읽지 않는다
  function blocks() {
    return [...reader.querySelectorAll('.head .no, .head .sub, .verse .ko, .row .ko p')]
      .filter(el => el.textContent.trim());
  }
  function textOf(el) {
    const c = el.cloneNode(true);
    c.querySelectorAll('sup, .lbl, .lang, button').forEach(x => x.remove());
    return c.textContent
      .replace(/[◇⟦⟧]/g, ' ')
      .replace(/([가-힣]\s?)(\d+):(\d+)/g, '$1$2장 $3절')      // 성경 장절: "요한복음 3:16" → "요한복음 3장 16절"
      .replace(/\s+/g, ' ').trim();
  }
  // 긴 문단은 문장으로 나눈다(크롬은 한 번에 긴 글을 넘기면 중간에 끊기는 일이 있다)
  function sentences(t) {
    const out = [];
    (t.match(/[^.!?。…]+[.!?。…]+["'”’」』)]*\s*|[^.!?。…]+$/g) || [t]).forEach(s => {
      s = s.trim(); if (!s) return;
      while (s.length > 220) {   // 마침표 없이 아주 긴 문장은 쉼표나 빈칸에서 자른다
        let cut = Math.max(s.lastIndexOf(',', 220), s.lastIndexOf(' ', 220));
        if (cut < 80) cut = 220;
        out.push(s.slice(0, cut + 1).trim()); s = s.slice(cut + 1).trim();
      }
      if (s) out.push(s);
    });
    return out;
  }

  // 재생 막대(화면 아래)
  const bar = document.createElement('div');
  bar.className = 'tts-bar'; bar.hidden = true;
  bar.setAttribute('role', 'region'); bar.setAttribute('aria-label', T('소리로 듣기', 'Listen'));
  const rates = [0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2];
  bar.innerHTML =
    `<button class="btn" type="button" data-tts="prev" title="${T('앞 문단', 'Previous paragraph')}">${T('이전', 'Prev')}</button>` +
    `<button class="btn on" type="button" data-tts="play">${T('일시정지', 'Pause')}</button>` +
    `<button class="btn" type="button" data-tts="next" title="${T('다음 문단', 'Next paragraph')}">${T('다음', 'Next')}</button>` +
    `<select class="btn" data-tts="rate" aria-label="${T('읽는 속도', 'Speed')}">` +
    rates.map(r => `<option value="${r}">${r}×</option>`).join('') + `</select>` +
    `<select class="btn tts-voice" data-tts="voice" aria-label="${T('음성', 'Voice')}"></select>` +
    `<button class="btn" type="button" data-tts="help" title="${T('더 자연스러운 음성 쓰는 법', 'How to get a more natural voice')}" aria-expanded="false">?</button>` +
    `<button class="btn" type="button" data-tts="stop">${T('끝', 'Stop')}</button>`;
  document.body.appendChild(bar);
  const help = document.createElement('div');
  help.className = 'tts-help'; help.hidden = true;
  help.innerHTML = EN
    ? `<b>For a more natural voice</b><ul>
<li><b>PC:</b> open KLCCL in Microsoft Edge and pick a voice marked “Online (Natural)” (e.g. SunHi, InJoon). Needs an internet connection.</li>
<li><b>iPhone / iPad:</b> Settings › Accessibility › Read &amp; Speak (Spoken Content) › Voices › Korean, download “Yuna (Enhanced)” or a Premium voice, then reload this page.</li>
<li><b>Android:</b> Settings › Text-to-speech, choose Google (or Samsung) TTS and install its Korean voice data, preferably the high-quality voice.</li></ul>
<p>The voice comes from your device or browser; KLCCL does not send your text anywhere.</p>`
    : `<b>더 자연스러운 음성으로 들으려면</b><ul>
<li><b>PC:</b> 마이크로소프트 Edge로 KLCCL을 열고, 음성 칸에서 “Online (Natural)”이 붙은 음성(SunHi, InJoon 등)을 고르십시오. 인터넷 연결이 필요합니다.</li>
<li><b>아이폰·아이패드:</b> 설정 › 손쉬운 사용 › 읽기 및 말하기(음성 콘텐츠) › 음성 › 한국어에서 “유나(향상됨)”이나 프리미엄 음성을 내려받은 뒤 이 쪽을 새로 고치십시오.</li>
<li><b>안드로이드:</b> 설정 › 텍스트 음성 변환(TTS)에서 Google(또는 삼성) TTS를 고르고 한국어 음성 데이터를 설치하십시오. 고품질 음성을 고르면 더 좋습니다.</li></ul>
<p>음성은 쓰시는 기기와 브라우저가 냅니다. KLCCL은 본문을 다른 곳으로 보내지 않습니다.</p>`;
  bar.prepend(help);   // 도움말은 재생 막대 안, 단추들 위에 펼친다
  const voiceSel = bar.querySelector('[data-tts="voice"]');
  // 음성 칸 채우기: 한국어 음성이 둘 이상일 때만 보인다
  function short(n) {
    return n.replace(/^Microsoft\s+/i, '').replace(/\s*-\s*Korean.*$/i, '').replace(/\s*\(Korean.*\)$/i, '').trim();
  }
  var fillVoices = function () {
    voiceSel.innerHTML = koVoices.map(v => `<option value="${v.name.replace(/"/g, '&quot;')}">${short(v.name).replace(/</g, '&lt;')}${score(v) >= 30 ? T(' · 고음질', ' · HQ') : ''}</option>`).join('');
    voiceSel.hidden = koVoices.length < 2;
    if (voice) voiceSel.value = voice.name;
  };
  fillVoices();
  const playBtn = bar.querySelector('[data-tts="play"]'), rateSel = bar.querySelector('[data-tts="rate"]');
  pickVoice();
  if ('onvoiceschanged' in synth) synth.addEventListener('voiceschanged', pickVoice);
  else setTimeout(pickVoice, 500);
  let rate = +store.get('ttsRate', '1'); if (!rates.includes(rate)) rate = 1;
  rateSel.value = rate;

  // 상태: 읽는 덩이 번호(bi)와 그 안의 문장 번호(si). 일시정지는 pause/resume 대신 멈추고 그 문장부터 다시 읽는다(안드로이드 크롬에서 resume이 잘 안 됨)
  let list = [], bi = 0, si = 0, parts = [], playing = false, active = false, gen = 0, wake = null;

  async function keepAwake(on) {   // 읽는 동안 화면이 꺼지지 않게(지원하는 브라우저만)
    try {
      if (on && 'wakeLock' in navigator && !wake) { wake = await navigator.wakeLock.request('screen'); wake.addEventListener('release', () => { wake = null }) }
      if (!on && wake) { await wake.release(); wake = null }
    } catch (e) { wake = null }
  }
  function mark(el) {
    reader.querySelectorAll('.tts-now').forEach(x => x.classList.remove('tts-now'));
    if (!el) return;
    el.classList.add('tts-now');
    const r = el.getBoundingClientRect();
    if (r.top < 90 || r.bottom > innerHeight - 90) el.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }
  function label() {
    playBtn.textContent = playing ? T('일시정지', 'Pause') : T('이어 듣기', 'Resume');
    playBtn.classList.toggle('on', playing);
    btn.classList.toggle('on', active); btn.setAttribute('aria-pressed', active);
    btn.textContent = active ? T('듣는 중', 'Listening') : T('소리로 듣기', 'Listen');
    bar.hidden = !active;
    document.documentElement.classList.toggle('tts-on', active);
  }
  function speak() {
    const my = ++gen;
    synth.cancel();
    while (bi < list.length && !(parts = sentences(textOf(list[bi]))).length) { bi++; si = 0 }
    if (bi >= list.length) { stop(); toast(T('이 글을 끝까지 읽었습니다', 'Finished reading this text')); return }
    if (si >= parts.length) si = 0;
    mark(list[bi]);
    const u = new SpeechSynthesisUtterance(parts[si]);
    u.lang = 'ko-KR'; if (voice) u.voice = voice;
    u.rate = rate;
    u.onend = () => {
      if (my !== gen || !playing) return;
      si++; if (si >= parts.length) { bi++; si = 0 }
      speak();
    };
    u.onerror = ev => {
      if (my !== gen || ev.error === 'interrupted' || ev.error === 'canceled') return;
      playing = false; label();
      toast(T('이 기기에서 음성을 낼 수 없습니다. 기기 설정에서 한국어 음성(TTS)을 확인해 주세요', 'This device could not speak. Please check its Korean text-to-speech voice'));
    };
    // 크롬은 cancel 바로 뒤의 speak를 놓치는 일이 있어 한 틱 늦춘다
    setTimeout(() => { if (my === gen && playing) synth.speak(u) }, 30);
  }
  // 처음 시작할 때는 화면에 보이는 첫 문단부터 읽는다
  function firstVisible() {
    const i = list.findIndex(el => { const r = el.getBoundingClientRect(); return r.height && r.bottom > 80 });
    return Math.max(0, i);
  }
  function start(at) {
    // 원문만 보기였다면 한국어가 보이도록 대역 보기로 바꾼다
    if (reader.classList.contains('mode-fr')) { const b = document.querySelector('[data-mode="both"]'); if (b) b.click() }
    list = blocks();
    if (!list.length) { toast(T('읽을 한국어 본문이 없습니다', 'No Korean text to read')); return }
    bi = at ?? firstVisible(); si = 0;
    active = true; playing = true; label(); keepAwake(true);
    if (!voice && synth.getVoices().length) toast(T('한국어 음성이 없어 기본 음성으로 읽습니다', 'No Korean voice found; using the default voice'));
    speak();
  }
  function pause() { playing = false; gen++; synth.cancel(); label(); keepAwake(false) }
  function resume() { playing = true; label(); keepAwake(true); speak() }
  function stop() { playing = false; active = false; gen++; synth.cancel(); mark(null); help.hidden = true; label(); keepAwake(false) }

  btn.addEventListener('click', () => { active ? stop() : start() });
  bar.addEventListener('click', e => {
    const b = e.target.closest('button[data-tts]'); if (!b) return;
    const a = b.dataset.tts;
    if (a === 'play') playing ? pause() : resume();
    else if (a === 'stop') stop();
    else if (a === 'help') { help.hidden = !help.hidden; b.setAttribute('aria-expanded', !help.hidden); b.classList.toggle('on', !help.hidden) }
    else if (a === 'prev' || a === 'next') {
      // 앞 문단: 문단 중간이면 그 문단 처음으로, 처음이면 앞 문단으로
      if (a === 'prev') bi = si > 0 ? bi : Math.max(0, bi - 1); else bi = Math.min(list.length - 1, bi + 1);
      si = 0; playing = true; label(); keepAwake(true); speak();
    }
  });
  voiceSel.addEventListener('change', () => {
    voice = koVoices.find(v => v.name === voiceSel.value) || voice;
    if (voice) store.set('ttsVoice', voice.name);
    if (playing) speak();   // 지금 문장부터 새 음성으로 다시 읽는다
  });
  rateSel.addEventListener('change', () => {
    rate = +rateSel.value; store.set('ttsRate', rate);
    if (playing) speak();   // 지금 문장부터 새 속도로 다시 읽는다
  });
  // 듣는 동안 한국어 문단을 누르면 그 문단부터 읽는다(각주 번호, 단추, 링크는 제외)
  reader.addEventListener('click', e => {
    if (!active || e.target.closest('sup, button, a, mark')) return;
    if (window.getSelection && String(window.getSelection()).length) return;
    const el = e.target.closest('.head .no, .head .sub, .verse .ko, .row .ko p'); if (!el) return;
    const i = list.indexOf(el); if (i < 0) return;
    bi = i; si = 0; playing = true; label(); keepAwake(true); speak();
  });
  // 다른 쪽으로 가거나 창을 닫으면 멈춘다. 화면이 다시 보이면 화면 켜짐 유지를 다시 건다
  addEventListener('pagehide', () => { gen++; synth.cancel() });
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && playing) keepAwake(true) });
  // 키보드: Esc로 끝내기
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && active) stop() });
  synth.cancel();   // 앞 쪽에서 남은 읽기가 있으면 지운다
})();

// 공유: [data-share] 단추를 누르면 공유 창을 연다. 제목·설명·주소는 이 쪽의 og 정보에서 가져온다
// 카카오톡은 site.json 에 kakao_js_key 가 있으면 카카오 SDK(스크랩 공유)로, 없으면 기기 공유 창이나 링크 복사로 보낸다
(function () {
  const btns = document.querySelectorAll('[data-share]');
  if (!btns.length) return;
  const EN = document.documentElement.lang === 'en';
  const T = (ko, en) => EN ? en : ko;
  const meta = p => (document.querySelector(`meta[property="${p}"]`) || {}).content || '';
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const 모바일 = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
  const 카카오키 = document.body.dataset.kakao || '';

  function 정보() {
    let url = meta('og:url') || location.href.split('#')[0];
    // 본문 쪽을 영어 화면으로 보고 있으면 받는 사람도 영어 화면으로 열리게
    if (/[?&]lang=en(&|$)/.test(location.search) && url.indexOf('lang=en') < 0) url += (url.indexOf('?') < 0 ? '?' : '&') + 'lang=en';
    const title = (meta('og:title') || document.title).replace(/ · KLCCL .*$/, '');
    return { url, title, text: meta('og:description') };
  }
  function toast(t) {
    const el = document.getElementById('toast'); if (!el) return;
    el.textContent = t; el.classList.add('show');
    clearTimeout(toast._t); toast._t = setTimeout(() => el.classList.remove('show'), 2400);
  }
  async function 복사(t) {
    try { await navigator.clipboard.writeText(t); return true } catch (e) {}
    try {   // 오래된 브라우저
      const ta = document.createElement('textarea'); ta.value = t; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select(); const ok = document.execCommand('copy'); ta.remove(); return ok;
    } catch (e) { return false }
  }
  async function 기기공유(i) {
    try { await navigator.share({ title: i.title, text: i.title, url: i.url }); return true }
    catch (e) { return e && e.name === 'AbortError' }   // 사용자가 닫은 것은 성공으로 본다
  }
  let sdk = null;
  function 카카오준비() {
    if (window.Kakao) return Promise.resolve(window.Kakao);
    if (sdk) return sdk;
    sdk = new Promise((ok, no) => {
      const s = document.createElement('script');
      s.src = 'https://t1.kakaocdn.net/kakao_js_sdk/2.8.2/kakao.min.js';
      s.integrity = 'sha384-zt/G7/KfaRQ9dT/QIkS0ujMtzouJqzuSJcXVQu50x0rl/+mD1dc70AeOejVbMD9E';
      s.crossOrigin = 'anonymous';
      s.onload = () => window.Kakao ? ok(window.Kakao) : no();
      s.onerror = () => { sdk = null; no() };
      document.head.appendChild(s);
    });
    return sdk;
  }
  async function 카카오톡(i) {
    if (카카오키) {
      try {
        const K = await 카카오준비();
        if (!K.isInitialized()) K.init(카카오키);
        K.Share.sendScrap({ requestUrl: i.url });
        return;
      } catch (e) { /* SDK를 못 쓰면 아래 방법으로 */ }
    }
    if (모바일 && navigator.share && await 기기공유(i)) return;
    if (await 복사(i.url)) toast(T('링크를 복사했습니다. 카카오톡 대화창에 붙여 넣으세요', 'Link copied. Paste it into a KakaoTalk chat'));
    else toast(T('복사가 허용되지 않았습니다', 'Copying was not allowed'));
  }

  // 아이콘: 카카오톡·네이버·밴드·페이스북·X는 각 회사가 공식 배포한 그림(assets/share/), 나머지는 선 그림
  const 그림폴더 = (document.body.dataset.assets || '') + 'assets/share/';
  const 아이콘 = {
    copy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/></svg>',
    mail: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/></svg>',
    sms: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a8 8 0 0 1-11.8 7L4 20l1.1-4.6A8 8 0 1 1 21 12z"/></svg>',
    more: '<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg>'
  };
  function 항목들(i) {
    const u = encodeURIComponent(i.url), t = encodeURIComponent(i.title);
    const 목록 = [
      { k: 'kakao', 이름: T('카카오톡', 'KakaoTalk'), 통그림: 'kakaotalk.svg', 할일: () => 카카오톡(i) },
      { k: 'naver', 이름: T('네이버', 'Naver'), 색: '#03C75A', 속그림: 'naver-white.svg', 속폭: 38,
        주소: `https://share.naver.com/web/shareView?url=${u}&title=${t}` },
      { k: 'band', 이름: T('밴드', 'BAND'), 통그림: 'band.png',
        주소: `https://band.us/plugin/share?body=${encodeURIComponent(i.title + '\n' + i.url)}&route=${encodeURIComponent(location.host)}` },
      { k: 'facebook', 이름: T('페이스북', 'Facebook'), 통그림: 'facebook.png',
        주소: `https://www.facebook.com/sharer/sharer.php?u=${u}` },
      { k: 'x', 이름: 'X', 색: '#000', 속그림: 'x-white.png', 속폭: 20,
        주소: `https://twitter.com/intent/tweet?text=${t}&url=${u}` },
      { k: 'mail', 이름: T('이메일', 'Email'), 색: 'var(--box)', 글색: 'var(--ink)', svg: 아이콘.mail,
        주소: `mailto:?subject=${t}&body=${encodeURIComponent((i.text ? i.text + '\n\n' : '') + i.url)}`, 같은창: true }
    ];
    if (모바일) 목록.push({ k: 'sms', 이름: T('문자', 'Text'), 색: 'var(--box)', 글색: 'var(--ink)', svg: 아이콘.sms,
      주소: `sms:${/iPhone|iPad|iPod/i.test(navigator.userAgent) ? '&' : '?'}body=${encodeURIComponent(i.title + ' ' + i.url)}`, 같은창: true });
    목록.push({ k: 'copy', 이름: T('링크 복사', 'Copy link'), 색: 'var(--gold)', 글색: 'var(--on-gold)', svg: 아이콘.copy,
      할일: async () => toast(await 복사(i.url) ? T('링크를 복사했습니다', 'Link copied') : T('복사가 허용되지 않았습니다', 'Copying was not allowed')) });
    if (navigator.share) 목록.push({ k: 'more', 이름: T('더보기', 'More'), 색: 'var(--box)', 글색: 'var(--ink)', svg: 아이콘.more, 할일: () => 기기공유(i) });
    return 목록;
  }

  let 창 = null, 앞초점 = null;
  function 닫기() {
    if (!창) return;
    창.remove(); 창 = null; document.removeEventListener('keydown', 키);
    if (앞초점) 앞초점.focus();
  }
  function 키(ev) {
    if (ev.key === 'Escape') { 닫기(); return }
    if (ev.key !== 'Tab' || !창) return;   // 창 안에서만 초점이 돌게
    const f = [...창.querySelectorAll('a, button, input')];
    const 처음 = f[0], 끝 = f[f.length - 1];
    if (ev.shiftKey && document.activeElement === 처음) { 끝.focus(); ev.preventDefault() }
    else if (!ev.shiftKey && document.activeElement === 끝) { 처음.focus(); ev.preventDefault() }
  }
  function 열기(ev, 덧) {
    const i = Object.assign(정보(), 덧 || {});
    앞초점 = ev.currentTarget && ev.currentTarget !== document ? ev.currentTarget : ev.target;
    const 목록 = 항목들(i);
    창 = document.createElement('div');
    창.className = 'share-shade';
    창.innerHTML = `<div class="share-box" role="dialog" aria-modal="true" aria-labelledby="shareTitle">
      <button class="share-close" type="button" aria-label="${T('닫기', 'Close')}">×</button>
      <h2 id="shareTitle">${T('공유하기', 'Share')}</h2>
      <p class="share-what">${esc(i.title)}</p>
      <div class="share-grid">${목록.map((x, n) => {
        const 겉 = x.통그림
          ? `<img class="share-img" src="${그림폴더 + x.통그림}" alt="" width="46" height="46">`
          : `<span class="share-ic" style="background:${x.색};color:${x.글색 || '#fff'}" aria-hidden="true">${x.속그림 ? `<img src="${그림폴더 + x.속그림}" alt="" style="width:${x.속폭}px;height:auto">` : (x.svg || esc(x.표 || ''))}</span>`;
        const 그림 = 겉 + esc(x.이름);
        return x.주소
          ? `<a href="${esc(x.주소)}" data-n="${n}"${x.같은창 ? '' : ' target="_blank" rel="noopener"'}>${그림}</a>`
          : `<button type="button" data-n="${n}">${그림}</button>`;
      }).join('')}</div>
      <div class="share-link"><input type="text" readonly value="${esc(i.url)}" aria-label="${T('이 쪽 주소', 'Page address')}"><button class="btn" type="button" data-copy>${T('복사', 'Copy')}</button></div>
      ${카카오키 ? '' : `<p class="share-tip">${T('휴대폰에서는 카카오톡을 누르면 기기 공유 창이 열립니다. 컴퓨터에서는 링크가 복사되니 카카오톡 대화창에 붙여 넣으세요.', 'On a phone, KakaoTalk opens the share sheet. On a computer, the link is copied for you to paste into a chat.')}</p>`}
    </div>`;
    document.body.appendChild(창);
    창.addEventListener('click', async e => {
      if (e.target === 창 || e.target.closest('.share-close')) { 닫기(); return }
      if (e.target.closest('[data-copy]')) {
        toast(await 복사(i.url) ? T('링크를 복사했습니다', 'Link copied') : T('복사가 허용되지 않았습니다', 'Copying was not allowed'));
        return;
      }
      const el = e.target.closest('[data-n]'); if (!el) return;
      const x = 목록[+el.dataset.n];
      if (x.할일) { e.preventDefault(); await x.할일(); 닫기() }
      else if (!x.같은창) { e.preventDefault(); window.open(x.주소, '_blank', 'noopener,width=620,height=640'); 닫기() }
    });
    창.querySelector('input').addEventListener('focus', e => e.target.select());
    document.addEventListener('keydown', 키);
    창.querySelector('.share-grid a, .share-grid button').focus();
  }
  btns.forEach(b => b.addEventListener('click', e => 열기(e)));
  // 문단 머리의 '공유': 그 문단으로 바로 열리는 주소를 공유한다
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-pshare]'); if (!b) return;
    const i = 정보(), pg = b.closest('.pg');
    const 자리 = pg && pg.firstChild ? pg.firstChild.textContent.trim() : '';
    const [앞, 뒤] = i.url.split('?');
    열기({ currentTarget: b, target: b }, { url: 앞 + (뒤 ? '?' + 뒤 : '') + '#p' + b.dataset.pshare, title: i.title + (자리 ? ' (' + 자리 + ')' : '') });
  });
})();

// 휴대폰 앱(PWA)과 이어 읽기
// - 서비스 워커를 등록해 앱으로 설치할 수 있게 하고, 한 번 연 쪽은 인터넷 없이도 열리게 한다
// - 본문을 읽은 위치를 이 기기에만 저장해(가입·서버 없음) 첫 화면·도서 쪽에 '이어 읽기'를 띄운다
(function () {
  const EN = document.documentElement.lang === 'en';
  const T = (ko, en) => EN ? en : ko;
  const A = document.body.dataset.assets || '';
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const 읽기 = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d } catch (e) { return d } };
  const 쓰기 = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)) } catch (e) {} };
  function toast(t) {
    const el = document.getElementById('toast'); if (!el) return;
    el.textContent = t; el.classList.add('show');
    clearTimeout(toast._t); toast._t = setTimeout(() => el.classList.remove('show'), 2600);
  }

  // 1) 서비스 워커 등록(https 또는 내 컴퓨터에서 미리 볼 때만)
  if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost')) {
    addEventListener('load', () => navigator.serviceWorker.register(A + 'sw.js', { scope: A || './' }).catch(() => {}));
  }

  // 2) 앱으로 설치 단추: 이미 앱으로 열었으면 숨기고, 안드로이드는 바로 설치, 아이폰은 방법을 안내한다
  const 앱으로열림 = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  const 아이폰 = /iPhone|iPad|iPod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  let 설치요청 = null;
  function 단추보이기(on) { document.querySelectorAll('.app-install').forEach(el => el.hidden = !on) }
  if (!앱으로열림) {
    addEventListener('beforeinstallprompt', ev => { ev.preventDefault(); 설치요청 = ev; 단추보이기(true) });
    단추보이기(true);   // 앱으로 연 때가 아니면 늘 보인다(바로 설치가 안 되는 브라우저는 누르면 방법을 안내)
  }
  addEventListener('appinstalled', () => { 설치요청 = null; 단추보이기(false); toast(T('앱을 설치했습니다. 홈 화면의 KLCCL 아이콘으로 여세요', 'Installed. Open KLCCL from your home screen')) });
  function 설치안내() {
    const 창 = document.createElement('div');
    창.className = 'share-shade';
    창.innerHTML = `<div class="share-box" role="dialog" aria-modal="true" aria-labelledby="iosTitle">
      <button class="share-close" type="button" aria-label="${T('닫기', 'Close')}">×</button>
      <h2 id="iosTitle">${T('바탕화면에 앱설치', 'Install as an app')}</h2>
      ${아이폰 ? `<p class="mini" style="margin:4px 0 0">${T('아이폰·아이패드', 'iPhone and iPad')}</p><ol class="ios-steps">
        <li>${T('Safari로 이 쪽을 엽니다. (카카오톡 등 다른 앱 안에서 열었다면 Safari로 열기)', 'Open this page in Safari.')}</li>
        <li>${T('화면 아래 가운데 <b>공유 단추</b>(네모에 위쪽 화살표)를 누릅니다.', 'Tap the <b>Share</b> button (a square with an up arrow).')}</li>
        <li>${T('목록을 내려 <b>홈 화면에 추가</b>를 누릅니다.', 'Scroll down and tap <b>Add to Home Screen</b>.')}</li>
        <li>${T('오른쪽 위 <b>추가</b>를 누르면 홈 화면에 KLCCL 아이콘이 생깁니다.', 'Tap <b>Add</b>. The KLCCL icon appears on your home screen.')}</li>
      </ol>` : `<p class="mini" style="margin:4px 0 0">${T('안드로이드·컴퓨터', 'Android and computers')}</p><ol class="ios-steps">
        <li>${T('Chrome, 삼성 인터넷, 엣지로 이 쪽을 엽니다. (카카오톡 등 다른 앱 안에서 열었다면 브라우저로 열기)', 'Open this page in Chrome, Samsung Internet, or Edge.')}</li>
        <li>${T('오른쪽 위(삼성 인터넷은 아래) <b>메뉴</b>를 누릅니다.', 'Open the browser <b>menu</b>.')}</li>
        <li>${T('<b>앱 설치</b> 또는 <b>홈 화면에 추가</b>를 누릅니다.', 'Tap <b>Install app</b> or <b>Add to Home screen</b>.')}</li>
        <li>${T('홈 화면(컴퓨터는 바탕화면·시작 메뉴)에 KLCCL 아이콘이 생깁니다.', 'The KLCCL icon appears on your home screen or desktop.')}</li>
      </ol>`}</div>`;
    document.body.appendChild(창);
    const 닫기 = () => { 창.remove(); removeEventListener('keydown', 키) };
    const 키 = e => { if (e.key === 'Escape') 닫기() };
    addEventListener('keydown', 키);
    창.addEventListener('click', e => { if (e.target === 창 || e.target.closest('.share-close')) 닫기() });
    창.querySelector('.share-close').focus();
  }
  document.addEventListener('click', async e => {
    if (!e.target.closest('[data-install]')) return;
    if (설치요청) { 설치요청.prompt(); const r = await 설치요청.userChoice.catch(() => null); if (r && r.outcome === 'accepted') 단추보이기(false); 설치요청 = null; return }
    설치안내();
  });

  // 3) 읽은 자리 기억: 본문 쪽에서 화면 맨 위에 걸친 단락(쪽 번호)을 저장한다
  const 쪽제목 = document.title.replace(/ · KLCCL .*$/, '');
  const 주소 = location.pathname + (location.search.includes('lang=en') ? '?lang=en' : '');
  const 위치들 = 읽기('klccl.pos', {});
  const reader = document.getElementById('reader');
  const 행들 = reader ? [...reader.querySelectorAll('section.row[id]')] : [];
  function 지금행() {
    const 위 = 150;
    for (const r of 행들) { if (r.getBoundingClientRect().bottom > 위) return r }
    return null;
  }
  function 행이름(r) { const pg = r && r.querySelector('.pg'); return pg ? (pg.firstChild && pg.firstChild.textContent || '').trim() : '' }
  if (행들.length) {
    let 대기 = null;
    const 저장 = () => {
      const r = 지금행(); if (!r) return;
      const 처음 = r === 행들[0] && scrollY < 200;
      위치들[location.pathname] = 처음 ? undefined : r.id;
      const 키들 = Object.keys(위치들).filter(k => 위치들[k]);
      if (키들.length > 300) delete 위치들[키들[0]];   // 너무 많아지면 오래된 것부터 지운다
      쓰기('klccl.pos', 위치들);
      const 마지막 = { u: 주소, h: 처음 ? '' : r.id, t: 쪽제목, p: 처음 ? '' : 행이름(r), at: Date.now() };
      쓰기('klccl.last', 마지막);
      const 최근 = 읽기('klccl.recent', []).filter(x => x.u !== 주소);
      최근.unshift(마지막); 쓰기('klccl.recent', 최근.slice(0, 12));
    };
    addEventListener('scroll', () => { clearTimeout(대기); 대기 = setTimeout(저장, 600) }, { passive: true });
    addEventListener('pagehide', 저장);
    setTimeout(저장, 1500);   // 열기만 해도 최근 읽은 글에 넣는다
    // 전에 읽던 자리가 있으면 그리로 갈지 묻는다(주소에 #이 있으면 그 자리를 따른다)
    const 전 = 위치들[location.pathname];
    const 그행 = 전 && document.getElementById(전);
    if (!location.hash && 그행 && 그행 !== 행들[0]) {
      const 띠 = document.createElement('div');
      띠.className = 'resume-bar';
      띠.innerHTML = `<span>${T('지난번 읽던 곳', 'Where you left off')}: <b>${esc(행이름(그행) || '')}</b></span>`
        + `<button class="btn on" type="button" data-go>${T('이어 읽기', 'Continue')}</button><button class="btn" type="button" data-x aria-label="${T('닫기', 'Close')}">×</button>`;
      document.body.appendChild(띠);
      띠.addEventListener('click', e => {
        if (e.target.closest('[data-go]')) 그행.scrollIntoView({ behavior: 'smooth', block: 'start' });
        if (e.target.closest('[data-go], [data-x]')) 띠.remove();
      });
      setTimeout(() => 띠.remove(), 15000);
    }
  }

  // 4) 첫 화면과 도서 쪽에 '이어 읽기' 띄우기
  const 마지막 = 읽기('klccl.last', null);
  function 이어띠(글, 앞말) {
    const a = document.createElement('a');
    a.className = 'continue-card';
    a.href = 글.u + (글.h ? '#' + 글.h : '');
    a.innerHTML = `<small>${앞말}</small><b>${esc(글.t)}</b>${글.p ? `<span>${esc(글.p)}${T('부터', '')}</span>` : ''}`;
    return a;
  }
  if (마지막 && 마지막.u && !행들.length) {
    const 히어로 = document.querySelector('.hero');
    const 제목줄 = document.querySelector('.title-row');
    if (히어로) 히어로.after(이어띠(마지막, T('이어 읽기', 'Continue reading')));
    else if (제목줄) {
      // 이 책의 글을 읽던 중이면 그 글로
      const 책길 = location.pathname.replace(/^\/en\//, '/').replace(/index\.html$/, '');
      const 이책 = 읽기('klccl.recent', []).find(x => x.u.replace(/\?.*$/, '').startsWith(책길));
      if (이책) (제목줄.nextElementSibling || 제목줄).after(이어띠(이책, T('이 책 이어 읽기', 'Continue this book')));
    }
  }

  // 5) 책갈피: 문단 머리의 '책갈피'를 누르면 꽂고, 다시 누르면 뺀다(이 기기에만 저장)
  const 책갈피들 = () => 읽기('klccl.marks', []);
  function 표시맞추기() {
    const 여기 = new Set(책갈피들().filter(x => x.u === 주소).map(x => x.h));
    document.querySelectorAll('[data-mark]').forEach(b => { const on = 여기.has(b.dataset.mark); b.classList.toggle('on', on); b.setAttribute('aria-pressed', on) });
  }
  표시맞추기();
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-mark]'); if (!b) return;
    let 목록 = 책갈피들();
    const 있음 = 목록.some(x => x.u === 주소 && x.h === b.dataset.mark);
    if (있음) { 목록 = 목록.filter(x => !(x.u === 주소 && x.h === b.dataset.mark)); toast(T('책갈피를 뺐습니다', 'Bookmark removed')) }
    else {
      const r = document.getElementById(b.dataset.mark);
      const 첫글 = r ? ((r.querySelector('.ko p') || {}).textContent || '').trim().slice(0, 80) : '';
      목록.unshift({ u: 주소, h: b.dataset.mark, t: 쪽제목, p: 행이름(r), s: 첫글, at: Date.now() });
      toast(T('책갈피를 꽂았습니다. 바닥글의 "내 서재"에서 모아 봅니다', 'Bookmarked. See "My library" in the footer'));
    }
    쓰기('klccl.marks', 목록.slice(0, 500)); 표시맞추기();
  });

  // 6) 내 서재 쪽
  const 서재칸 = document.getElementById('myMarks');
  if (서재칸) {
    const 그리기 = () => {
      const 목록 = 책갈피들();
      if (!목록.length) { 서재칸.innerHTML = `<p class="mini">${T('아직 꽂은 책갈피가 없습니다.', 'No bookmarks yet.')}</p>`; return }
      서재칸.innerHTML = '<ul class="mark-list">' + 목록.map((x, n) => `<li><a href="${esc(x.u + '#' + x.h)}"><b>${esc(x.t)}</b>${x.p ? ` <span class="mini">${esc(x.p)}</span>` : ''}`
        + `${x.s ? `<span class="mark-snip">${esc(x.s)}…</span>` : ''}</a><button class="btn" type="button" data-unmark="${n}" aria-label="${T('책갈피 빼기', 'Remove bookmark')}">×</button></li>`).join('') + '</ul>';
    };
    그리기();
    서재칸.addEventListener('click', e => {
      const b = e.target.closest('[data-unmark]'); if (!b) return;
      const 목록 = 책갈피들(); 목록.splice(+b.dataset.unmark, 1); 쓰기('klccl.marks', 목록); 그리기();
    });
    const 최근칸 = document.getElementById('myRecent');
    const 최근목록 = 읽기('klccl.recent', []);
    if (최근칸 && 최근목록.length) 최근칸.innerHTML = '<ul class="recent-list">' + 최근목록.map(x => `<li><a href="${esc(x.u + (x.h ? '#' + x.h : ''))}">${esc(x.t)}</a>${x.p ? ` <span class="mini">${esc(x.p)}</span>` : ''}</li>`).join('') + '</ul>';
  }

  // 7) 오프라인 안내 쪽: 최근 읽은 글 목록
  const 칸 = document.getElementById('offlineRecent');
  const 최근 = 읽기('klccl.recent', []);
  if (칸 && 최근.length) 칸.innerHTML = '<ul class="recent-list">' + 최근.map(x => `<li><a href="${esc(x.u + (x.h ? '#' + x.h : ''))}">${esc(x.t)}</a>${x.p ? ` <span class="mini">${esc(x.p)}</span>` : ''}</li>`).join('') + '</ul>';
})();
