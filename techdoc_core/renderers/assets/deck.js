/* 웹 덱 동작 (v1.12-h3, 결정 E23-1) — 장 하나씩 보이고 화면에 배율만 맞춘다(글 흐름은 그대로).
   키: ←/→·↑/↓·PageUp/PageDown·Space(Shift+Space 뒤로)·Home/End · 숫자+Enter 장 이동 · n 발표자 노트 · o 전체 보기 · Esc.
   주소 #/<번호>(1부터, 숨김 장 포함 번호). 숨김 장(data-hidden="1")은 넘김에서 빠진다(주소로 가면 다음 보이는 장).
   색·크기 값은 없다 — 모양은 deck.css(토큰 변수)가 정한다. 외부 요청 없음. */
(function () {
  'use strict';
  var root = document.documentElement;
  var slides = Array.prototype.slice.call(document.querySelectorAll('section.slide'));
  if (!slides.length) { return; }
  root.classList.add('js');
  var notesBox = document.querySelector('.deck-notes');
  var gotoBox = document.querySelector('.deck-goto');
  var cur = 0;
  var buf = '';

  function isHidden(i) { return slides[i].getAttribute('data-hidden') === '1'; }

  function visibleFrom(i, dir) {
    for (var k = i; k >= 0 && k < slides.length; k += dir) {
      if (!isHidden(k)) { return k; }
    }
    return -1;
  }

  function fit() {
    var s = slides[cur];
    var w = s.offsetWidth;
    var h = s.offsetHeight;
    if (!w || !h) { return; }
    var k = Math.min(window.innerWidth / w, window.innerHeight / h);
    root.style.setProperty('--k', String(k));
  }

  function renderNotes() {
    if (!notesBox || notesBox.hidden) { return; }
    notesBox.textContent = '';
    var head = document.createElement('div');
    head.className = 'nh';
    head.textContent = '발표자 노트 — ' + (cur + 1) + ' / ' + slides.length;
    notesBox.appendChild(head);
    var src = slides[cur].querySelector('aside.notes');
    if (src) {
      Array.prototype.forEach.call(src.childNodes, function (n) { notesBox.appendChild(n.cloneNode(true)); });
    } else {
      var p = document.createElement('p');
      p.textContent = '(노트 없음)';
      notesBox.appendChild(p);
    }
  }

  function show(i, push) {
    var j = visibleFrom(i, 1);
    if (j < 0) { j = visibleFrom(i, -1); }
    if (j < 0) { j = Math.max(0, Math.min(slides.length - 1, i)); }
    slides[cur].classList.remove('on');
    cur = j;
    slides[cur].classList.add('on');
    fit();
    renderNotes();
    var h = '#/' + (cur + 1);
    if (location.hash !== h) {
      if (push) { location.hash = h; } else { history.replaceState(null, '', h); }
    }
  }

  function step(dir) {
    var j = visibleFrom(cur + dir, dir);
    if (j >= 0) { show(j, true); }
  }

  function fromHash() {
    var m = /^#\/(\d+)$/.exec(location.hash);
    var n = m ? parseInt(m[1], 10) : 1;
    show(Math.max(1, Math.min(slides.length, n)) - 1, false);
  }

  function showBuf() {
    if (!gotoBox) { return; }
    gotoBox.hidden = !buf;
    gotoBox.textContent = buf ? buf + ' →' : '';
  }

  function toggleNotes() {
    if (!notesBox) { return; }
    notesBox.hidden = !notesBox.hidden;
    renderNotes();
  }

  function toggleOverview(on) {
    var want = typeof on === 'boolean' ? on : !root.classList.contains('overview');
    root.classList.toggle('overview', want);
    if (want) { slides[cur].scrollIntoView({block: 'center'}); } else { fit(); }
  }

  slides.forEach(function (s, i) {
    s.addEventListener('click', function () {
      if (root.classList.contains('overview')) { toggleOverview(false); show(i, true); }
    });
  });

  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) { return; }
    var k = e.key;
    if (/^[0-9]$/.test(k)) { buf += k; showBuf(); e.preventDefault(); return; }
    if (k === 'Enter' && buf) {
      var n = parseInt(buf, 10);
      buf = '';
      showBuf();
      if (n >= 1) { show(Math.min(slides.length, n) - 1, true); }
      e.preventDefault();
      return;
    }
    if (k === 'Backspace' && buf) { buf = buf.slice(0, -1); showBuf(); e.preventDefault(); return; }
    switch (k) {
      case 'ArrowRight': case 'ArrowDown': case 'PageDown': step(1); break;
      case ' ': step(e.shiftKey ? -1 : 1); break;
      case 'ArrowLeft': case 'ArrowUp': case 'PageUp': step(-1); break;
      case 'Home': show(visibleFrom(0, 1) < 0 ? 0 : visibleFrom(0, 1), true); break;
      case 'End': show(visibleFrom(slides.length - 1, -1) < 0 ? slides.length - 1 : visibleFrom(slides.length - 1, -1), true); break;
      case 'n': case 'N': toggleNotes(); break;
      case 'o': case 'O': toggleOverview(); break;
      case 'Escape': buf = ''; showBuf(); toggleOverview(false); break;
      default: return;
    }
    e.preventDefault();
  });
  window.addEventListener('hashchange', fromHash);
  window.addEventListener('resize', fit);
  fromHash();
}());
