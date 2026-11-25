/* mermaid 초기화 설정 — 웹북(webbook.js)·책 PDF(pdf_book 인쇄 HTML)가 같은 함수를 쓴다 (v1.12-d3, F91).
   그림 글자는 본문 글꼴 토큰 한 가지·한 크기 — mermaid 11은 도표 종류마다 글꼴·크기 설정 키가 따로 있어
   themeVariables만 주면 간트 축·여정 글·시퀀스·파이 글자가 자기 기본값(다른 글꼴·큰 크기)으로 찍힌다.
   fam: CSS 글꼴 목록 글, size: CSS 길이 글(px), theme: mermaid 테마 이름. 값은 부르는 쪽이 토큰에서 읽는다. */
window.tdMermaidConfig = function (fam, size, theme) {
  var px = parseFloat(size);
  var vars = {};
  var cfg = {startOnLoad: false, securityLevel: 'strict', theme: theme || 'neutral'};
  if (fam) {
    vars.fontFamily = fam;
    cfg.fontFamily = fam;
    // 간트 축 눈금·여정 글처럼 도표 CSS가 글꼴을 따로 박은 글자도 본문 글꼴로
    cfg.themeCSS = 'text, tspan, foreignObject, foreignObject * { font-family: ' + fam + ' !important; }';
  }
  if (isFinite(px) && px > 0) {
    var s = px + 'px';
    vars.fontSize = s;
    vars.pieTitleTextSize = s;
    vars.pieSectionTextSize = s;
    vars.pieLegendTextSize = s;
    cfg.fontSize = px;
    cfg.sequence = {actorFontSize: px, noteFontSize: px, messageFontSize: px};
    cfg.gantt = {fontSize: px, sectionFontSize: px};
    cfg.journey = {taskFontSize: px};
    // 간트·여정·타임라인 제목은 테마 CSS가 크기를 박는다 — 그림 글자는 크기로 가르지 않는다(굵기·색으로)
    // 간트 축 눈금(d3 축 기본 크기)·여정·타임라인 제목(font-size 속성 4ex)도 같은 크기로
    cfg.themeCSS = (cfg.themeCSS || '') + ' .titleText, .journey-section text, .taskText, .sectionTitle,' +
      ' .pieTitleText, .legend text, .tick text, text[font-size="4ex"] { font-size: ' + s + ' !important; }';
    if (fam) {
      cfg.sequence.actorFontFamily = fam;
      cfg.sequence.noteFontFamily = fam;
      cfg.sequence.messageFontFamily = fam;
      cfg.journey.taskFontFamily = fam;
    }
  }
  cfg.themeVariables = vars;
  return cfg;
};
