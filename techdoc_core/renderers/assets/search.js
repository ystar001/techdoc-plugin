/* TechDoc 웹북 — 본문 전체 검색 (v1.12-b6, F93 부분 대응). 외부 의존 없음.
   색인: assets/search/manifest.js + 쪽 경계 조각 NN.js — 검색창을 처음 쓸 때 차례로 불러온다
   (file://에서 fetch가 막히므로 script 꼴). 기록 {u: 쪽 주소, t: 제목, h: [소제목], x: 쪽 전문}.
   본문은 자르지 않는다 — 쪽 어디에 있는 낱말이든 찾는다. 결과는 제목·소제목·문맥 한 줄. */
(function () {
  'use strict';
  var me = document.currentScript;
  var base = me ? me.src.replace(/search\.js(?:[?#].*)?$/, '') : '';
  var root = base.replace(/assets\/$/, '');
  var box = document.querySelector('.topbar .search');
  var input = box && box.querySelector('input');
  var panel = box && box.querySelector('.search-panel');
  if (!input || !panel || !base) return;

  var PAGE = 30;       // 한 번에 보이는 결과 수(화면 표시만 — 검색 대상은 전부)
  var CTX_BEFORE = 50, CTX_AFTER = 110;  // 문맥 한 줄 앞뒤 글자 수(화면 표시만)
  var state = 0, waiters = [], shown = PAGE, results = [], sel = -1, timer = 0, failed = 0;

  function load(src, cb) {
    var s = document.createElement('script');
    s.src = src;
    s.onload = function () { cb(true); };
    s.onerror = function () { cb(false); };
    document.head.appendChild(s);
  }
  function ready(cb) {
    if (state === 2) { cb(); return; }
    waiters.push(cb);
    if (state === 1) return;
    state = 1;
    status('검색 색인을 불러오는 중…');
    load(base + 'search/manifest.js', function (ok) {
      var m = window.TD_SEARCH_MANIFEST;
      if (!ok || !m) { state = 0; waiters = []; status('검색 색인을 찾지 못했습니다'); return; }
      var files = m.files || [], i = 0;
      (function next(ok) {   // 차례로 — 쪽 순서를 지킨다. 못 불러온 조각은 세어 상태 줄에 알린다
        if (ok === false) failed++;
        if (i >= files.length) {
          state = 2;
          var w = waiters; waiters = [];
          w.forEach(function (f) { f(); });
          return;
        }
        load(base + 'search/' + files[i++], next);
      })();
    });
  }

  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }
  // 원문에서 낱말 자리를 찾고(겹치면 합침) 조각마다 따로 이스케이프한다 — 이스케이프한 글에 정규식을
  // 걸면 `amp`·`lt`·`mark` 같은 검색어가 엔티티·태그를 깨뜨린다(b6 리뷰 1차).
  function highlight(text, terms) {
    text = String(text);
    var low = text.toLowerCase(), spans = [];
    terms.forEach(function (w) {
      if (!w) return;
      var at = low.indexOf(w);
      while (at >= 0) { spans.push([at, at + w.length]); at = low.indexOf(w, at + w.length); }
    });
    spans.sort(function (a, b) { return a[0] - b[0] || b[1] - a[1]; });
    var out = '', pos = 0;
    spans.forEach(function (s) {
      if (s[1] <= pos) return;
      var a = Math.max(s[0], pos);
      out += esc(text.slice(pos, a)) + '<mark>' + esc(text.slice(a, s[1])) + '</mark>';
      pos = s[1];
    });
    return out + esc(text.slice(pos));
  }
  function count(hay, w) {
    var n = 0, at = hay.indexOf(w);
    while (at >= 0) { n++; at = hay.indexOf(w, at + w.length); }
    return n;
  }
  function context(x, terms) {
    var low = x.toLowerCase(), at = -1;
    for (var i = 0; i < terms.length && at < 0; i++) at = low.indexOf(terms[i]);
    if (at < 0) return x.slice(0, CTX_BEFORE + CTX_AFTER);
    var a = Math.max(0, at - CTX_BEFORE), b = Math.min(x.length, at + CTX_AFTER);
    return (a > 0 ? '… ' : '') + x.slice(a, b) + (b < x.length ? ' …' : '');
  }

  function search(q) {
    var terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    var out = [], order = 0;
    if (!terms.length) return out;
    (window.TD_SEARCH || []).forEach(function (chunk) {
      chunk.forEach(function (r) {
        order++;
        var t = (r.t || '').toLowerCase(), x = (r.x || '').toLowerCase();
        var hs = r.h || [], score = 0, head = '';
        for (var i = 0; i < terms.length; i++) {
          var w = terms[i], s = 0;
          if (t.indexOf(w) >= 0) s += 50;
          for (var j = 0; j < hs.length; j++) {
            if (hs[j].toLowerCase().indexOf(w) >= 0) { s += 12; if (!head) head = hs[j]; break; }
          }
          var c = count(x, w);
          if (c) s += 1 + Math.log(1 + c);
          if (!s) return;   // 모든 낱말이 들어 있어야 한다(AND)
          score += s;
        }
        out.push({ r: r, score: score, head: head, order: order });
      });
    });
    out.sort(function (a, b) { return b.score - a.score || a.order - b.order; });
    return out;
  }

  function status(msg) {
    panel.hidden = false;
    panel.innerHTML = '<div class="sr-status">' + esc(msg) + '</div>';
  }
  function render(q) {
    var terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    var warn = failed ? ' · 색인 조각 ' + failed + '개를 못 불러와 일부 쪽은 빠졌을 수 있습니다' : '';
    if (!results.length) { status('「' + q + '」 — 찾은 쪽이 없습니다' + warn); return; }
    var html = ['<div class="sr-status">「' + esc(q) + '」 ' + results.length + '쪽에서 찾음' +
      esc(warn) + '</div>'];
    results.slice(0, shown).forEach(function (o, i) {
      var r = o.r;
      html.push('<a class="sr-item' + (i === sel ? ' sel' : '') + '" href="' +
        esc(root + r.u + '#q=' + encodeURIComponent(q)) + '">' +
        '<div class="sr-title">' + highlight(r.t, terms) + '</div>' +
        (o.head ? '<div class="sr-head">§ ' + highlight(o.head, terms) + '</div>' : '') +
        '<div class="sr-ctx">' + highlight(context(r.x || '', terms), terms) + '</div></a>');
    });
    if (results.length > shown) {
      html.push('<button type="button" class="sr-more">결과 ' + (results.length - shown) +
        '쪽 더 보기</button>');
    }
    panel.innerHTML = html.join('');
    panel.hidden = false;
  }
  function run() {
    var q = input.value.trim();
    if (!q) { panel.hidden = true; panel.innerHTML = ''; return; }
    ready(function () {
      if (input.value.trim() !== q) return;
      results = search(q); shown = PAGE; sel = -1;
      render(q);
    });
  }

  input.addEventListener('focus', function () { ready(function () {}); if (input.value.trim()) run(); });
  input.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(run, 120); });
  input.addEventListener('keydown', function (e) {
    var items = panel.querySelectorAll('.sr-item');
    if (e.key === 'Escape') { panel.hidden = true; input.blur(); return; }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      if (!items.length) return;
      e.preventDefault();
      sel = (sel + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
      items.forEach(function (a, i) { a.classList.toggle('sel', i === sel); });
      items[sel].scrollIntoView({ block: 'nearest' });
      return;
    }
    if (e.key === 'Enter' && items.length) {
      e.preventDefault();
      window.location.href = items[sel >= 0 ? sel : 0].href;
    }
  });
  panel.addEventListener('click', function (e) {
    if (e.target.closest('.sr-more')) { shown += PAGE; render(input.value.trim()); }
  });
  document.addEventListener('click', function (e) { if (!box.contains(e.target)) panel.hidden = true; });
  document.addEventListener('keydown', function (e) {   // `/` 또는 Ctrl/⌘+K로 검색창
    var tag = (e.target.tagName || '').toLowerCase();
    var typing = tag === 'input' || tag === 'textarea' || e.target.isContentEditable;
    if ((e.key === '/' && !typing) || (e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey))) {
      e.preventDefault(); input.focus(); input.select();
    }
  });
})();
