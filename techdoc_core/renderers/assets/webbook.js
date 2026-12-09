/* TechDoc 웹북 — 본문 쪽 동작 (v1.12-b6). 외부 의존 없음, file://에서 동작.
   사이드바 부 접기·좁은 화면 메뉴 · 「이 페이지」 레일 현재 절 표시 · 인쇄 단추 ·
   동봉 mermaid 실행(그림 글자 = 토큰 web.size.small) · 검색에서 온 낱말 표시(#q=). */
(function () {
  'use strict';
  var doc = document;

  // ── 사이드바: 부 접기 · 좁은 화면 메뉴 · 현재 쪽 항목이 보이게 ──
  doc.querySelectorAll('.nav .plabel').forEach(function (b) {
    b.setAttribute('aria-expanded', 'true');
    b.addEventListener('click', function () {
      var closed = b.closest('.part').classList.toggle('collapsed');
      b.setAttribute('aria-expanded', closed ? 'false' : 'true');
    });
  });
  var mb = doc.querySelector('.menu-btn'), sb = doc.querySelector('.sidebar');
  if (mb && sb) {
    mb.addEventListener('click', function (e) { e.stopPropagation(); sb.classList.toggle('open'); });
    doc.addEventListener('click', function (e) {
      if (sb.classList.contains('open') && !sb.contains(e.target)) sb.classList.remove('open');
    });
  }
  var act = doc.querySelector('.nav a.active');
  if (act && sb) {
    act.setAttribute('aria-current', 'page');
    var top = act.offsetTop - sb.clientHeight / 2;
    if (top > 0) sb.scrollTop = top;
  }

  // ── 「이 페이지」 레일: 화면 위쪽에 걸린 절을 표시 ──
  var links = [].slice.call(doc.querySelectorAll('.toc-rail a[href^="#"]'));
  var heads = links.map(function (a) {
    return doc.getElementById(decodeURIComponent(a.getAttribute('href').slice(1)));
  });
  var ticking = false;
  function markRail() {
    ticking = false;
    var lim = window.innerHeight * 0.28, cur = -1;
    for (var i = 0; i < heads.length; i++) {
      if (heads[i] && heads[i].getBoundingClientRect().top <= lim) cur = i;
    }
    if (cur < 0 && heads.length) cur = 0;
    links.forEach(function (a, i) { a.classList.toggle('active', i === cur); });
  }
  if (links.length) {
    window.addEventListener('scroll', function () {
      if (!ticking) { ticking = true; window.requestAnimationFrame(markRail); }
    }, { passive: true });
    markRail();
  }
  var pr = doc.querySelector('.rail-print');
  if (pr) pr.addEventListener('click', function () { window.print(); });

  // ── 동봉 mermaid (D-3): 그 쪽에 도표가 있을 때만 실린다 ──
  function isDark(color) {
    var m = /^#([0-9a-f]{6}|[0-9a-f]{3})$/i.exec((color || '').trim());
    if (!m) return false;
    var h = m[1].length === 3 ? m[1].replace(/(.)/g, '$1$1') : m[1];
    var r = parseInt(h.substr(0, 2), 16), g = parseInt(h.substr(2, 2), 16), b = parseInt(h.substr(4, 2), 16);
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 128;
  }
  if (window.mermaid && doc.querySelector('pre.mermaid')) {
    var cs = window.getComputedStyle(doc.documentElement);
    // 그림 글꼴·크기는 토큰에서만 — 크기는 그림 글자 하한(web.size.diagram_min) 아래로 내리지 않는다
    var small = cs.getPropertyValue('--tok-web-size-small').trim();
    var dmin = cs.getPropertyValue('--tok-web-size-diagram-min').trim();
    var fam = cs.getPropertyValue('--tok-font-body').trim();
    var size = '';
    if (small) {
      var sp = parseFloat(small), dp = parseFloat(dmin);
      size = (isFinite(sp) && isFinite(dp) && sp < dp) ? dmin : small;
    }
    // mermaid는 svg를 폭 100%·max-width로 줄여 싣는다 — 줄이지 않고 고유 크기 그대로 두어 가로로 이동하게 한다
    var keepSize = function () {
      doc.querySelectorAll('pre.mermaid svg').forEach(function (svg) {
        var vb = (svg.getAttribute('viewBox') || '').split(/[\s,]+/).map(parseFloat);
        svg.style.maxWidth = 'none';
        if (vb.length === 4 && isFinite(vb[2]) && vb[2] > 0) {
          svg.setAttribute('width', String(vb[2]));
          if (isFinite(vb[3]) && vb[3] > 0) svg.setAttribute('height', String(vb[3]));
        }
      });
    };
    // 도표를 못 그리면 조용히 넘기지 않고 그 자리 아래에 오류 상자를 단다(원문은 그대로 남는다)
    var markFailed = function (err) {
      doc.querySelectorAll('pre.mermaid').forEach(function (pre) {
        var svg = pre.querySelector('svg');
        var bad = !svg || svg.getAttribute('aria-roledescription') === 'error';
        var next = pre.nextElementSibling;
        if (!bad || (next && next.classList.contains('diagram-error'))) return;
        var box = doc.createElement('div');
        box.className = 'diagram-error';
        box.setAttribute('role', 'note');
        box.textContent = '도표를 그리지 못했습니다' +
          (err && err.message ? ' — ' + String(err.message).split('\n')[0] : '') +
          ' (도표 원문을 확인하세요)';
        pre.parentNode.insertBefore(box, pre.nextSibling);
      });
    };
    try {
      // 설정은 PDF 인쇄와 같은 공용 함수(assets/mermaid-config.js — 이 파일 앞에 붙는다): 도표 종류별 글꼴·크기 키까지
      window.mermaid.initialize(window.tdMermaidConfig(
        fam, size, isDark(cs.getPropertyValue('--sheet')) ? 'dark' : 'neutral'));
      var ran = window.mermaid.run({ querySelector: 'pre.mermaid' });
      if (ran && typeof ran.then === 'function') {
        ran.then(function () { keepSize(); markFailed(null); markWide(); }, markFailed);
      }
    } catch (e) { markFailed(e); }
  }

  // ── 가로로 넘치는 그림에만 좌우 이동 안내(`is-wide`, V-96) — 창 크기가 바뀌면 다시 판정 ──
  function markWide() {
    doc.querySelectorAll('pre.mermaid, figure.chart-fig').forEach(function (el) {
      el.classList.toggle('is-wide', el.scrollWidth > el.clientWidth + 1);
    });
  }
  markWide();
  window.addEventListener('load', markWide);
  window.addEventListener('resize', markWide);
  if (window.mermaid && doc.querySelector('pre.mermaid') && window.mermaid.run) {
    // mermaid는 비동기로 그린다 — 그린 뒤에도 한 번 더(그림이 바뀌면 넘침도 바뀐다)
    setTimeout(markWide, 600);
    setTimeout(markWide, 2000);
  }

  // ── 검색 결과에서 왔으면(#q=낱말) 첫 자리를 표시하고 그리로 — 같은 쪽 안 이동(hashchange)도 ──
  function markQuery() {
    var hash = window.location.hash;
    if (hash.indexOf('#q=') !== 0) return;
    var q = '';
    try { q = decodeURIComponent(hash.slice(3)); } catch (e) { q = ''; }
    var term = (q.split(/\s+/).filter(Boolean)[0] || '').toLowerCase();
    var main = doc.querySelector('main.article');
    if (!term || !main) return;
    main.querySelectorAll('mark.hit').forEach(function (m) {
      m.parentNode.replaceChild(doc.createTextNode(m.textContent), m);
    });
    main.normalize();
    {
      var walker = doc.createTreeWalker(main, NodeFilter.SHOW_TEXT, null);
      var node;
      while ((node = walker.nextNode())) {
        var p = node.parentNode;
        if (p.closest && p.closest('pre.mermaid, script, style, mjx-container')) continue;
        var at = node.nodeValue.toLowerCase().indexOf(term);
        if (at < 0) continue;
        var hit = node.splitText(at);
        hit.splitText(term.length);
        var mark = doc.createElement('mark');
        mark.className = 'hit';
        hit.parentNode.replaceChild(mark, hit);
        mark.appendChild(hit);
        mark.scrollIntoView({ block: 'center' });
        break;
      }
    }
  }
  markQuery();
  window.addEventListener('hashchange', markQuery);
})();
