// 메인 화면의 "시작하기" 버튼과 로딩 아이콘의 시안 (#100). 쓰는 법: node ui_start.cjs <바탕 그림의 폴더> <글꼴의 폴더> <나갈 그림>
// 바탕은 --test=uifilm이 구운 title-night.png, title-snow.png다. 그림은 게임의 단위(높이 720)로 그린다
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [bg, fonts, out] = process.argv.slice(2);
const uri = (f, t) => `data:${t};base64,` + fs.readFileSync(f).toString('base64');
const S = (d, w = 1.5, extra = '') => `<path d="${d}" fill="none" stroke="#fff" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" ${extra}/>`;
// 48 x 48: 뱃머리와 고물이 말려 올라간 배, 바람을 안은 돛, 물결 한 줄
const ship = S('M5 24.5c-1.8-.6-2-3.2 0-3.7 1.6-.3 2.700 .9 2.600 2.400C7.400 28.500 11 34 17 35.500h14c6-1.500 9.600-7 9.400-12.300-.1-1.500 1-2.700 2.600-2.400 2 .5 1.800 3.100 0 3.700')
  + S('M9.500 30.200c4 1.500 9 2.200 14.500 2.200s10.500-.7 14.500-2.200', 1.1) + S('M24 7.500v24.500') + S('M14.500 10.500h19') +
  S('M15.500 10.500c-1.900 5-1.900 10.500 0 15.500 5.500 1.800 11.500 1.800 17 0 1.900-5 1.900-10.500 0-15.500') + S('M19.700 10.500c-1 5.300-1 11 0 16.600M28.300 10.500c1 5.300 1 11 0 16.600', 1) + S('M10 40.500c2.300-1.600 4.700-1.600 7 0s4.700 1.600 7 0 4.700-1.600 7 0 4.700 1.600 7 0', 1.1);
const axes = [1, -1].map(m => `<g transform="translate(24 24) scale(${m} 1) rotate(45)">` + S('M0-16.500V18') + S('M0-14.500c3-.3 5.500-1.700 8.200-4.200 1.500 4.700 1.500 9.700 0 14.400C5.500-6.700 3-8 0-8.300') + '</g>').join('');
// 둥근 방패: 가운데의 쇠 덮개에서 테두리로 휘어 나가는 여덟 갈래. 하나 걸러 옅게 칠해서, 돌아가는 것이 보인다
const at = (r, a) => `${(24 + r * Math.cos(a)).toFixed(2)} ${(24 + r * Math.sin(a)).toFixed(2)}`;
const shield = [0, 2, 4, 6].map(i => { const a = i * Math.PI / 4, b = a + Math.PI / 4, w = .38; return `<path d="M${at(6.500, a)}Q${at(12, a + .02)} ${at(17.500, a + w)}A17.500 17.500 0 0 1 ${at(17.500, b + w)}Q${at(12, b + .02)} ${at(6.500, b)}A6.500 6.500 0 0 0 ${at(6.500, a)}Z" fill="#fff" fill-opacity=".34" stroke="#fff" stroke-width="1" stroke-linejoin="round"/>`; }).join('')
  + S('M24 5a19 19 0 1 0 .01 0', 1.8) + S('M24 17.500a6.500 6.500 0 1 0 .01 0', 1.5) + '<circle cx="24" cy="24" r="3" fill="#fff"/>';
const svg = (g, s) => `<svg width="${s}" height="${s}" viewBox="0 0 48 48">${g}</svg>`;
const ring = (r, g, i) => `<span style="width:${r}px;height:${r}px;border-radius:50%;border:1.5px solid rgba(255,255,255,.55);background:rgba(8,10,14,.28);display:grid;place-items:center">${svg(g, i)}</span>`;
const old = `<b style="font:700 46px P">시작하기</b><span style="width:148px;height:148px;border-radius:50%;border:3px solid #fffb;background:#12141a99;display:grid;place-items:center"><svg width="74" height="74" viewBox="0 0 24 24" fill="#fff"><path d="M6 4.500h12V13H6zM11 2.500h1.800V16H11zM3 15.500h18l-1.400 2.900-3 1.900-4.600.5-4.600-.5-3-1.900z"/></svg></span>`;
const t = (w, s, l) => `<span style="font:${w} ${s}px P;letter-spacing:${l}em;margin-right:-${l}em">시작하기</span>`;
const V = [['지금', old], ['가. 가는 고리와 선으로 그린 배', t(400, 34, .12) + ring(112, ship, 66)], ['나. 글자와 금빛 선', `<span style="text-align:right">${t(400, 38, .16)}<i style="display:block;height:1.5px;margin-top:14px;width:230px;background:linear-gradient(90deg,transparent,#edd9a8)"></i></span>`], ['다. 로고의 도끼', t(400, 34, .12) + ring(112, axes, 62)]];
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1640, height: 1290 } });
  const face = w => `@font-face{font-family:P;font-weight:${{ Regular: 400, Medium: 500, Bold: 700 }[w]};src:url(${uri(path.join(fonts, `IBMPlexSansKR-${w}.ttf`), 'font/ttf')})}`;
  const B = ['title-night.png', 'title-snow.png'].map(f => uri(path.join(bg, f), 'image/png'));
  await p.setContent(`<style>${face('Regular')}${face('Medium')}${face('Bold')}body{margin:0;background:#15171c;color:#fff;font-family:P}.c{position:relative;width:800px;height:270px;overflow:hidden;background-size:1560px 720px;background-position:right bottom}
  .c:before{content:"";position:absolute;inset:0;background:radial-gradient(ellipse 700px 330px at 100% 75%,rgba(0,0,0,.62),transparent)}.s{position:absolute;right:60px;bottom:56px;display:flex;align-items:center;gap:26px;text-shadow:0 1px 8px #000a}h4{margin:0;padding:12px 0 8px;font:500 22px P}</style>
  <div style="display:grid;grid-template-columns:800px 800px;gap:0 20px;padding:10px">${V.map(v => `<div style="grid-column:1/3"><h4>${v[0]}</h4></div>` + B.map(u => `<div class=c style="background-image:url(${u})"><div class=s>${v[1]}</div></div>`).join('')).join('')}</div>`);
  await p.waitForTimeout(300);
  await p.screenshot({ path: out, type: 'jpeg', quality: 88 });
  // 게임에 넣을 그림: 흰 선만, 투명한 바탕
  for (const [n, g] of [['ship', ship], ['shield', shield]]) {
    await p.setViewportSize({ width: 256, height: 256 });
    await p.setContent(`<body style="margin:0;background:transparent">${svg(g, 256)}`);
    await p.screenshot({ path: path.join(path.dirname(out), `icon-${n}.png`), omitBackground: true });
  }
  await b.close();
})();
