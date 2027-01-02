// 미니맵을 시계의 문자판으로 보고 날짜, 때, 날씨를 합친 넷째 시안: 하늘과 날짜 창에 시각을 더하는 방법 셋 (#103). 쓰는 법: node ui_dial4.cjs <바탕 그림의 폴더> <글꼴의 폴더> <동그란 지도 그림> <나갈 그림>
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
const R = 37, X = 41, Y = 41;
// 때: u는 0(해 뜰 때)~1(해 질 때). 밤이면 달의 길이다. wx: sun, cloud, rain, snow
const STATE = { late: { h: 16.5, u: .76, wx: 'sun', d: ['8월', '14'] }, morn: { h: 7.5, u: .2, wx: 'sun', d: ['8월', '15'] }, rain: { h: 10, u: .3, wx: 'rain', d: ['9월', '3'] }, night: { h: 23, u: .42, night: 1, wx: 'sun', d: ['8월', '14'] }, snow: { h: 14, u: .68, wx: 'snow', d: ['12월', '21'] } };
const SKY = s => s.night ? ['#0e1730', '#3a4d76'] : s.wx != 'sun' ? ['#8795a3', '#c3ccd2'] : s.u > .7 ? ['#5f93c4', '#f3c98c'] : ['#5b9bd6', '#cfe3ee'];
const fall = (wx, x, y) => wx == 'rain' ? [-12, 0, 12].map((d, i) => `<path d="M${x + d + 2} ${y + (i % 2) * 3}l-3 8" stroke="#dbe9f5" stroke-width="2.200" stroke-linecap="round"/>`).join('') : wx == 'snow' ? [-12, 0, 12].map((d, i) => `<circle cx="${x + d}" cy="${y + 4 + (i % 2) * 5}" r="2.200" fill="#fff"/>`).join('') : '';
const frame = `<circle cx="${X}" cy="${Y}" r="${R}" fill="none" stroke="${INK}" stroke-width="8"/><circle cx="${X}" cy="${Y}" r="${R}" fill="none" stroke="#f4f1e8" stroke-width="2.600"/>`;
const SUN = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r * 1.75}" fill="#ffe2a0" opacity=".25"/>` + [...Array(16)].map((_, i) => `<path d="M${P(x, y, r * (i % 2 ? 1.3 : 1.48), i * 22.5)}L${P(x, y, r * .95, i * 22.5 - 9)}L${P(x, y, r * .95, i * 22.5 + 9)}z" fill="#f6c566"/>`).join('') + `<circle cx="${x}" cy="${y}" r="${r}" fill="#ffdf94" stroke="#e9ad4b" stroke-width="1"/>`;
const MOON = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r * 1.5}" fill="#dfe6ff" opacity=".14"/><circle cx="${x}" cy="${y}" r="${r}" fill="#f3efe2"/>` + [[-.35, -.25, .26], [.3, .1, .32], [-.15, .45, .2], [.25, -.5, .14]].map(([a, b, c]) => `<circle cx="${x + a * r}" cy="${y + b * r}" r="${c * r}" fill="#cfc9b8"/>`).join('');
// 하늘과 그 위의 해, 달, 구름. top은 한가운데에서 가장 높이 뜬 자리, low는 뜨고 지는 자리
function heaven(s, r, top, low, half) {
  const id = 'a' + n++, [a, b] = SKY(s), t = (1 - s.u) * Math.PI, x = X + Math.cos(t) * half, y = Y + low - Math.sin(t) * (low - top), side = s.u < .5 ? 9 : -9;
  return `<defs>${grad(id, a, b)}<clipPath id="c${id}"><circle cx="${X}" cy="${Y}" r="${R}"/></clipPath></defs><g clip-path="url(#c${id})"><rect x="${X - R}" y="${Y - R}" width="${R * 2}" height="${R * 2}" fill="url(#${id})"/>`
    + (s.night ? [[-25, -14], [-14, -27], [20, -22], [28, -6], [4, -31], [-29, 2]].map(([p, q], i) => `<circle cx="${X + p}" cy="${Y + q}" r="${i % 2 ? 1.1 : 1.6}" fill="#f0d9a0"/>`).join('') + MOON(x, y, r) : SUN(x, y, r))
    + (s.wx == 'sun' ? '' : cloud(x + side, y + 9, .95, '#f6f8fa') + fall(s.wx, x + side, y + 18));
}
const say = h => `${h < 6 ? '새벽' : h < 12 ? '오전' : h < 18 ? '오후' : '밤'} ${(Math.floor(h) + 11) % 12 + 1}시`;
const day = s => `${s.d[0].slice(0, -1)}.${s.d[1]}`;
const win = (s, y = 20, h = 23, f = 17) => `<rect x="${X - 26}" y="${Y + y}" width="52" height="${h}" rx="6" fill="#f4f1e8" stroke="${INK}" stroke-width="2.500"/>` + T(X, Y + y + 17.5, f, day(s), '#1b1e24');
// 가: 날짜 창 밑에 시각의 창을 하나 더 낸다
const A = s => heaven(s, 14.5, -9, 12, 19) + '</g>' + frame + `<rect x="${X - 34}" y="${Y + 20}" width="68" height="43" rx="7" fill="#f4f1e8" stroke="${INK}" stroke-width="2.500"/><rect x="${X - 34}" y="${Y + 42}" width="68" height="21" rx="6" fill="#1b2230"/>` + T(X, Y + 37.5, 17, day(s), '#1b1e24') + T(X, Y + 57.5, 14.5, say(s.h), GOLD);
// 나: 시침과 분침. 오전과 오후는 해와 달이 말해 준다
const hand = (a, r, w) => { const [x, y] = P(X, Y, r, a - 90), [p, q] = P(X, Y, -6, a - 90); return `<path d="M${p} ${q}L${x} ${y}" stroke="${INK}" stroke-width="${w + 2.4}" stroke-linecap="round"/><path d="M${p} ${q}L${x} ${y}" stroke="#fffdf4" stroke-width="${w}" stroke-linecap="round"/>`; };
const B = s => heaven(s, 14.5, -9, 12, 19) + '</g>' + ticks(X, Y, R - 3, 5, 12, -1, '#ffffffdd') + frame + win(s) + hand(s.h * 30, 19, 3.6) + hand(s.h * 360, 29, 2.2) + `<circle cx="${X}" cy="${Y}" r="3.400" fill="#fffdf4" stroke="${INK}" stroke-width="1.200"/>`;
// 다: 테두리가 하루 24시간이고 금빛 바늘이 한 바퀴 돈다. 위가 한낮, 아래가 한밤
const C = s => { const a = (s.h / 24) * 360 + 90, [x, y] = P(X, Y, R + 1, a), W = R + 2; return heaven(s, 13, -8, 11, 17) + '</g>' + `<circle cx="${X}" cy="${Y}" r="${W}" fill="none" stroke="#12161d" stroke-width="11"/><path d="M${P(X, Y, W, 180)}A${W} ${W} 0 0 1 ${P(X, Y, W, 0)}" fill="none" stroke="#3f5f80" stroke-width="7"/><circle cx="${X}" cy="${Y}" r="${W + 5}" fill="none" stroke="#f4f1e8" stroke-width="1.800"/><circle cx="${X}" cy="${Y}" r="${W - 5}" fill="none" stroke="#f4f1e8" stroke-width="1.200"/>` + ticks(X, Y, W + 3, 6, 24, -1, '#ffffffaa') + win(s, 22) + `<path d="M${P(X, Y, W - 10, a)}L${P(X, Y, W + 6, a - 7)}L${P(X, Y, W + 6, a + 7)}z" fill="#ffd27a" stroke="${INK}" stroke-width="1.500"/>`; };
const svg = (h, k, css = '', w = 248, t = 248) => `<svg viewBox="-8 -8 ${w} ${t}" width="${w * k}" height="${t * k}" style="position:absolute;${css}">${h}</svg>`;
const shot = h => `<div class=m style="background-image:url(${uri(path.join(bg, 'yard.png'), 'image/png')})">${h}</div>`;
const col = (t, f) => `<div class=c><h3>${t}</h3><div class=z>${svg(chart(1) + f(STATE.late), 1.95, 'left:10px;top:24px')}</div><p>날씨와 때: 아침, 비, 밤, 눈 (위는 오후 4시 반)</p><div class=y>${['morn', 'rain', 'night', 'snow'].map((k, i) => svg(f(STATE[k]), 1.28, `left:${6 + i * 124}px;top:14px`, 96, 118)).join('')}</div><p>실제 크기: 원해에서 지도와 함께 / 농장에서 지도 없이</p><div style="display:flex;gap:8px">${shot(svg(chart(1) + f(STATE.late), 1, 'left:12px;top:10px'))}${shot(svg(f(STATE.late), 1, 'left:12px;top:10px'))}</div></div>`;
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1560, height: 1130 } });
  await p.setContent(`<style>${face}*{box-sizing:border-box}body{margin:0;background:#15171c;color:#fff;font-family:P;display:flex}.c{width:520px;padding:10px 10px}h3{margin:6px 8px 10px;font-weight:500;font-size:25px}p{margin:12px 8px 6px;font-size:17px;color:#aab}.z{position:relative;height:528px;border-radius:12px;background:linear-gradient(#54697c,#39493a)}.y{position:relative;height:182px;border-radius:12px;background:#39434d}.m{position:relative;flex:1;height:272px;overflow:hidden;background-size:1560px 720px;border-radius:10px}text{font-family:P}</style>`
    + col('가. 시각의 창을 하나 더', A) + col('나. 시침과 분침', B) + col('다. 24시간 테두리', C));
  await p.waitForTimeout(250); await p.screenshot({ path: out, type: 'jpeg', quality: 90 }); await b.close();
})();
