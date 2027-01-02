// 미니맵을 시계의 문자판으로 보고 날짜, 때, 날씨를 합친 시안 (#103). 쓰는 법: node ui_dial.cjs <바탕 그림의 폴더> <글꼴의 폴더> <동그란 지도 그림> <나갈 그림>
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [bg, fonts, map, out] = process.argv.slice(2);
const uri = (f, t) => `data:${t};base64,` + fs.readFileSync(f).toString('base64');
const face = ['Light', 'Regular', 'Medium'].map((w, i) => `@font-face{font-family:P;font-weight:${300 + i * 100};src:url(${uri(path.join(fonts, `IBMPlexSansKR-${w}.ttf`), 'font/ttf')})}`).join('');
const MAP = uri(map, 'image/png'), GOLD = '#edd9a8', INK = '#0e1116';
let n = 0;
const T = (x, y, s, t, c = '#fff', w = 500, e = '') => `<text x="${x}" y="${y}" font-size="${s}" font-weight="${w}" fill="${c}" text-anchor="middle" ${e}>${t}</text>`;
const P = (cx, cy, r, d) => [cx + r * Math.cos(d * Math.PI / 180), cy + r * Math.sin(d * Math.PI / 180)];
const ticks = (cx, cy, r, l, k, on, c = '#ffffff66') => [...Array(k)].map((_, i) => { const a = -90 + 360 / k * i, p = P(cx, cy, r, a), q = P(cx, cy, r - l, a); return `<path d="M${p}L${q}" stroke="${i == on ? GOLD : c}" stroke-width="${i == on ? 2.6 : 1}"/>`; }).join('');
const cloud = (x, y, s, f) => `<path transform="translate(${x} ${y}) scale(${s})" d="M-14 6a7 7 0 0 1 1-13.5a10 10 0 0 1 18.500-2.500a8 8 0 0 1 8 16z" fill="${f}"/>`;
const sun = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r * 2.1}" fill="#ffd98a" opacity=".22"/><circle cx="${x}" cy="${y}" r="${r}" fill="#ffe3a0"/>`;
const moon = (x, y, r, sky) => `<circle cx="${x}" cy="${y}" r="${r}" fill="#eef0f4"/><circle cx="${x + r * .5}" cy="${y - r * .22}" r="${r * .86}" fill="${sky}"/>`;
const stars = a => a.map(([x, y]) => `<circle cx="${x}" cy="${y}" r=".9" fill="#fff" opacity=".8"/>`).join('');
const grad = (id, a, b) => `<linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient>`;
// 하늘의 창: 낮에는 해가, 밤에는 달이 능선 위를 지나간다. 눈이 오면 구름과 눈송이가 든다
function sky(x, y, w, h, night, clip) {
  const id = 'g' + n++, c = 'c' + n++, px = x + w * (night ? .42 : .74), py = y + h * (night ? .36 : .40), r = h * .15;
  return `<defs>${night ? grad(id, '#0e1730', '#33456b') : grad(id, '#5f93c4', '#f0cf9a')}<clipPath id="${c}">${clip}</clipPath></defs><g clip-path="url(#${c})"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="url(#${id})"/>`
    + (night ? stars([[x + w * .18, y + h * .3], [x + w * .66, y + h * .2], [x + w * .82, y + h * .42], [x + w * .3, y + h * .16]]) + moon(px, py, r * 1.05, '#16213f') : sun(px, py, r))
    + `<path d="M${x} ${y + h}V${y + h * .66}L${x + w * .2} ${y + h * .52}L${x + w * .36} ${y + h * .7}L${x + w * .56} ${y + h * .48}L${x + w * .78} ${y + h * .72}L${x + w} ${y + h * .58}V${y + h}z" fill="${night ? '#0a0f1c' : '#2b3c4c'}"/></g>`;
}
const chart = on => on ? `<image href="${MAP}" x="0" y="0" width="240" height="240"/>` : '';
const rim = (r = 113, w = 3) => `<circle cx="120" cy="120" r="${r}" fill="none" stroke="${INK}" stroke-width="${w + 5}"/><circle cx="120" cy="120" r="${r}" fill="none" stroke="#f4f1e8" stroke-width="${w}"/>`;
const north = y => `<circle cx="120" cy="${y}" r="9.500" fill="${INK}" stroke="#f4f1e8" stroke-width="1.500"/>` + T(120, y + 4, 11, 'N');
const plate = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r + 2.5}" fill="${INK}"/><circle cx="${x}" cy="${y}" r="${r}" fill="#171b22" stroke="#f4f1e8" stroke-width="2"/>`;
// 가: 보조 문자판 셋
function A(on, night) {
  const [q, w, e] = on ? [[46, 205], [120, 233], [194, 205]] : [[40, 44], [112, 44], [184, 44]], r = 32;
  return (on ? chart(1) + rim() + north(7) : '')
    + plate(...q, r) + ticks(...q, r - 3, 4, 12, 7) + T(q[0], q[1] + 8, 21, '8월')
    + plate(...w, r) + ticks(...w, r - 3, 3, 31, 13) + T(w[0], w[1] + 11, 30, '14', GOLD)
    + `<circle cx="${e[0]}" cy="${e[1]}" r="${r + 2.5}" fill="${INK}"/>` + sky(e[0] - r, e[1] - r, r * 2, r * 2, night, `<circle cx="${e[0]}" cy="${e[1]}" r="${r}"/>`) + `<circle cx="${e[0]}" cy="${e[1]}" r="${r}" fill="none" stroke="#f4f1e8" stroke-width="2"/>`;
}
// 나: 문자판 아래의 하늘 창과 날짜 창
function B(on, night) {
  const win = (x, y, w, h, t) => `<rect x="${x - 2}" y="${y - 2}" width="${w + 4}" height="${h + 4}" rx="7" fill="${INK}"/><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="5" fill="#f1ecdf"/>` + T(x + w / 2, y + h * .76, h * .74, t, '#1b1e24');
  if (!on) { // 지도가 없을 때는 창만 남는다
    const arc = 'M8 74A78 78 0 0 1 164 74z';
    return `<path d="${arc}" fill="${INK}" stroke="${INK}" stroke-width="8"/>` + sky(8, -4, 156, 78, night, `<path d="${arc}"/>`) + `<path d="${arc}" fill="none" stroke="#f4f1e8" stroke-width="3"/>` + win(34, 64, 47, 29, '8월') + win(86, 64, 52, 29, '14일');
  }
  const y = 168, h = Math.sqrt(113 * 113 - 48 * 48), seg = `M${120 - h} ${y}A113 113 0 0 0 ${120 + h} ${y}Q120 ${y - 24} ${120 - h} ${y}z`;
  return chart(1) + sky(120 - h, y - 14, h * 2, 82, night, `<path d="${seg}"/>`) + `<path d="M${120 - h} ${y}Q120 ${y - 24} ${120 + h} ${y}" fill="none" stroke="${INK}" stroke-width="7"/><path d="M${120 - h} ${y}Q120 ${y - 24} ${120 + h} ${y}" fill="none" stroke="#f4f1e8" stroke-width="2.500"/>` + rim() + north(7)
    + win(67, 217, 50, 31, '8월') + win(122, 217, 55, 31, '14일');
}
// 다: 넓은 테두리를 해가 실제 방위로 돈다
function C(on, night) {
  const R = on ? 113 : 62, c = on ? 120 : 72, W = on ? 25 : 23, a = night ? 150 : 192, id = 'p' + n++, [x, y] = P(c, c, R - W / 2 + 1, a);
  const tr = R - W + 7;
  return (on ? chart(1) : `<circle cx="${c}" cy="${c}" r="${R}" fill="#171b22cc"/>`) + `<circle cx="${c}" cy="${c}" r="${R - W / 2}" fill="none" stroke="#12161dee" stroke-width="${W}"/>` + `<circle cx="${c}" cy="${c}" r="${R + 1}" fill="none" stroke="#f4f1e8" stroke-width="2"/><circle cx="${c}" cy="${c}" r="${R - W}" fill="none" stroke="#f4f1e8" stroke-width="1.300" opacity=".8"/>`
    + ticks(c, c, R - 3, 5, 24, -1, '#ffffff55') + `<circle cx="${c}" cy="${c - R + W / 2}" r="9" fill="#12161d"/>` + T(c, c - R + W / 2 + 5, 14, 'N')
    + (on ? `<path id="${id}" d="M${c - R + 7} ${c}A${R - 7} ${R - 7} 0 0 0 ${c + R - 7} ${c}" fill="none"/><path d="M${P(c, c, R - W / 2, 138)}A${R - W / 2} ${R - W / 2} 0 0 0 ${P(c, c, R - W / 2, 42)}" stroke="#12161d" stroke-width="${W - 4}" fill="none"/><text font-size="17.500" font-weight="500" fill="#fff" letter-spacing=".4"><textPath href="#${id}" startOffset="50%" text-anchor="middle"><tspan fill="${GOLD}">8월 14일</tspan> · ${night ? '깊은 밤' : '늦은 오후'}</textPath></text>`
      : T(c, c + 1, 21, '8월') + T(c, c + 22, 20, '14일', GOLD))
    + `<circle cx="${x}" cy="${y}" r="12.500" fill="#12161d"/>` + (night ? moon(x, y, 8, '#12161d') : sun(x, y, 7));
}
const svg = (h, k, css = '', w = 248, t = 272) => `<svg viewBox="-4 -6 ${w} ${t}" width="${w * k}" height="${t * k}" style="position:absolute;${css}">${h}</svg>`;
const shot = (b, h) => `<div class=m style="background-image:url(${uri(path.join(bg, b + '.png'), 'image/png')})">${h}</div>`;
const col = (t, f) => `<div class=c><h3>${t}</h3><div class=z>${svg(f(true, false), 1.72, 'left:42px;top:12px')}</div><p>실제 크기: 지도가 있을 때</p>${shot('yard', svg(f(true, false), 1, 'left:12px;top:10px'))}<p>실제 크기: 지도가 없는 농장 (낮, 밤)</p>${shot('yard', svg(f(false, false), 1, 'left:12px;top:10px') + svg(f(false, true), 1, 'left:262px;top:10px'))}</div>`;
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1560, height: 1260 } });
  await p.setContent(`<style>${face}*{box-sizing:border-box}body{margin:0;background:#15171c;color:#fff;font-family:P;display:flex}.c{width:520px;padding:10px 8px}h3{margin:6px 8px 10px;font-weight:500;font-size:25px}p{margin:12px 8px 6px;font-size:17px;color:#aab}.z{position:relative;height:486px;border-radius:12px;background:linear-gradient(#54697c,#39493a)}.m{position:relative;height:290px;overflow:hidden;background-position:0 0;background-size:1560px 720px;border-radius:10px}text{font-family:P}</style>`
    + col('가. 보조 문자판 셋', A) + col('나. 하늘의 창과 날짜 창', B) + col('다. 해가 도는 테두리', C));
  await p.waitForTimeout(250); await p.screenshot({ path: out, type: 'jpeg', quality: 90 }); await b.close();
})();
