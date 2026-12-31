// 메인 화면과 놀이 화면의 시안 셋씩, 그리고 화면의 흐름을 실제 게임 화면 위에 그린다 (#98).
//
// 쓰는 법: node game/design/ui_options.cjs <바탕 폴더> <글꼴 폴더> <나갈 폴더> [그림의 이름,...]
//   바탕 폴더: SCREEN=1560x720 sh tools/godot.sh --fixed-fps 30 -- --test=uifilm --who=wife --out=<바탕 폴더>
//   글꼴 폴더: Google Fonts의 GowunBatang-Regular.ttf, GowunBatang-Bold.ttf, IBMPlexSansKR-Light, -Medium, -Bold.ttf, BlackHanSans-Regular.ttf, GasoekOne-Regular.ttf (모두 SIL OFL 1.1)
// 화면의 비율은 S24+(3120 × 1440)와 같다. 단위는 게임과 같이 높이가 720이다. 1 mm는 약 10.4 단위다.
const fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const [bg, fonts, out] = process.argv.slice(2);
const UI = path.join(__dirname, '..', '..', 'pipeline', 'results', 'ui');
const uri = (p, t) => `data:${t};base64,${fs.readFileSync(p).toString('base64')}`;
const shot = n => uri(path.join(bg, n + '.png'), 'image/png');
const NAME = '피요르드의 집'; // 자리를 보이려는 임시 이름. 사용자가 고른다

