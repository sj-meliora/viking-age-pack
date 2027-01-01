// 날짜와 시각을 보이는 시안의 둘째 판 (#103). 쓰는 법: node ui_time2.cjs <바탕 그림의 폴더> <글꼴의 폴더> <나갈 폴더>
// 바탕은 --test=uifilm이 구운 그림이다. 화면은 게임의 단위(1560 x 720) 그대로 그린다
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [bg, fonts, out] = process.argv.slice(2);
const uri = (f, t) => `data:${t};base64,` + fs.readFileSync(f).toString('base64');
const face = ['Light', 'Regular', 'Medium'].map((w, i) => `@font-face{font-family:P;font-weight:${300 + i * 100};src:url(${uri(path.join(fonts, `IBMPlexSansKR-${w}.ttf`), 'font/ttf')})}`).join('');
const pic = Object.fromEntries(['yard', 'snow', 'title-night', 'title'].map(n => [n, uri(path.join(bg, n + '.png'), 'image/png')]));
const at = (css, h) => `<div style="position:absolute;${css}">${h}</div>`;
const scr = (n, dim, h) => `<div class=s style="background-image:${dim}url(${pic[n]})">${h}</div>`;
const SE = ['겨울', '겨울', '봄', '봄', '봄', '여름', '여름', '여름', '가을', '가을', '가을', '겨울'];
const chev = n => `<svg width="${10 + n * 12}" height="22" viewBox="0 0 ${10 + n * 12} 22" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">${[...Array(n)].map((_, k) => `<path d="M${4 + k * 12} 3l8 8-8 8"/>`).join('')}</svg>`;
const menu = at('left:76px;top:70px;font-size:28px;line-height:74px;color:#fffc', '설정<br>메인 화면으로');
const jumps = css => at(css, ['다음 날', '다음 달', '다음 소집'].map((t, i) => `<span class=j>${t}${chev(i + 1)}</span>`).join(''));

// 가. 재생 막대: 한 해가 한 줄이고 오늘이 재생 위치다. 앞에 올 일이 점으로 보인다
const bar = (m, d, when, n) => {
  const L = 76, W = 1408, u = (m - 1 + (d - 1) / 30.5) / 12, y = 612;
  return scr(n, 'linear-gradient(0deg,rgba(6,8,12,.92) 0%,rgba(6,8,12,.62) 42%,rgba(6,8,12,.5) 100%),', menu +
    at(`left:${L}px;top:430px`, `<div style="font-size:24px;color:#edd9a8">845년 ${SE[m - 1]}</div><div style="font-size:84px;font-weight:300;line-height:104px;letter-spacing:-.01em">${m}월 ${d}일<span style="font-size:28px;font-weight:400;color:#fffb;margin-left:28px;letter-spacing:0">${when}</span></div>`) +
    jumps(`right:76px;top:512px;display:flex;gap:44px`) +
    at(`left:${L}px;top:${y}px;width:${W}px;height:3px;background:#ffffff40;border-radius:2px`, '') + at(`left:${L}px;top:${y}px;width:${W * u}px;height:3px;background:#fff;border-radius:2px`, '') +
    at(`left:${L + W * u - 8}px;top:${y - 7}px;width:17px;height:17px;border-radius:50%;background:#fff;box-shadow:0 0 14px #000a`, '') +
    SE.map((_, i) => at(`left:${L + W * i / 12}px;top:${y + 22}px;width:${W / 12}px;text-align:center;font-size:19px;color:${i == m - 1 ? '#fff' : '#ffffff70'}`, `${i + 1}월`)).join('') +
    [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map(i => at(`left:${L + W * i / 12 - 1}px;top:${y - 3}px;width:2px;height:9px;background:#0009`, '')).join(''));
};
// 나. 달력 넘기기: 이번 달이 가운데에 크고, 앞뒤의 달이 옆에 옅게 있다
const wheel = (m, d, when, n) => {
  const g = (k, s, a, x) => at(`left:${780 + x - 200}px;top:${300 - s * .62}px;width:400px;text-align:center;font-size:${s}px;font-weight:300;color:rgba(255,255,255,${a})`, `${(m - 1 + k + 12) % 12 + 1}월`);
  return scr(n, 'linear-gradient(rgba(6,8,12,.7),rgba(6,8,12,.7)),', menu + at('left:580px;width:400px;top:150px;text-align:center;font-size:24px;color:#edd9a8', `845년 ${SE[m - 1]}`) +
    g(-2, 34, .2, -480) + g(-1, 50, .42, -270) + g(0, 118, 1, 0) + g(1, 50, .42, 270) + g(2, 34, .2, 480) +
    at('left:380px;width:800px;top:386px;display:flex;justify-content:center;align-items:baseline;gap:34px', [-3, -2, -1, 0, 1, 2, 3].map(k => `<span style="font-size:${k ? 24 : 38}px;color:rgba(255,255,255,${k ? .62 - Math.abs(k) * .15 : 1})">${d + k}${k ? '' : '일'}</span>`).join('')) +
    at('left:580px;width:400px;top:452px;text-align:center;font-size:24px;color:#fffb', when) + jumps('left:380px;width:800px;top:560px;display:flex;justify-content:center;gap:56px'));
};
// 다. 표제: 글만 둔다
const head = (m, d, when, n) => scr(n, 'linear-gradient(90deg,rgba(6,8,12,.35),rgba(6,8,12,.82) 75%),', menu +
  at('right:76px;top:196px;text-align:right', `<div style="font-size:26px;color:#edd9a8">845년 ${SE[m - 1]}</div><div style="font-size:112px;font-weight:300;line-height:136px;letter-spacing:-.02em">${m}월 ${d}일</div><div style="font-size:28px;color:#fffc">${when}</div>`) +
  jumps('right:76px;top:556px;display:flex;gap:48px'));
const css = `${face}*{box-sizing:border-box}body{margin:0;background:#15171c;color:#fff;font-family:P;font-weight:400}.s{position:relative;width:1560px;height:720px;overflow:hidden;background-size:cover}.j{display:inline-flex;align-items:center;gap:12px;font-size:25px;color:#fffffff0}h4{margin:0;padding:16px 10px 12px;font:500 30px P}`;
(async () => {
  const b = await chromium.launch();
  for (const [f, t, d] of [['a', '가. 한 해를 재생 막대로', bar], ['b', '나. 달력 넘기기', wheel], ['c', '다. 글만', head]]) {
    const p = await b.newPage({ viewport: { width: 1560, height: 1524 } });
    await p.setContent(`<style>${css}</style><h4>${t}</h4>${d(8, 14, '늦은 오후', 'yard')}<div style="height:10px"></div>${d(1, 19, '깊은 밤', 'title-night')}`);
    await p.waitForTimeout(250); await p.screenshot({ path: path.join(out, `ui-time2-${f}.jpg`), type: 'jpeg', quality: 88 }); await p.close();
  }
  await b.close();
})();
