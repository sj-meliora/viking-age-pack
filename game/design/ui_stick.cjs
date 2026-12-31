// 조이스틱의 시안 (#99, #101). 쓰는 법: node ui_stick.cjs <바탕 그림의 폴더> <글꼴의 폴더> <나갈 그림>
// 바탕은 --test=uifilm이 구운 snow.png, title-night.png, yard.png다. 게임의 단위(높이 720, 받침의 반지름 95)로 그린다
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [bg, fonts, out] = process.argv.slice(2);
const uri = (f, t) => `data:${t};base64,` + fs.readFileSync(f).toString('base64');
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1640, height: 1500 } });
  await p.setContent(`<style>@font-face{font-family:P;src:url(${uri(path.join(fonts, 'IBMPlexSansKR-Medium.ttf'), 'font/ttf')})}body{margin:0;background:#15171c}</style><span style="font-family:P">가</span><canvas width=1640 height=1500 style="display:block;position:absolute;top:0;left:0"></canvas>`);
  await p.evaluate(async ([snow, night, yard]) => {
    await document.fonts.load('20px P');
    const x = document.querySelector('canvas').getContext('2d'), T = Math.PI * 2, R = 95;
    const img = await Promise.all([snow, night, yard].map(u => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = u; })));
    const W = (a, c = '255,255,255') => `rgba(${c},${a})`, GOLD = '237,217,168', INK = '8,10,14';
    const disc = (cx, cy, r, f) => { x.beginPath(); x.arc(cx, cy, r, 0, T); x.fillStyle = f; x.fill(); };
    const ring = (cx, cy, r, w, s, a0 = 0, a1 = T) => { x.beginPath(); x.arc(cx, cy, r, a0, a1); x.lineWidth = w; x.strokeStyle = s; x.lineCap = 'round'; x.stroke(); };
    // 밀린 쪽의 테두리: 가운데가 밝고 양 끝으로 옅어진다
    const lit = (cx, cy, r, w, ang, span, col, a) => { const n = 24; for (let i = 0; i < n; i++) { const u = (i + .5) / n * 2 - 1; x.lineCap = 'butt'; x.beginPath(); x.arc(cx, cy, r, ang + u * span - span / n * 1.1, ang + u * span + span / n * 1.1); x.lineWidth = w; x.strokeStyle = W(a * Math.pow(1 - Math.abs(u), .8), col); x.stroke(); } };
    // st: 0 가만히, 1 걷기, 2 달리기
    const A = {
      now(cx, cy, st, dx, dy) { const a = st ? 1 : .45; disc(cx, cy, R, W(.16 * a)); ring(cx, cy, R, 2, W(.55 * a)); for (let i = 0; i < 28; i += 2) ring(cx, cy, R * .76, 1.5, W(.5 * a), T * i / 28, T * (i + 1) / 28); disc(cx + dx, cy + dy, R * .38, W(.75 * a)); },
      ga(cx, cy, st, dx, dy) {
        const a = st ? 1 : .62, g = Math.atan2(dy, dx), c = st == 2 ? GOLD : '255,255,255';
        disc(cx, cy, R, W(.30 * a, INK)); ring(cx, cy, R, 4.5, W(.18 * a, INK)); ring(cx, cy, R, 1.6, W(.55 * a));
        if (st) lit(cx, cy, R, st == 2 ? 4 : 3, g, st == 2 ? 1.0 : .7, c, 1);
        disc(cx + dx, cy + dy, 33, W(.42 * a, INK)); ring(cx + dx, cy + dy, 33, 4.5, W(.2 * a, INK)); ring(cx + dx, cy + dy, 33, 1.8, W(.95 * a, c)); disc(cx + dx, cy + dy, 4.5, W(.95 * a, c));
      },
      na(cx, cy, st, dx, dy) {
        const a = st ? 1 : .6, g = Math.atan2(dy, dx), c = st == 2 ? GOLD : '255,255,255';
        if (st) { disc(cx, cy, 5, W(.5, INK)); disc(cx, cy, 3, W(.8)); lit(cx, cy, R, st == 2 ? 4 : 3, g, st == 2 ? 1.0 : .7, c, 1); }
        disc(cx + dx, cy + dy, 34, W(.34 * a, INK)); ring(cx + dx, cy + dy, 34, 4.5, W(.18 * a, INK)); ring(cx + dx, cy + dy, 34, 1.8, W(.9 * a, c));
      },
      da(cx, cy, st, dx, dy) {
        const a = st ? 1 : .62, g = Math.atan2(dy, dx), c = st == 2 ? GOLD : '255,255,255';
        disc(cx, cy, R, W(.30 * a, INK)); ring(cx, cy, R, 1.4, W(.4 * a));
        for (let i = 0; i < 32; i++) { const u = T * i / 32, m = i % 8 == 0, e = i % 4 == 0; let d = Math.abs(((u - g + Math.PI * 3) % T) - Math.PI); const on = st && d < (st == 2 ? .75 : .45); x.beginPath(); x.moveTo(cx + Math.cos(u) * (R - 5), cy + Math.sin(u) * (R - 5)); const l = m ? 15 : e ? 10 : 6; x.lineTo(cx + Math.cos(u) * (R - 5 - l), cy + Math.sin(u) * (R - 5 - l)); x.lineWidth = m ? 2.4 : 1.5; x.strokeStyle = on ? W(1, c) : W((m ? .75 : .42) * a); x.lineCap = 'butt'; x.stroke(); }
        const r = 30, kx = cx + dx, ky = cy + dy; disc(kx, ky, r, W(.5 * a, INK)); ring(kx, ky, r, 1.8, W(.95 * a, c));
        if (st) { x.save(); x.translate(kx, ky); x.rotate(g); x.beginPath(); x.moveTo(13, 0); x.lineTo(-7, -9); x.lineTo(-3, 0); x.lineTo(-7, 9); x.closePath(); x.fillStyle = W(.95, c); x.fill(); x.restore(); } else disc(kx, ky, 4, W(.9 * a));
      },
    };
    x.font = '23px P'; x.fillStyle = '#fff'; x.textBaseline = 'middle';
    ['가만히 있을 때', '걸을 때', '달릴 때'].forEach((t, i) => { for (let k = 0; k < 1; k++) x.fillText(t, 215 + i * 480, 24); });
    const rows = [['now', '지금'], ['ga', '가. 고리'], ['na', '나. 손잡이만'], ['da', '다. 나침반']];
    rows.forEach(([k, t], j) => {
      const y0 = 48 + j * 362;
      x.fillStyle = '#fff'; x.fillText(t, 14, y0 + 170);
      // 칸 하나(걷기의 상태)마다 바탕 셋을 좁게 나란히 둔다
      for (let s = 0; s < 3; s++) for (let v = 0; v < 3; v++) {
        const w = 156, h = 350, X = 170 + s * 490 + v * w; if (v) continue;
        [0, 1, 2].forEach(q => { const i = img[[1, 0, 2][s]]; });
      }
      for (let s = 0; s < 3; s++) {
        const i = img[s], X = 170 + s * 490, w = 480, h = 350; x.save(); x.beginPath(); x.rect(X, y0, w, h); x.clip();
        const z = i.height / 720; x.drawImage(i, 0, i.height - 420 * z, 576 * z, 420 * z, X, y0, w, h);
        [[0, 0, 0], [1, 34, -30], [2, 60, -74]].forEach(([st, dx, dy], n) => { x.save(); x.translate(X + 82 + n * 158, y0 + 200); x.scale(.76, .76); A[k](0, 0, st, dx, dy); x.restore(); });
        x.restore();
      }
    });
    x.fillStyle = '#15171c'; x.fillRect(0, 0, 1640, 46); x.fillStyle = '#fff'; x.font = '22px P';
    ['눈밭', '밤', '풀밭'].forEach((t, i) => x.fillText(t + '   (가만히 / 걸을 때 / 달릴 때)', 180 + i * 490, 24));
  }, ['snow.png', 'title-night.png', 'yard.png'].map(f => uri(path.join(bg, f), 'image/png')));
  await p.screenshot({ path: out, type: 'jpeg', quality: 90 });
  await b.close();
})();
