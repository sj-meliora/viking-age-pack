// 게임의 제목 "노르베그의 후예"의 글자를 획마다 직접 그린다 (#100). 나무나 돌에 칼로 새긴 룬처럼 곧은 획과 비스듬히 잘린 끝만 쓴다.
// 쓰는 법: require('./title_art.cjs').svg('knife', 높이, '#fff')  → SVG 글. 명령줄: node title_art.cjs knife > title.svg
// 모양: knife(가늘고 넓게), stone(획의 끝이 벌어짐), blade(도톰하게)
const STYLE = { knife: { w: 7, cut: .55, flare: 0, gap: 34 }, stone: { w: 9.5, cut: .35, flare: .34, gap: 32 }, blade: { w: 11.5, cut: .55, flare: 0, gap: 28 } };
// 한 글자의 획. v: [x, 위, 아래], h: [y, 왼쪽, 오른쪽], o: [가운데 x, 가운데 y, 가로 반지름, 세로 반지름]. 글자의 크기는 100 × 108.
// 획의 두 끝: f는 비스듬히 자른 끝, c는 다른 획과 만나는 모서리, t는 다른 획의 가운데에 닿는 끝
const GLYPH = {
  노: { v: [[18, 4, 42, 'fc'], [50, 58, 90, 'ft']], h: [[42, 18, 86, 'cf'], [90, 0, 100, 'ff']] },
  르: { v: [[84, 4, 27, 'cc'], [17, 27, 50, 'cc']], h: [[4, 14, 84, 'fc'], [27, 17, 84, 'cc'], [50, 17, 88, 'cf'], [90, 0, 100, 'ff']] },
  베: { v: [[6, 6, 84, 'fc'], [42, 6, 84, 'fc'], [70, 6, 98, 'ff'], [94, 0, 108, 'ff']], h: [[42, 6, 42, 'tt'], [84, 6, 42, 'cc'], [50, 55, 70, 'ft']] },
  그: { v: [[84, 8, 62, 'cf']], h: [[8, 13, 84, 'fc'], [90, 0, 100, 'ff']] },
  의: { v: [[93, 0, 108, 'ff']], h: [[86, 2, 74, 'ff']], o: [[38, 34, 27, 30]] },
  후: { v: [[50, 80, 108, 'tf']], h: [[0, 36, 64, 'ff'], [18, 12, 88, 'ff'], [80, 0, 100, 'ff']], o: [[50, 48, 24, 19]] },
  예: { v: [[70, 6, 98, 'ff'], [94, 0, 108, 'ff']], h: [[40, 44, 70, 'tt'], [66, 44, 70, 'tt']], o: [[23, 53, 23, 33]] },
};
function strokes(g, { w, cut, flare }, dx) {
  const r = w / 2, k = r * cut, e = r * flare, f = n => n.toFixed(2), P = l => 'M' + l.map(([x, y]) => `${f(x + dx)} ${f(y)}`).join('L') + 'Z';
  let d = ''; // 획마다 따로 칠한다. 한 길로 묶으면 겹친 자리가 비어 보인다
  // 한 끝의 두 점 [자른 쪽이 물러난 점, 나온 점]. m은 끝이 향하는 쪽(-1 또는 1), t는 획을 가로지르는 쪽
  const tip = (at, m, kind) => kind === 'f' ? [at + m * r, k, e] : [at + (kind === 'c' ? m * r : 0), 0, 0];
  const bar = (c, a, b, ends, put) => {
    const [p, pk, pe] = tip(a, -1, ends[0]), [q, qk, qe] = tip(b, 1, ends[1]), L = Math.min(10, (q - p) / 3);
    d += '<path d="' + P([put(c - r - pe, p + pk), put(c - r, p + L), put(c - r, q - L), put(c - r - qe, q + qk), put(c + r + qe, q - qk), put(c + r, q - L), put(c + r, p + L), put(c + r + pe, p - pk)]) + '"/>';
  };
  for (const [x, a, b, z] of g.v || []) bar(x, a, b, z, (c, l) => [c, l]);
  for (const [y, a, b, z] of g.h || []) bar(y, a, b, z, (c, l) => [l, c]);
  // 이응: 위아래가 뾰족하고 옆이 곧은 여섯모
  const hex = (x, y, a, b) => P([[x, y - b], [x + a, y - b * .42], [x + a, y + b * .42], [x, y + b], [x - a, y + b * .42], [x - a, y - b * .42]]);
  for (const [x, y, p, q] of g.o || []) d += `<path fill-rule="evenodd" d="${hex(x, y, p, q)}${hex(x, y, p - w, q - w * 1.18)}"/>`;
  return d;
}
function svg(style, height, color, text = '노르베그의 후예') {
  const st = STYLE[style]; let x = 12, d = '';
  for (const c of text) { if (c === ' ') { x += 46; continue; } d += strokes(GLYPH[c], st, x); x += 100 + st.gap; }
  const W = x - st.gap + 12, H = 136;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -14 ${W} ${H}" height="${height}" width="${(height * W / H).toFixed(1)}"><g fill="${color}">${d}</g></svg>`;
}
module.exports = { svg, STYLE };
if (require.main === module) console.log(svg(process.argv[2] || 'knife', 136, '#fff'));
