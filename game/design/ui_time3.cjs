// 시간 화면의 셋째 판 (#103): 놀 때, 멈췄을 때, 감을 때를 따로 그린다. 쓰는 법: node ui_time3.cjs <바탕 그림의 폴더> <글꼴의 폴더> <나갈 그림>
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [bg, fonts, out] = process.argv.slice(2);
const uri = (f, t) => `data:${t};base64,` + fs.readFileSync(f).toString('base64');
const face = ['Light', 'Regular', 'Medium'].map((w, i) => `@font-face{font-family:P;font-weight:${300 + i * 100};src:url(${uri(path.join(fonts, `IBMPlexSansKR-${w}.ttf`), 'font/ttf')})}`).join('');
const pic = n => uri(path.join(bg, n + '.png'), 'image/png');
const at = (css, h) => `<div style="position:absolute;${css}">${h}</div>`;
const scr = (t, n, dim, h) => `<h4>${t}</h4><div class=s style="background-image:${dim}url(${pic(n)})">${h}</div>`;
const chev = n => `<svg width="${10 + n * 12}" height="22" viewBox="0 0 ${10 + n * 12} 22" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">${[...Array(n)].map((_, k) => `<path d="M${4 + k * 12} 3l8 8-8 8"/>`).join('')}</svg>`;
const mon = (t, s, a, x) => at(`left:${780 + x - 250}px;top:${150 - s * .66}px;width:500px;text-align:center;font-size:${s}px;font-weight:300;color:rgba(255,255,255,${a})`, t);
const body = scr('놀 때: 날이 밝으면 몇 초 떴다 사라진다', 'title', '', at('left:0;width:1560px;top:190px;text-align:center;text-shadow:0 1px 14px #000b,0 0 3px #0008', `<div style="font-size:46px;font-weight:300;letter-spacing:.1em">8월 14일</div><div style="font-size:23px;letter-spacing:.08em;color:#f3e3bd;margin-top:6px">845년 여름</div>`))
  + scr('멈췄을 때: 오늘과 다음에 올 일, 감을 곳', 'yard', 'linear-gradient(90deg,rgba(6,8,12,.45),rgba(6,8,12,.84) 75%),', at('left:76px;top:70px;font-size:28px;line-height:74px;color:#fffc', '설정<br>메인 화면으로') +
    at('right:76px;top:170px;text-align:right', `<div style="font-size:26px;color:#edd9a8">845년 여름</div><div style="font-size:112px;font-weight:300;line-height:136px;letter-spacing:-.02em">8월 14일</div><div style="font-size:28px;color:#fffc">늦은 오후</div>`) +
    at('right:76px;top:470px;width:330px', [['다음 날', '', 1], ['다음 달', '9월', 2], ['보리 수확', '23일 뒤', 3]].map(([a, b, n]) => `<div style="display:flex;align-items:center;height:66px;font-size:27px;border-top:1px solid #ffffff26"><span style="flex:1">${a}</span><span style="color:#ffffff8c;font-size:22px;margin-right:20px">${b}</span><span style="width:46px;text-align:right">${chev(n)}</span></div>`).join('')))
  + scr('감을 때: 풍경이 바뀌는 동안 달이 흘러간다', 'snow', 'linear-gradient(180deg,rgba(6,8,12,.62),rgba(6,8,12,0) 46%),', mon('10월', 30, .28, -470) + mon('11월', 46, .55, -265) + mon('12월', 96, 1, 0) + mon('1월', 46, .55, 265) + mon('2월', 30, .28, 470) +
    at('left:0;width:1560px;top:212px;text-align:center;font-size:24px;color:#f3e3bd;text-shadow:0 1px 10px #000c', '845년 겨울') + at('left:0;width:1560px;top:636px;text-align:center;font-size:25px;text-shadow:0 1px 10px #000c,0 0 4px #000a', '화면을 누르면 멈춥니다'));
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1560, height: 2352 } });
  await p.setContent(`<style>${face}*{box-sizing:border-box}body{margin:0;background:#15171c;color:#fff;font-family:P;font-weight:400}.s{position:relative;width:1560px;height:720px;overflow:hidden;background-size:cover}h4{margin:0;height:64px;padding:12px 12px;font:500 30px P}</style>${body}`);
  await p.waitForTimeout(250); await p.screenshot({ path: out, type: 'jpeg', quality: 88 }); await b.close();
})();
