// 시간을 보이는 시안 (#103). 쓰는 법: node ui_time.cjs <바탕 그림의 폴더> <글꼴의 폴더> <나갈 그림>
// 바탕은 --test=uifilm이 구운 yard.png, snow.png, title.png다. 게임의 단위(높이 720)로 그리고 반으로 줄여 놓는다
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [bg, fonts, out] = process.argv.slice(2);
const uri = (f, t) => `data:${t};base64,` + fs.readFileSync(f).toString('base64');
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1590, height: 1230 } });
  await p.setContent(`<style>@font-face{font-family:P;src:url(${uri(path.join(fonts, 'IBMPlexSansKR-Medium.ttf'), 'font/ttf')})}body{margin:0;background:#15171c;overflow:hidden}</style><span style="font-family:P">가</span><canvas width=1590 height=1230 style="position:absolute;top:0;left:0"></canvas>`);
  await p.evaluate(async ([yard, snow, title]) => {
    await document.fonts.load('20px P');
    const x = document.querySelector('canvas').getContext('2d'), T = Math.PI * 2;
    const I = {}; for (const [k, u] of Object.entries({ yard, snow, title })) I[k] = await new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = u; });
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
    head(0, '가. 늘 보이는 해의 길 (위쪽 가운데)');
    const ga = (u, s) => { bar(); stick(); arc(780, 210, 170, u); say(s, 780, 112, 25, W(.95)); };
    cell(0, 0, 'yard', () => ga(.55, '845년 여름, 둘째 날')); cell(1, 0, 'snow', () => ga(.4, '845년 겨울, 첫째 날'));
    head(1, '나. 늘 보이는 작은 글 (왼쪽 위)');
    const na = (a, b2) => { bar(); stick(); say(a, 60, 46, 28, W(.95), 'left'); say(b2, 60, 82, 22, W(.95, GOLD), 'left'); };
    cell(0, 1, 'yard', () => na('845년 여름', '둘째 날, 늦은 오후')); cell(1, 1, 'snow', () => na('845년 겨울', '첫째 날, 한낮'));
    head(2, '다. 평소에는 없음. 아침, 저녁, 계절이 바뀔 때 몇 초 떴다 사라지고(왼쪽), 일시정지에서 언제든 본다(오른쪽)');
    cell(0, 2, 'title', () => { bar(); stick(); arc(780, 236, 170, .93); say('저녁', 780, 150, 40, W(1)); say('845년 여름, 둘째 날', 780, 196, 25, W(.95, GOLD)); });
    cell(1, 2, 'yard', () => { const g = x.createLinearGradient(0, 0, 1170, 0); g.addColorStop(0, W(.86, INK)); g.addColorStop(1, W(.5, INK)); x.fillStyle = g; x.fillRect(0, 0, 1560, 720);
      say('설정', 76, 90, 34, W(.95), 'left'); say('메인 화면으로', 76, 190, 34, W(.95), 'left');
      year(1130, 300, 165, 4); say('845년', 1130, 262, 44, W(1)); say('여름, 둘째 날', 1130, 312, 26, W(1, GOLD)); say('늦은 오후', 1130, 350, 22, W(.7)); say('화면을 누르면 이어집니다', 780, 620, 28, W(.95)); });
  }, ['yard.png', 'snow.png', 'title.png'].map(f => uri(path.join(bg, f), 'image/png')));
  await p.screenshot({ path: out, type: 'jpeg', quality: 90 });
  await b.close();
})();
