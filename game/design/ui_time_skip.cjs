// 빨리 감기의 시안 (#103). 쓰는 법: node ui_time_skip.cjs <바탕 그림의 폴더> <글꼴의 폴더> <나갈 그림>
// 바탕은 --test=uifilm이 구운 yard.png, title-night.png다. 게임의 단위(높이 720)로 그리고 반으로 줄여 놓는다
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [bg, fonts, out] = process.argv.slice(2);
const uri = (f, t) => `data:${t};base64,` + fs.readFileSync(f).toString('base64');
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1590, height: 412 } });
  await p.setContent(`<style>@font-face{font-family:P;src:url(${uri(path.join(fonts, 'IBMPlexSansKR-Medium.ttf'), 'font/ttf')})}body{margin:0;background:#15171c;overflow:hidden}</style><span style="font-family:P">가</span><canvas width=1590 height=412 style="position:absolute;top:0;left:0"></canvas>`);
  await p.evaluate(async ([yard, night]) => {
    await document.fonts.load('20px P');
    const x = document.querySelector('canvas').getContext('2d'), T = Math.PI * 2;
    const I = {}; for (const [k, u] of Object.entries({ yard, night })) I[k] = await new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = u; });
    const W = (a, c = '255,255,255') => `rgba(${c},${a})`, GOLD = '237,217,168', INK = '8,10,14';
    const say = (t, X, Y, s, c, al = 'center') => { x.font = s + 'px P'; x.textAlign = al; x.textBaseline = 'middle'; x.lineJoin = 'round'; x.shadowColor = 'rgba(8,10,14,.75)'; x.shadowBlur = 14; x.fillStyle = c; x.fillText(t, X, Y); x.fillText(t, X, Y); x.shadowBlur = 0; };
    const sun = (X, Y, r, moon) => { x.shadowColor = W(.9, moon ? '200,215,240' : '255,214,130'); x.shadowBlur = 18; x.fillStyle = moon ? '#dfe7f5' : '#ffe2a0'; x.beginPath(); x.arc(X, Y, r, 0, T); x.fill(); x.shadowBlur = 0; };
    // 하루의 호: 해가 뜨는 왼쪽에서 지는 오른쪽으로 간다. u는 낮의 몫 (0~1)
    const arc = (X, Y, R, u, a = 1, moon) => {
      const A0 = Math.PI * 1.18, A1 = Math.PI * 1.82, at = A0 + (A1 - A0) * u; x.lineCap = 'round';
      for (const [c, w] of [[W(.28 * a, INK), 6], [W(.45 * a), 2.2]]) { x.beginPath(); x.arc(X, Y, R, A0, A1); x.lineWidth = w; x.strokeStyle = c; x.stroke(); }
      x.beginPath(); x.arc(X, Y, R, A0, at); x.lineWidth = 3.2; x.strokeStyle = W(a, GOLD); x.stroke(); sun(X + Math.cos(at) * R, Y + Math.sin(at) * R, 8, moon);
    };
    // 한 해의 고리: 네 계절 x 사흘
    const year = (X, Y, R, now) => { for (let i = 0; i < 12; i++) { const g = .05 + (i % 3 == 0 ? .05 : 0), a0 = -Math.PI / 2 + T * i / 12 + g, a1 = -Math.PI / 2 + T * (i + 1) / 12 - (.05 + (i % 3 == 2 ? .05 : 0)); x.beginPath(); x.arc(X, Y, R, a0, a1); x.lineCap = 'butt'; x.lineWidth = i == now ? 9 : 5; x.strokeStyle = i == now ? W(1, GOLD) : i < now ? W(.7) : W(.26); x.stroke(); }
      [['봄', 0], ['여름', 1], ['가을', 2], ['겨울', 3]].forEach(([t, k]) => { const a = -Math.PI / 2 + T * (k + .5) / 4; say(t, X + Math.cos(a) * (R + 40), Y + Math.sin(a) * (R + 32), 24, k == Math.floor(now / 3) ? W(1, GOLD) : W(.6)); }); };
    const bar = () => [[1419, 'c'], [1501, 'p']].forEach(([X, k]) => { x.fillStyle = W(.34, INK); x.beginPath(); x.arc(X, 48, 30, 0, T); x.fill(); x.strokeStyle = x.fillStyle = W(.9); x.lineWidth = 2; if (k == 'p') { x.fillRect(X - 9, 35, 4, 26); x.fillRect(X + 5, 35, 4, 26); } else { x.beginPath(); x.roundRect(X - 16, 38, 32, 22, 4); x.stroke(); x.beginPath(); x.arc(X, 49, 6, 0, T); x.stroke(); } });
    const stick = () => { x.fillStyle = W(.26, INK); x.beginPath(); x.arc(234, 504, 27, 0, T); x.fill(); x.strokeStyle = W(.7); x.lineWidth = 2.4; x.stroke(); };
    const cell = (c, r, img, f, note) => { const X = c * 800, Y = 46 + r * 410; x.save(); x.translate(X, Y); x.beginPath(); x.rect(0, 0, 790, 364); x.clip(); x.scale(790 / 1560, 790 / 1560); x.drawImage(I[img], 0, 0, 1560, 720); f(); x.restore(); };
    const head = (r, t) => { x.font = '24px P'; x.textAlign = 'left'; x.textBaseline = 'middle'; x.fillStyle = '#fff'; x.fillText(t, 6, 24 + r * 410); };
    // 한 해의 고리: 네 계절. 숫자를 적으면 시계로 보여서(사용자) 계절의 이름만 적는다. 겨울이 위, 여름이 아래다. d는 그해의 몫 (0~1)
    const SEA = [['겨울', 11, 14], ['봄', 2, 5], ['여름', 5, 8], ['가을', 8, 11]], A = m => -Math.PI / 2 + T * (m - .5) / 12;
    const ring4 = (X, Y, R, at, to, big = 1) => {
      const line = (a, b, w, c) => { x.beginPath(); x.arc(X, Y, R, a, b); x.lineCap = 'butt'; x.lineWidth = w; x.strokeStyle = c; x.stroke(); };
      const now = SEA.findIndex(q => (at >= q[1] && at < q[2]) || at + 12 < q[2]);
      SEA.forEach((q, k) => { line(A(q[1]) + .05, A(q[2]) - .05, k == now ? 7 : 4, k == now ? W(.95, GOLD) : W(.34)); const m = A((q[1] + q[2]) / 2); say(q[0], X + Math.cos(m) * (R + 44 * big), Y + Math.sin(m) * (R + 30 * big), 25 * big, k == now ? W(1, GOLD) : W(.6)); });
      if (to) line(A(at), A(to), 14, W(.35)); x.fillStyle = '#fff'; x.shadowColor = 'rgba(8,10,14,.8)'; x.shadowBlur = 10; x.beginPath(); x.arc(X + Math.cos(A(at)) * R, Y + Math.sin(A(at)) * R, 9 * big, 0, T); x.fill(); x.shadowBlur = 0;
    };
    // 하루: 지평선 위로 해가, 밤에는 달이 지나간다. u는 낮이나 밤의 몫
    const day = (X, Y, r, u, moon) => { x.strokeStyle = W(.45); x.lineWidth = 2; x.beginPath(); x.moveTo(X - r - 14, Y); x.lineTo(X + r + 14, Y); x.stroke(); x.setLineDash([3, 6]); x.beginPath(); x.arc(X, Y, r, Math.PI, 0); x.stroke(); x.setLineDash([]); const a = Math.PI * (1 + u), px = X + Math.cos(a) * r, py = Y + Math.sin(a) * r; sun(px, py, 8, moon); };
    const skip = (X, Y, n) => { x.fillStyle = W(1); for (let k = 0; k < n; k++) { x.beginPath(); x.moveTo(X + k * 15 - n * 7.5, Y - 11); x.lineTo(X + k * 15 - n * 7.5 + 15, Y); x.lineTo(X + k * 15 - n * 7.5, Y + 11); x.fill(); } };
    head(0, '낮: 늦여름의 늦은 오후'); x.font = '24px P'; x.fillText('밤: 한겨울의 깊은 밤', 806, 24);
    const menu = (at, to, d, t, u, moon) => { const g = x.createLinearGradient(0, 0, 1170, 0); g.addColorStop(0, W(.86, INK)); g.addColorStop(1, W(.6, INK)); x.fillStyle = g; x.fillRect(0, 0, 1560, 720);
      say('설정', 76, 90, 34, W(.95), 'left'); say('메인 화면으로', 76, 190, 34, W(.95), 'left');
      ring4(1090, 262, 170, at, to); day(1090, 210, 46, u, moon); say('845년', 1090, 246, 24, W(.75)); say(d, 1090, 290, 40, W(1)); say(t, 1090, 334, 23, W(1, GOLD));
      [['다음 날', 1, 870], ['다음 달', 2, 1090], ['다음 소집', 3, 1310]].forEach(([t, n, X]) => { x.beginPath(); x.arc(X, 560, 42, 0, T); x.fillStyle = W(.42, INK); x.fill(); x.lineWidth = 2.4; x.strokeStyle = n == 2 ? W(1, GOLD) : W(.6); x.stroke(); skip(X, 560, n); say(t, X, 630, 25, n == 2 ? W(1, GOLD) : W(.95)); });
      say('화면을 누르면 이어집니다', 420, 630, 26, W(.85)); };
    cell(0, 0, 'yard', () => menu(7.45, 8.45, '8월 14일', '늦은 오후', .8));
    cell(1, 0, 'night', () => menu(.3, 1.3, '1월 9일', '깊은 밤', .45, true));
  }, ['yard.png', 'title-night.png'].map(f => uri(path.join(bg, f), 'image/png')));
  await p.screenshot({ path: out, type: 'jpeg', quality: 90 });
  await b.close();
})();