// 한 가지 색으로 그린 아이콘 (24 × 24)
const ICON = {
  pause: '<path d="M7 5h3.4v14H7zM13.6 5H17v14h-3.4z"/>',
  gear: '<path fill-rule="evenodd" d="M10.3 2h3.4l.5 2.7 1.7.7 2.3-1.6 2.4 2.4-1.6 2.3.7 1.7 2.7.5v3.4l-2.7.5-.7 1.7 1.6 2.3-2.4 2.4-2.3-1.6-1.7.7-.5 2.7h-3.4l-.5-2.7-1.7-.7-2.3 1.6-2.4-2.4 1.6-2.3-.7-1.7-2.7-.5v-3.4l2.7-.5.7-1.7-1.6-2.3 2.4-2.4 2.3 1.6 1.7-.7zM12 8.4a3.6 3.6 0 100 7.2 3.6 3.6 0 000-7.2z"/>',
  talk: '<path d="M4 4h16v11.5h-8.6L6.6 20v-4.5H4z"/>',
  fish: '<path d="M2.5 12c3-4.6 9-5.6 14-1.6L21.5 7v10l-5-3.4c-5 4-11 3-14-1.6z"/>',
  sail: '<path d="M11 2.5h1.8v2H18v8.5h-5.2v2.5H21c-1.2 3.6-3.2 5-9 5s-7.8-1.4-9-5h8V13H6V4.5h5z"/>',
};
ICON.back = '<path d="M10.5 5v4.2h4.2a5.3 5.3 0 010 10.6H7v-2.9h7.7a2.4 2.4 0 000-4.8h-4.2v4.2L3.5 10.6z"/>';
const icon = (n, s, c) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="${c}" style="flex:none;display:block">${ICON[n]}</svg>`;
const at = (css, html) => `<div style="position:absolute;${css}">${html}</div>`;
const screen = (name, over) => `<div class="screen"><img src="${shot(name)}">${over}</div>`;

// ---- 메인 화면
const titles = {
  '가. 풍경만': screen('title',
    at('left:0;top:0;width:100%;height:46%;background:linear-gradient(#0a0c1899,#0a0c1800)', '') +
    at('left:86px;top:64px', `<div class="name" style="font-size:78px">${NAME}</div>`) +
    at('left:0;right:0;bottom:44px;text-align:center', '<span class="soft" style="font-size:27px">화면을 누르면 이어서 시작해요</span>') +
    at('right:48px;top:40px;opacity:.85;filter:drop-shadow(0 1px 4px #000a)', icon('gear', 44, '#fff'))),
  '나. 글자 차림표': screen('title',
    at('right:0;top:0;width:52%;height:100%;background:linear-gradient(270deg,#080a12d9,#080a1299 45%,#080a1200)', '') +
    at('right:96px;top:92px;text-align:right', `<div class="name" style="font-size:72px">${NAME}</div>
      <div class="list"><b>이어하기</b><i>여름 저녁, 선착장</i><p>새로 시작</p><p>설정</p><p>끝내기</p></div>`)),
  '다. 나무 간판': screen('title',
    at('right:84px;top:44px;width:476px;height:632px', `<div class="wood"><div class="name dark" style="font-size:50px;margin:8px 0 22px">${NAME}</div>
      <div class="plank red">이어하기</div><div class="plank">새로 시작</div><div class="plank">설정</div><div class="plank">끝내기</div></div>`)),
};

// ---- 놀이 화면: 가만히 있을 때, 할 일이 있을 때, 원해
const stick = {
  '나': at('left:140px;bottom:122px', '<div class="ring"><div class="knob"></div></div>'),
  '다': at('left:140px;bottom:122px', '<div class="ring bone"><div class="knob bone"></div></div>'),
};
const act = {
  '가': (n, l) => l.map((t, i) => at(`right:60px;bottom:${81 + i * 112}px`, `<div class="bare">${t[1]}${icon(t[0], 40, '#fff')}</div>`)).join('') +
    (n ? at(`right:60px;bottom:${81 + l.length * 112}px`, `<div class="who">${n}</div>`) : ''),
  '나': (n, l) => l.map((t, i) => at(`right:60px;bottom:${81 + i * 112}px`, `<div class="pill ${i ? 'two' : ''}">${t[1]}</div>`)).join('') +
    (n ? at(`right:60px;width:226px;text-align:center;bottom:${81 + l.length * 112}px`, `<span class="who plate">${n}</span>`) : ''),
  '다': (n, l) => l.map((t, i) => at(`right:60px;bottom:${81 + i * 112}px`, `<div class="tag"><span class="disc">${icon(t[0], 52, '#3b2618')}</span>${t[1]}</div>`)).join('') +
    (n ? at(`right:60px;width:270px;text-align:center;bottom:${84 + l.length * 112}px`, `<span class="who paper">${n}</span>`) : ''),
};
const menu = {
  '가': at('right:48px;top:36px;opacity:.6;filter:drop-shadow(0 1px 3px #000c)', icon('pause', 44, '#fff')),
  '나': at('right:40px;top:32px', `<div class="round">${icon('pause', 38, '#fff')}</div>`),
  '다': at('right:40px;top:30px', `<div class="disc" style="width:82px;height:82px">${icon('pause', 42, '#3b2618')}</div>`),
};
const plays = {};
for (const [k, full] of [['가', '가. 비우기'], ['나', '나. 옅게 남기기'], ['다', '다. 나무와 뼈']]) {
  const base = (stick[k] || '');
  plays[full] = [
    ['가만히 볼 때', screen('yard', base + menu[k])],
    ['사람 곁에 갔을 때', screen('near', base + menu[k] + act[k]('아내', [['talk', '말 걸기']]))],
    ['원해', screen('sea', base + menu[k] + act[k]('', [['fish', '낚시하기'], ['sail', '돛 올리기']]))],
  ];
}

// ---- 화면의 흐름
const box = (x, y, w, t, sub, c) => at(`left:${x}px;top:${y}px;width:${w}px`, `<div class="box ${c}"><b>${t}</b><span>${sub}</span></div>`);
const flow = `<div class="flow"><svg width="1560" height="980" style="position:absolute;left:0;top:0"><defs><marker id="a" markerWidth="9" markerHeight="9" refX="7" refY="4.5" orient="auto-start-reverse"><path d="M0 0L9 4.5L0 9z" fill="#5a4a3a"/></marker></defs>
  <g stroke="#5a4a3a" stroke-width="3" fill="none" marker-end="url(#a)">
  <path d="M340 180H438"/><path d="M740 180H838"/>
  <path d="M590 250V408" marker-start="url(#a)"/><path d="M990 250V408" marker-start="url(#a)"/><path d="M840 480H742" marker-start="url(#a)"/>
  <path d="M900 408L720 252"/><path d="M1140 180H1218" marker-start="url(#a)"/><path d="M1370 250V408" marker-start="url(#a)"/>
  <path d="M990 552V668" stroke-dasharray="8 8" marker-start="url(#a)"/></g></svg>
  ${box(40, 108, 300, '켤 때의 화면', '지금은 회색 화면', 'fix')}${box(440, 108, 300, '메인 화면', '이어하기, 새로 시작, 설정, 끝내기', 'new')}${box(840, 108, 300, '놀이', '농장, 집 안, 원해', 'has')}${box(1220, 108, 300, '확대 지도', '미니맵을 눌러 엶', 'has')}
  ${box(440, 410, 300, '설정', '미니맵 (화질, 소리, 조작을 더함)', 'fix')}${box(840, 410, 300, '일시정지', '계속하기, 설정, 메인 화면으로', 'new')}${box(1220, 410, 300, '어디로 갈까요?', '원해, 대도시, 집', 'has')}
  ${box(840, 670, 300, '저절로 멈춤', '다른 앱으로 넘어가면 멈추고 저장', 'new')}
  ${at('left:40px;top:640px;width:700px', '<div class="note"><b>놀이 위에 잠깐 뜨는 것</b><br>있음: 할 일의 버튼, 이야기, 짧은 알림, 조작 안내<br>병합 전: 훈련의 버튼(#88), 자막(#87)<br>만드는 동안만: 디버그, 재기의 결과</div>')}
  ${at('left:40px;top:890px', '<div class="key"><i class="has"></i>있음 <i class="fix"></i>있지만 고칠 것 <i class="new"></i>새로 만들 것</div>')}
  ${at('left:40px;top:28px;font-size:34px;font-weight:700', '화면의 목록과 흐름')}</div>`;

const css = `
@font-face{font-family:B;src:url(${uri(path.join(fonts, 'GowunBatang-Regular.ttf'), 'font/ttf')})}
@font-face{font-family:B;font-weight:700;src:url(${uri(path.join(fonts, 'GowunBatang-Bold.ttf'), 'font/ttf')})}
@font-face{font-family:S;src:url(${uri(path.join(fonts, 'IBMPlexSansKR-Medium.ttf'), 'font/ttf')})}
${[['L','IBMPlexSansKR-Light'],['M','IBMPlexSansKR-Bold'],['K','BlackHanSans-Regular'],['G','GasoekOne-Regular']].map(([n, f]) => `@font-face{font-family:${n};src:url(${uri(path.join(fonts, f + '.ttf'), 'font/ttf')})}`).join('')}
*{box-sizing:border-box}body{margin:0;width:1560px;font-family:S;background:#f3efe6;color:#2b1d12;word-break:keep-all}
.cap{font-size:32px;padding:16px 26px}.cap b{font-family:S}.cap span{color:#75624e;margin-left:16px}
.screen{position:relative;width:1560px;height:720px;overflow:hidden}.screen img{width:1560px;height:720px;display:block}
.name{font-family:B;font-weight:700;color:#fdf6e6;letter-spacing:.02em;text-shadow:0 2px 14px #000a,0 1px 3px #0009}.name.dark{color:#3b2618;text-shadow:none;text-align:center}
.soft{color:#fff;text-shadow:0 1px 8px #000,0 0 3px #000b}
.list{margin-top:62px;font-family:B;color:#fdf6e6;font-size:36px;text-shadow:0 1px 6px #000a}.list b{display:block;font-size:46px}.list i{display:block;font:22px S;color:#e6cf9c;margin:2px 0 26px}.list p{margin:0 0 26px}
.wood{width:100%;height:100%;border:solid;border-width:50px 62px;border-image:url(${uri(path.join(UI, 'frame-farm.png'), 'image/png')}) 112 140 / 50px 62px stretch;background:#ecdcb6 padding-box;padding:20px 24px;filter:drop-shadow(0 8px 18px #0009)}
.plank{height:84px;margin:0 0 14px;border-radius:8px;border:3px solid #3b2618;background:#d8bd86;font:700 31px/76px B;text-align:center}.plank.red{background:#b02a1c;color:#fdf0d8}
.ring{width:186px;height:186px;border-radius:50%;border:2px solid #ffffff55;background:#ffffff14;display:grid;place-items:center}.knob{width:70px;height:70px;border-radius:50%;background:#ffffff66}
.ring.bone{border:7px solid #3b2618cc;background:#ecdfc033;box-shadow:inset 0 0 0 3px #ecdfc0aa}.knob.bone{width:78px;height:78px;background:#ecdfc0;border:5px solid #3b2618}
.round{width:80px;height:80px;border-radius:50%;background:#17171499;display:grid;place-items:center}
.disc{width:84px;height:84px;border-radius:50%;background:radial-gradient(#f3e8cd 55%,#dccda6);border:6px solid #3b2618;display:grid;place-items:center;box-shadow:0 3px 8px #0007}
.bare{height:98px;display:flex;align-items:center;gap:16px;color:#fff;font-size:36px;text-shadow:0 1px 6px #000,0 0 3px #000d}.bare svg{filter:drop-shadow(0 1px 3px #000c)}
.pill{height:98px;min-width:226px;padding:0 44px;border-radius:49px;background:#171714a8;border:3px solid #ffffffe0;color:#fff;font-size:35px;display:grid;place-items:center}.pill.two{border:2px solid #ffffff8c;background:#1717148a}
.tag{height:98px;min-width:270px;display:flex;align-items:center;gap:16px;padding-right:34px;border-radius:49px;background:#e7d5a9;border:4px solid #3b2618;font:700 33px B;box-shadow:0 4px 10px #0007}.tag .disc{margin-left:3px;box-shadow:none}
.who{color:#fff0c9;font-size:30px;text-shadow:0 1px 5px #000,0 0 3px #000c}.who.plate{background:#17171480;border-radius:12px;padding:4px 16px;text-shadow:none}.who.paper{font:700 28px B;background:#e7d5a9;color:#3b2618;border:3px solid #3b2618;border-radius:8px;padding:4px 18px;text-shadow:none}
.menu p{margin:0;width:300px;height:76px;font-size:33px;line-height:76px;color:#ffffffb8;text-shadow:0 1px 5px #000a}.menu .on{color:#fff;border-bottom:2px solid #e2c078}
.do{display:flex;align-items:center;gap:20px;color:#fff;font-size:33px;text-shadow:0 1px 6px #000,0 0 3px #000c}.do span{width:98px;height:98px;border-radius:50%;background:#12141a8c;border:2px solid #ffffff73;display:grid;place-items:center}
.go{display:flex;align-items:center;gap:26px;text-align:right;color:#fff;text-shadow:0 1px 8px #000c}.go b{display:block;font:700 50px B}.go i{display:block;font:24px S;color:#ecd8a8;margin-top:4px}.go span{width:148px;height:148px;border-radius:50%;background:#12141a99;border:3px solid #ffffffb0;display:grid;place-items:center}
.low{display:flex;gap:28px}.low p{margin:0;height:100px;line-height:100px;padding:0 32px;font-size:32px;color:#fffffff0;text-shadow:0 1px 6px #000,0 0 3px #000c}.ask{color:#fff;font-size:28px;line-height:1.9;text-shadow:0 1px 6px #000}.ask b{font:700 42px B}
.go.new b{font:46px M}.ask.new b{font:44px M}
.flow{position:relative;height:980px}.box{height:142px;border-radius:14px;border:4px solid;padding:18px 10px;text-align:center;background:#fffdf7}.box b{display:block;font-size:31px}.box span{font-size:20px;color:#6a5845}
.has{border-color:#6f8f63}.fix{border-color:#d39a2c}.new{border-color:#b02a1c}.note{font-size:25px;line-height:1.65}.key{font-size:25px}.key i{display:inline-block;width:34px;height:24px;border:5px solid;border-radius:6px;margin:0 8px 0 22px;vertical-align:-3px}.key .has{border-color:#6f8f63}.key .fix{border-color:#d39a2c}.key .new{border-color:#b02a1c}`;

const NOTE = { '가. 풍경만': '아무 데나 누르면 시작', '나. 글자 차림표': '왼쪽은 풍경, 오른쪽은 글자', '다. 나무 간판': '확대 지도와 같은 나무틀' };
const cap = (a, b) => `<div class="cap"><b>${a}</b><span>${b || ''}</span></div>`;
const pages = { 'ui-title-options': Object.entries(titles).map(([k, h]) => cap('메인 ' + k, NOTE[k]) + h).join(''), 'ui-flow': flow };
Object.entries(plays).forEach(([k, l], i) => { pages['ui-play-' + 'abc'[i]] = l.map(([t, h]) => cap('놀이 ' + k, t) + h).join(''); });
// ---- 라: 최신 대작 27개의 화면을 보고 다시 그린 것. 상자와 틀 없이 작은 글자만 두고, 메인과 일시정지가 같은 자리의 같은 목록을 쓴다
const list = l => at('left:92px;top:142px', `<div class="menu">${l.map((t, i) => `<p class="${i ? '' : 'on'}">${t}</p>`).join('')}</div>`);
const shade = (w, h, a) => at(`right:0;bottom:0;width:${w}px;height:${h}px;background:radial-gradient(ellipse at 100% 78%,rgba(8,10,16,${a}),rgba(8,10,16,0) 70%)`, '');
const touch = (n, l) => shade(760, 420, .62) + l.map((t, i) => at(`right:60px;bottom:${81 + i * 112}px`, `<div class="do">${t[1]}<span>${icon(t[0], 46, '#fff')}</span></div>`)).join('') +
  (n ? at('right:182px;bottom:158px', `<div class="who" style="font-size:25px">${n}</div>`) : '');
const small = at('right:52px;top:40px;opacity:.75;filter:drop-shadow(0 1px 3px #000c)', icon('pause', 38, '#fff'));
const modern = [
  ['메인 화면', screen('title', at('left:0;top:0;width:640px;height:560px;background:radial-gradient(ellipse at 0% 40%,#080a1299,#080a1200 70%)', '') +
    at('left:92px;top:58px', `<div class="name" style="font-size:50px">${NAME}</div>`) + list(['이어하기', '새로 시작', '설정', '끝내기']))],
  ['가만히 볼 때', screen('yard', '')],
  ['사람 곁에 갔을 때', screen('near', small + touch('아내', [['talk', '말 걸기']]))],
  ['원해', screen('sea', small + touch('', [['fish', '낚시하기'], ['sail', '돛 올리기']]))],
  ['일시정지', screen('yard', at('inset:0;background:linear-gradient(90deg,#080a12cc,#080a1266 45%,#080a124d)', '') + list(['계속하기', '사진', '설정', '메인 화면으로']))],
];
// 확인용: 눈밭 위에서도 읽히는지
pages['ui-snow'] = ['가', '나', '다'].map(k => screen('snow', (stick[k] || '') + menu[k] + act[k]('아내', [['talk', '말 걸기']]))).join('');
pages['ui-modern'] = modern.map(([t, h]) => cap('라.', t) + h).join('');
pages['ui-modern-snow'] = screen('snow', small + touch('아내', [['talk', '말 걸기']]));
// ---- 라의 메인 화면을 폰에 맞게 고친 것: 커서가 없고, 자주 누르는 이어하기를 오른손 엄지 자리에 크게, 새 게임은 떨어뜨려 작게 둔다
const go = (t, sub) => shade(900, 460, .72) + at('right:60px;bottom:56px', `<div class="go"><div><b>${t}</b>${sub ? `<i>${sub}</i>` : ''}</div><span>${icon('sail', 74, '#fff')}</span></div>`);
const low = l => at('left:0;bottom:0;width:760px;height:300px;background:radial-gradient(ellipse at 0% 100%,#080a12b3,#080a1200 70%)', '') + at('left:60px;bottom:56px', `<div class="low">${l.map(t => `<p>${t}</p>`).join('')}</div>`);
const top = at('left:0;top:0;width:900px;height:340px;background:radial-gradient(ellipse at 0% 0%,#080a1299,#080a1200 70%)', '') + at('left:92px;top:60px', `<div class="name" style="font-size:60px">${NAME}</div>`);
const home = [
  ['이어하던 것이 있을 때', screen('title', top + low(['새 게임', '설정']) + go('이어하기', '여름 저녁, 선착장'))],
  ['처음 켰을 때', screen('title', top + low(['설정']) + go('시작하기'))],
  ['새 게임을 눌렀을 때', screen('title', at('inset:0;background:#080a12a6', '') +
    at('left:0;right:0;top:228px;text-align:center', '<div class="ask"><b>처음부터 다시 시작할까요?</b><br>지금까지 하던 것은 지워져요.</div>') +
    at('right:470px;bottom:56px', '<div class="low"><p style="color:#ffb9a6">새로 시작</p></div>') +
    at('right:60px;bottom:56px', `<div class="go"><div><b>돌아가기</b></div><span>${icon('back', 66, '#fff')}</span></div>`))],
  ['겨울 한낮에 이어하기', screen('title-snow', top + low(['새 게임', '설정']) + go('이어하기', '겨울 한낮, 선착장'))],
  ['밤에 이어하기', screen('title-night', top + low(['새 게임', '설정']) + go('이어하기', '여름 밤, 선착장'))],
];
pages['ui-home'] = home.map(([t, h]) => cap('메인', t) + h).join('');
// ---- 글씨체와 말투: 붓글씨 느낌의 바탕체를 버리고, 말은 짧은 한다체로 쓴다
const face = (f, t, note) => [t, note, f];
const FACES = [face("font-family:L;letter-spacing:.3em;font-size:58px", '1', '가늘고 넓게 (IBM Plex Sans KR Light)'), face("font-family:M;font-size:66px;letter-spacing:-.01em", '2', '굵고 단단하게 (IBM Plex Sans KR Bold)'),
  face("font-family:K;font-size:76px", '3', '간판처럼 두껍게 (검은고딕)'), face("font-family:G;font-size:64px", '4', '돌처럼 각지게 (가석 원)')];
const head = f => at('left:0;top:0;width:900px;height:340px;background:radial-gradient(ellipse at 0% 0%,#080a1299,#080a1200 70%)', '') + at('left:92px;top:60px', `<div class="name" style="font-weight:400;${f};color:#fff">${NAME}</div>`);
const plain = h => h.replaceAll('class="go"', 'class="go new"').replaceAll('class="ask"', 'class="ask new"');
const voice = FACES.map(([n, note, f]) => ['글씨체 ' + n, note, screen('title', head(f) + low(['새 게임', '설정']) + plain(go('이어하기', '여름 저녁. 선착장')))]);
voice.push(['말투', '새 게임을 눌렀을 때', screen('title', at('inset:0;background:#080a12a6', '') + at('left:0;right:0;top:228px;text-align:center', '<div class="ask new"><b>새로 시작한다</b><br>지금까지의 기록은 사라진다.</div>') +
  at('right:400px;bottom:56px', '<div class="low"><p style="color:#ffb9a6">시작</p></div>') + at('right:60px;bottom:56px', `<div class="go new"><div><b>취소</b></div><span>${icon('back', 66, '#fff')}</span></div>`))]);
voice.push(['말투', '원해의 알림', screen('sea', small + touch('', [['fish', '낚시'], ['sail', '돛 올리기']]) + at('left:0;right:0;bottom:70px;text-align:center', '<span style="font-size:30px;color:#fff;text-shadow:0 1px 6px #000,0 0 3px #000c">새 떼 아래다. 줄을 내려라.</span>'))]);
pages['ui-voice'] = voice.map(([a, b, h]) => cap(a, b) + h).join('');
// ---- 게임의 이름 후보 (글씨체 1)
const NAMES = [['이름은 남는다', 'A NAME REMAINS'], ['하밍야', 'HAMINGJA'], ['오달', 'ÓÐAL'], ['긴 불', 'LANGELDR'], ['밭과 바다', 'FIELD AND SEA'], ['845', 'ANNO DOMINI']];
const named = (t, e) => screen('title', at('left:0;top:0;width:1000px;height:400px;background:radial-gradient(ellipse at 0% 0%,#080a12b3,#080a1200 70%)', '') +
  at('left:92px;top:64px', `<div class="name" style="font:78px L;letter-spacing:.2em;color:#fff">${t}</div><div class="name" style="font:24px S;letter-spacing:.42em;color:#ecd8a8;margin-top:10px">${e}</div>`) + low(['새 게임', '설정']) + plain(go('이어하기', '여름 저녁, 선착장')));
pages['ui-names'] = `<div style="display:grid;grid-template-columns:1fr 1fr;gap:14px">${NAMES.map(([t, e], i) => `<div style="zoom:.496">${cap(`<span style="font-size:50px;color:#2b1d12;margin:0">${i + 1}. ${t}</span>`)}${named(t, e)}</div>`).join('')}</div>` +
  cap('말투', '새 게임을 눌렀을 때') + screen('title', at('inset:0;background:#080a12a6', '') + at('left:0;right:0;top:228px;text-align:center', '<div class="ask new"><b>새로 시작할까요?</b><br>지금까지의 기록은 지워집니다.</div>') +
  at('right:400px;bottom:56px', '<div class="low"><p style="color:#ffb9a6">새로 시작</p></div>') + at('right:60px;bottom:56px', `<div class="go new"><div><b>취소</b></div><span>${icon('back', 66, '#fff')}</span></div>`));
// 둘째 판: "라스트 오브 어스"처럼 영어식 이름. 영문을 크게, 한글을 작게 쓴다
const NAMES2 = [['SAGA OF LOFOTEN', '사가 오브 로포텐'], ['NORTHBORN', '노스본'], ['HEIRS OF THE NORTH', '에어스 오브 더 노스'], ['WAKE OF THE NORTH', '웨이크 오브 더 노스'], ['CHILDREN OF ASH', '칠드런 오브 애쉬'], ['JARL', '야를']];
pages['ui-names2'] = `<div style="display:grid;grid-template-columns:1fr 1fr;gap:14px">${NAMES2.map(([e, t], i) => `<div style="zoom:.496">${cap(`<span style="font-size:50px;color:#2b1d12;margin:0">${i + 1}. ${t}</span>`)}${screen('title',
  at('left:0;top:0;width:1100px;height:400px;background:radial-gradient(ellipse at 0% 0%,#080a12b3,#080a1200 70%)', '') +
  at('left:92px;top:64px', `<div class="name" style="font:70px L;letter-spacing:.2em;color:#fff;white-space:nowrap">${e}</div><div class="name" style="font:28px S;letter-spacing:.3em;color:#ecd8a8;margin-top:10px">${t}</div>`) + low(['새 게임', '설정']) + plain(go('이어하기', '여름 저녁, 선착장')))}</div>`).join('')}</div>`;
// 셋째 판: 둘째 판의 구조를 한글로 푼 것. 한글을 크게, 영문을 작게 쓴다
const NAMES3 = [['로포텐의 후예', 'HEIRS OF LOFOTEN'], ['로포텐의 사가', 'SAGA OF LOFOTEN'], ['북방의 후예', 'HEIRS OF THE NORTH'], ['북해의 아들들', 'SONS OF THE NORTH SEA'], ['재의 아이들', 'CHILDREN OF ASH'], ['북방인', 'NORTHBORN']];
pages['ui-names3'] = `<div style="display:grid;grid-template-columns:1fr 1fr;gap:14px">${NAMES3.map(([t, e], i) => `<div style="zoom:.496">${cap(`<span style="font-size:50px;color:#2b1d12;margin:0">${i + 1}. ${t}</span>`)}${named(t, e)}</div>`).join('')}</div>`;
// 넷째 판: "~의 후예"는 그대로 두고 지명만 바꾼 것
const NAMES4 = [['노르베그의 후예', 'HEIRS OF NORVEGR'], ['뫼레의 후예', 'HEIRS OF MØRE'], ['베스트폴의 후예', 'HEIRS OF VESTFOLD'], ['호르달란드의 후예', 'HEIRS OF HORDALAND'], ['라데의 후예', 'HEIRS OF LADE'], ['로포텐의 후예', 'HEIRS OF LOFOTEN']];
pages['ui-names4'] = `<div style="display:grid;grid-template-columns:1fr 1fr;gap:14px">${NAMES4.map(([t, e], i) => `<div style="zoom:.496">${cap(`<span style="font-size:50px;color:#2b1d12;margin:0">${i + 1}. ${t}</span>`)}${named(t, e)}</div>`).join('')}</div>`;
// 고른 이름 "노르베그의 후예"의 제목: 직접 그린 글자 셋(title_art.cjs)과 글꼴
const art = require('./title_art.cjs');
const lat = '<div style="font:23px S;letter-spacing:.46em;color:#ecd8a8;margin-top:12px;text-shadow:0 1px 6px #000">HEIRS OF NORVEGR</div>';
const drawn = (st, h) => `<div style="filter:drop-shadow(0 2px 8px #0009)">${art.svg(st, h, '#fff')}</div>${lat}`;
const TITLE = { knife: drawn('knife', 92), blade: drawn('blade', 92), stone: drawn('stone', 92), font: `<div class="name" style="font:78px L;letter-spacing:.2em;color:#fff">노르베그의 후예</div>${lat}` };
const main1 = (bg, t, l, b, sub) => screen(bg, at('left:0;top:0;width:1100px;height:420px;background:radial-gradient(ellipse at 0% 0%,#080a12b3,#080a1200 70%)', '') + at('left:88px;top:58px', TITLE[t]) + low(l) + plain(go(b, sub)));
const both = ['새 게임', '설정'];
pages['ui-title'] = [['제목 1', '칼로 새긴 듯 가늘게', 'knife'], ['제목 2', '같은 모양을 도톰하게', 'blade'], ['제목 3', '획의 끝이 벌어지게', 'stone'], ['제목 4', '글꼴 (IBM Plex Sans KR Light)', 'font']].map(([a, b, t]) => cap(a, b) + main1('title', t, both, '이어하기', '여름 저녁, 선착장')).join('');
pages['ui-final'] = [['처음 켰을 때', main1('title', 'knife', ['설정'], '시작하기')], ['겨울 한낮', main1('title-snow', 'knife', both, '이어하기', '겨울 한낮, 선착장')], ['밤', main1('title-night', 'knife', both, '이어하기', '여름 밤, 선착장')]].map(([t, h]) => cap('메인', t) + h).join('');
// 영문을 크게 쓴 제목: 한 줄, 두 줄
const ko = '<div style="font:27px S;letter-spacing:.42em;color:#ecd8a8;margin-top:16px;text-shadow:0 1px 6px #000">노르베그의 후예</div>';
TITLE.en1 = `<div class="name" style="font:74px L;letter-spacing:.2em;color:#fff;white-space:nowrap">HEIRS OF NORVEGR</div>${ko}`;
TITLE.en2 = `<div class="name" style="font:30px S;letter-spacing:.5em;color:#fff">HEIRS OF</div><div class="name" style="font:100px L;letter-spacing:.2em;color:#fff;line-height:1.15;margin-left:-6px">NORVEGR</div>${ko}`;
pages['ui-title-en'] = [['영문 1', '한 줄로', 'en1'], ['영문 2', '두 줄로, 지명을 크게', 'en2'], ['한글', '직접 그린 1번', 'knife']].map(([a, b, t]) => cap(a, b) + main1('title', t, both, '이어하기', '여름 저녁, 선착장')).join('');
// 그림 로고를 얹어 본다: 글꼴 폴더 옆에 둔 LOGO 변수의 PNG (배경을 지운 것)
if (process.env.LOGO) {
  const L = (w, css) => at(css, `<img src="${uri(process.env.LOGO, 'image/png')}" style="width:${w}px;height:auto;filter:drop-shadow(0 6px 16px #000a)">`);
  const page = (bg, over, sub) => screen(bg, at('left:0;top:0;width:1000px;height:460px;background:radial-gradient(ellipse at 0% 0%,#080a1299,#080a1200 70%)', '') + over + low(both) + plain(go('이어하기', sub)));
  // 크기 셋. 폰에서 1 mm는 약 10.4 단위다
  pages['ui-logo-size'] = [['지금', 530, 52, 26], ['조금 작게', 440, 60, 34], ['더 작게', 360, 68, 42]].map(([t, w, x, y]) => cap(t, `폰에서 너비 ${Math.round(w / 10.4)} mm`) + page('title', L(w, `left:${x}px;top:${y}px`), '여름 저녁, 선착장')).join('');
  pages['ui-logo'] = [['왼쪽 위', page('title', L(530, 'left:52px;top:26px'), '여름 저녁, 선착장')], ['가운데 위', page('title', L(760, 'left:400px;top:16px'), '여름 저녁, 선착장')], ['겨울 한낮', page('title-snow', L(530, 'left:52px;top:26px'), '겨울 한낮, 선착장')], ['밤', page('title-night', L(530, 'left:52px;top:26px'), '여름 밤, 선착장')]].filter(x => x[0] !== '가운데 위').map(([t, h]) => cap('로고', t) + h).join('');
}
(async () => {
  const only = process.argv[5];
  if (only) for (const k of Object.keys(pages)) if (!only.split(',').includes(k)) delete pages[k];
  fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1560, height: 720 }, deviceScaleFactor: 1 });
  for (const [n, h] of Object.entries(pages)) {
    await p.setContent(`<style>${css}</style>${h}`);
    await p.evaluate(() => document.fonts.ready);
    await p.screenshot({ path: path.join(out, n + '.jpg'), type: 'jpeg', quality: 88, fullPage: true });
  }
  await b.close();
})();
