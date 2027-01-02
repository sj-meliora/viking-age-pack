// 미니맵을 시계의 문자판으로 보고 날짜, 때, 날씨를 합친 둘째 시안: 왼쪽 위의 보조 문자판 하나 (#103). 쓰는 법: node ui_dial2.cjs <바탕 그림의 폴더> <글꼴의 폴더> <동그란 지도 그림> <나갈 그림>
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
const chart = on => on ? `<image href="${MAP}" x="0" y="0" width="240" height="240"/><circle cx="120" cy="120" r="113" fill="none" stroke="${INK}" stroke-width="8"/><circle cx="120" cy="120" r="113" fill="none" stroke="#f4f1e8" stroke-width="3"/><circle cx="120" cy="7" r="9.500" fill="${INK}" stroke="#f4f1e8" stroke-width="1.500"/>` + T(120, 11, 11, 'N') : '';
const R = 47, X = 42, Y = 42;
// 때: u는 0(해 뜰 때)~1(해 질 때). 밤이면 달의 길이다. wx: sun, cloud, rain, snow
const STATE = { late: { u: .78, wx: 'sun', d: ['8월', '14'] }, morn: { u: .2, wx: 'sun', d: ['8월', '15'] }, rain: { u: .3, wx: 'rain', d: ['9월', '3'] }, night: { u: .45, night: 1, wx: 'sun', d: ['8월', '14'] }, snow: { u: .68, wx: 'snow', d: ['12월', '21'] } };
const SKY = s => s.night ? ['#0e1730', '#3a4d76'] : s.wx != 'sun' ? ['#8795a3', '#c3ccd2'] : s.u > .7 ? ['#5f93c4', '#f3c98c'] : ['#5b9bd6', '#cfe3ee'];
const fall = (wx, x, y) => wx == 'rain' ? [-12, 0, 12].map((d, i) => `<path d="M${x + d + 2} ${y + (i % 2) * 3}l-3 8" stroke="#dbe9f5" stroke-width="2.200" stroke-linecap="round"/>`).join('') : wx == 'snow' ? [-12, 0, 12].map((d, i) => `<circle cx="${x + d}" cy="${y + 4 + (i % 2) * 5}" r="2.200" fill="#fff"/>`).join('') : '';
const frame = `<circle cx="${X}" cy="${Y}" r="${R}" fill="none" stroke="${INK}" stroke-width="8"/><circle cx="${X}" cy="${Y}" r="${R}" fill="none" stroke="#f4f1e8" stroke-width="2.600"/>`;
// 가: 하늘과 날짜. 해와 달이 능선 위를 지나가고, 날짜는 산의 그늘에 쓴다
function A(s) {
  const id = 'a' + n++, [a, b] = SKY(s), x = X - 34 + 68 * s.u, y = Y - 12 - Math.sin(s.u * Math.PI) * 17;
  return `<defs>${grad(id, a, b)}<clipPath id="c${id}"><circle cx="${X}" cy="${Y}" r="${R}"/></clipPath></defs><g clip-path="url(#c${id})"><rect x="${X - R}" y="${Y - R}" width="${R * 2}" height="${R * 2}" fill="url(#${id})"/>`
    + (s.night ? stars([[20, 22], [30, 10], [66, 20], [74, 34], [55, 8]]) : '') + (s.wx == 'sun' ? (s.night ? moon(x, y, 8.5, '#18233f') : sun(x, y, 7.5)) : `<circle cx="${x}" cy="${y}" r="7.5" fill="#fff4d6" opacity=".9"/>` + cloud(X + (s.u < .5 ? 10 : -10), Y - 16, 1, '#f3f6f8') + fall(s.wx, X + (s.u < .5 ? 10 : -10), Y - 9))
    + `<path d="M${X - R} ${Y + R}V${Y + 4}l16-9l13 11l19-17l18 16l12-9l16 9V${Y + R}z" fill="${s.night ? '#0a0f1c' : '#22303d'}"/></g>` + frame + T(X, Y + 23, (s.d[0] + s.d[1]).length > 4 ? 16.5 : 18, `${s.d[0]} <tspan fill="${GOLD}">${s.d[1]}일</tspan>`, '#fff', 500, 'letter-spacing="-.4"');
}
// 나: 하루의 고리. 위의 반은 낮, 아래의 반은 밤이고 해나 달이 그 위를 돈다. 가운데에 달과 날
function B(s) {
  const q = R - 6, ang = s.night ? 180 * s.u : 180 + 180 * s.u, [x, y] = P(X, Y, q, ang);
  return `<circle cx="${X}" cy="${Y}" r="${R}" fill="#151a21"/><path d="M${X - q} ${Y}A${q} ${q} 0 0 1 ${X + q} ${Y}" stroke="#6ba3d4" stroke-width="11" fill="none"/><path d="M${X - q} ${Y}A${q} ${q} 0 0 0 ${X + q} ${Y}" stroke="#26345a" stroke-width="11" fill="none"/>` + frame
    + `<circle cx="${x}" cy="${y}" r="9.500" fill="#151a21" stroke="#f4f1e8" stroke-width="1.300"/>` + (s.night ? moon(x, y, 5.5, '#151a21') : `<circle cx="${x}" cy="${y}" r="5.500" fill="#ffe3a0"/>`)
    + T(X, Y - 10, 16, s.d[0]) + T(X, Y + 16, 28, s.d[1], GOLD) + (s.wx == 'sun' ? '' : cloud(X - 1, Y + 26, .5, '#f3f6f8'));
}
const svg = (h, k, css = '', w = 248, t = 248) => `<svg viewBox="-8 -8 ${w} ${t}" width="${w * k}" height="${t * k}" style="position:absolute;${css}">${h}</svg>`;
const shot = h => `<div class=m style="background-image:url(${uri(path.join(bg, 'yard.png'), 'image/png')})">${h}</div>`;
const col = (t, f) => `<div class=c><h3>${t}</h3><div class=z>${svg(chart(1) + f(STATE.late), 2.05, 'left:130px;top:10px')}</div><p>날씨와 때: 아침, 비, 밤, 눈</p><div class=y>${['morn', 'rain', 'night', 'snow'].map((k, i) => svg(f(STATE[k]), 1.7, `left:${18 + i * 186}px;top:6px`, 100, 100)).join('')}</div><p>실제 크기: 원해에서 지도와 함께 / 농장에서 지도 없이</p><div style="display:flex;gap:8px">${shot(svg(chart(1) + f(STATE.late), 1, 'left:12px;top:10px'))}${shot(svg(f(STATE.late), 1, 'left:12px;top:10px'))}</div></div>`;
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1560, height: 1130 } });
  await p.setContent(`<style>${face}*{box-sizing:border-box}body{margin:0;background:#15171c;color:#fff;font-family:P;display:flex}.c{width:780px;padding:10px 10px}h3{margin:6px 8px 10px;font-weight:500;font-size:25px}p{margin:12px 8px 6px;font-size:17px;color:#aab}.z{position:relative;height:528px;border-radius:12px;background:linear-gradient(#54697c,#39493a)}.y{position:relative;height:182px;border-radius:12px;background:#39434d}.m{position:relative;flex:1;height:272px;overflow:hidden;background-size:1560px 720px;border-radius:10px}text{font-family:P}</style>`
    + col('가. 하늘과 날짜', A) + col('나. 하루의 고리', B));
  await p.waitForTimeout(250); await p.screenshot({ path: out, type: 'jpeg', quality: 90 }); await b.close();
})();
