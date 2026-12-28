// 모델 검증대: 판(glb)을 원본 자료의 카메라로 그려서 원본과 나란히 놓거나 겹쳐 본다.
// 자료는 pack.py가 만든 data/manifest.json에서 읽는다. 좌표는 glb의 것이다(m, y가 위, z가 앞, x가 인물의 왼쪽).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const $ = (id) => document.getElementById(id);
const MODES = [['side', '나란히'], ['over', '겹치기'], ['wipe', '가르기'], ['blink', '깜박이기'], ['diff', '차이']];
const SHADES = [
  ['flat', '그림 그대로', '빛을 셈하지 않고 텍스처의 색만 그린다. 텍스처는 원본에서 옮긴 것이라, 형태와 색이 원본과 맞는지 볼 때 쓴다.'],
  ['studio', '고른 빛', '앞에서 드는 고른 빛으로 그린다. 게임의 해, 살과 머리카락의 셰이더, 톤 매핑은 여기에 없다.'],
  ['clay', '석고', '색을 빼고 형태만 본다. 색이 가리는 굴곡과 이음매를 볼 때 쓴다.'],
];
const PART_NAMES = { skin: '얼굴과 목', limb: '몸', cloth: '옷', hair: '머리카락', strand: '잔머리', lash: '속눈썹' };
const HINTS = {
  free: '끌어서 돌리고, 두 손가락이나 휠로 키운다.',
  lock: '카메라는 원본에 맞춰 잠겨 있다. 끌어서 옮기고, 두 손가락이나 휠로 키운다. 두 번 누르면 처음 크기로 돌아간다.',
};

const S = { gain: 1, ver: 0, ref: -1, frame: 0, mode: 'side', mix: 0.5, shade: 'flat', pose: 'rest', playing: false, focus: 'body', fit: {}, view: null, onlyDiff: false, hidden: {} };
let M = null;                      // manifest
const V = [];                      // 판마다 { root, mixer, clips, meshes: [{mesh, part, side}], mats: {shade: {part: material}} }
const images = new Map();          // 원본 그림
let dirty = true;

// ---------- 그리는 곳 ----------
const gl = $('gl');
const renderer = new THREE.WebGLRenderer({ canvas: gl, antialias: true, alpha: true, preserveDrawingBuffer: true });
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.NoToneMapping;
renderer.setClearColor(0x000000, 0);
const scene = new THREE.Scene();
const hemi = new THREE.HemisphereLight(0xffffff, 0x8a8782, 1.5);
const key = new THREE.DirectionalLight(0xffffff, 1.6);
key.position.set(0.22, 0.42, 0.88).multiplyScalar(5);   // 게임의 앞빛(skin.gdshader의 key)과 같은 방향
scene.add(hemi, key);

const freeCam = new THREE.PerspectiveCamera(28, 1, 0.05, 50);
const controls = new OrbitControls(freeCam, gl);
controls.enableDamping = false;
controls.addEventListener('change', () => { dirty = true; });
const perspCam = new THREE.PerspectiveCamera();
const orthoCam = new THREE.OrthographicCamera();
for (const c of [perspCam, orthoCam]) c.matrixAutoUpdate = false;
const ref2d = $('ref').getContext('2d');

function status(text, bad) { const e = $('status'); e.textContent = text; if (bad) e.dataset.bad = '1'; else delete e.dataset.bad; }

// ---------- 재질 ----------
function texture(file, cache) {
  if (!cache.has(file)) {
    const t = new THREE.TextureLoader().load('data/' + file, () => { dirty = true; });
    t.flipY = false; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = renderer.capabilities.getMaxAnisotropy();
    cache.set(file, t);
  }
  return cache.get(file);
}

function alphaOnly(m) {             // 석고: 그림에서 색은 버리고 뚫린 자리만 읽는다
  m.onBeforeCompile = (sh) => { sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', '#ifdef USE_MAP\n diffuseColor.a *= texture2D( map, vMapUv ).a;\n#endif'); };
  return m;
}

function materials(ver, cache) {
  const look = (ver.info && ver.info.look) || {};
  const lash = look.lash || [0.13, 0.085, 0.065, 1];
  const out = { flat: {}, studio: {}, clay: {} };
  for (const part of Object.keys(PART_NAMES)) {
    const tex = ver.textures[part] ? texture(ver.textures[part].file, cache) : null;
    const cut = part === 'hair' ? { alphaTest: 0.45 } : part === 'strand' ? { transparent: true, depthWrite: false } : {};
    if (part === 'lash') {
      const c = new THREE.Color().setRGB(lash[0], lash[1], lash[2], THREE.SRGBColorSpace);
      const o = { color: c, transparent: true, opacity: lash[3], depthWrite: false };
      out.flat[part] = new THREE.MeshBasicMaterial(o);
      out.studio[part] = new THREE.MeshBasicMaterial(o);
      out.clay[part] = new THREE.MeshBasicMaterial({ ...o, color: 0x3a3a3a });
      continue;
    }
    out.flat[part] = new THREE.MeshBasicMaterial({ map: tex, ...cut });
    out.studio[part] = new THREE.MeshStandardMaterial({ map: tex, roughness: part === 'hair' || part === 'strand' ? 0.62 : 0.76, metalness: 0, ...cut });
    const grey = part === 'hair' || part === 'strand' ? 0x9c9a96 : part === 'cloth' ? 0xa7a9ad : 0xc4c2bf;
    out.clay[part] = part === 'hair' || part === 'strand'
      ? alphaOnly(new THREE.MeshStandardMaterial({ map: tex, color: grey, roughness: 0.9, metalness: 0, ...cut }))
      : new THREE.MeshStandardMaterial({ color: grey, roughness: 0.9, metalness: 0 });
  }
  return out;
}

async function loadVersion(ver, cache) {
  const gltf = await new GLTFLoader().loadAsync('data/' + ver.glb);
  const root = gltf.scene; const meshes = [];
  root.traverse((o) => {
    if (!o.isMesh) return;
    o.frustumCulled = false;
    meshes.push({ mesh: o, part: o.material.name, side: o.material.side });
  });
  const mats = materials(ver, cache);
  root.visible = false; scene.add(root);
  // 쉬는 자세(뼈가 놓인 자세)와 묶은 자세(점이 적힌 자세)가 다른 판이 있다: 옷 입은 판은 팔을 내려 쉬고 T 자세로 묶였다
  const skeleton = meshes.find((m) => m.mesh.isSkinnedMesh)?.mesh.skeleton || null;
  const rest = skeleton ? skeleton.bones.map((b) => [b.position.clone(), b.quaternion.clone(), b.scale.clone()]) : [];
  let bound = false;
  if (skeleton) {
    root.updateMatrixWorld(true);
    const t = new THREE.Matrix4();
    bound = skeleton.bones.some((b, i) => t.multiplyMatrices(b.matrixWorld, skeleton.boneInverses[i]).elements.some((e, k) => Math.abs(e - (k % 5 === 0 ? 1 : 0)) > 1e-3));
  }
  return { root, meshes, mats, mixer: new THREE.AnimationMixer(root), clips: gltf.animations, action: null, skeleton, rest, bound };
}

function applyMaterials() {
  V.forEach((v, i) => {
    v.root.visible = i === S.ver;
    for (const m of v.meshes) {
      const mat = v.mats[S.shade][m.part] || v.mats[S.shade].skin;
      mat.side = m.part === 'skin' || m.part === 'limb' ? m.side : THREE.DoubleSide;
      m.mesh.material = mat;
      m.mesh.visible = !S.hidden[m.part];
    }
  });
  hemi.visible = key.visible = S.shade !== 'flat';
  for (const v of V) for (const k of ['flat', 'studio']) for (const [part, m] of Object.entries(v.mats[k])) if (part !== 'lash') m.color.setScalar(S.gain);
  dirty = true;
}

// ---------- 원본의 카메라 ----------
const ref = () => (S.ref < 0 ? null : M.refs[S.ref]);
const AXES = { front: [[1, 0, 0], [0, 0, 1]], left: [[0, 0, -1], [1, 0, 0]], back: [[-1, 0, 0], [0, 0, -1]] };   // [화면의 오른쪽, 카메라가 있는 쪽]

function refCamera() {             // 지금 고른 원본의 카메라: 원근이면 {f}, 아니면 {ppm}. 화소는 원본 그림의 것
  const r = ref();
  if (r.kind === 'turn') { const c = r.frames[S.frame].cam; return { pos: c.pos, right: c.right, up: c.up, f: c.f, c: c.c }; }
  const box = M.versions[S.ver].stats.box, [right, back] = AXES[r.view];
  const fit = S.fit[r.id] || { s: 1, x: 0, y: 0 };
  const ppm = (r.box[3] - r.box[1]) / (r.height_m || (box[1][1] - box[0][1])) * fit.s;
  const cx = r.head_x - ppm * headMid(V[S.ver], right, box[1][1] - HEAD * (r.height_m || (box[1][1] - box[0][1]))) + fit.x * ppm;
  const cy = r.box[1] + ppm * box[1][1] + fit.y * ppm;
  return { pos: back.map((v) => v * 6), right, up: [0, 1, 0], ppm, c: [cx, cy] };
}

const HEAD = 0.12;                 // 가로 자리는 머리로 맞춘다: 그림과 모델에서 위쪽 12%의 가운데 (pack.py의 head_x와 같은 몫)
function headMid(v, right, from) { // 모델에서 높이 from보다 위에 있는 점들을 화면의 오른쪽 축에 놓았을 때의 가운데
  let lo = Infinity, hi = -Infinity;
  for (const m of v.meshes) {
    const a = m.mesh.geometry.attributes.position;
    for (let i = 0; i < a.count; i++) if (a.getY(i) > from) { const t = a.getX(i) * right[0] + a.getZ(i) * right[2]; if (t < lo) lo = t; if (t > hi) hi = t; }
  }
  return (lo + hi) / 2;
}

function baseRect() {              // 처음에 보이는 칸 (원본 그림의 화소)
  const r = ref();
  if (r.kind === 'turn') { const h = r.size[1], cx = r.frames[0].cam.c[0]; return { x: cx - h / 2, y: 0, w: h, h }; }
  const [x0, y0, x1, y1] = r.box, pad = (y1 - y0) * 0.05;
  return { x: x0 - pad, y: y0 - pad, w: x1 - x0 + pad * 2, h: y1 - y0 + pad * 2 };
}

function paneSize() { const p = $('pane-model'); return [Math.max(p.clientWidth, 2), Math.max(p.clientHeight, 2)]; }

function resetView() {
  if (!ref()) return;
  const b = baseRect(), [pw, ph] = paneSize();
  S.view = { cx: b.x + b.w / 2, cy: b.y + b.h / 2, z: 1 };
  dirty = true;
}

function scale() { const b = baseRect(), [pw, ph] = paneSize(); return Math.min(pw / b.w, ph / b.h) * S.view.z; }   // 화면의 화소 / 원본 그림의 화소

function lockedCamera() {
  const c = refCamera(), [pw, ph] = paneSize(), v = S.view, k = scale();
  const w = pw / k, h = ph / k, x0 = v.cx - w / 2, y0 = v.cy - h / 2;
  const right = new THREE.Vector3(...c.right), up = new THREE.Vector3(...c.up), back = new THREE.Vector3().crossVectors(right, up);
  const cam = c.f ? perspCam : orthoCam, n = 0.1, f = 30;
  cam.matrix.makeBasis(right, up, back).setPosition(...c.pos);
  cam.matrixWorldNeedsUpdate = true;
  const ox = 2 * (c.c[0] - x0) / w - 1, oy = 1 - 2 * (c.c[1] - y0) / h;
  if (c.f) cam.projectionMatrix.set(2 * c.f / w, 0, -ox, 0, 0, 2 * c.f / h, -oy, 0, 0, 0, -(f + n) / (f - n), -2 * f * n / (f - n), 0, 0, -1, 0);
  else cam.projectionMatrix.set(2 * c.ppm / w, 0, 0, ox, 0, 2 * c.ppm / h, 0, oy, 0, 0, -2 / (f - n), -(f + n) / (f - n), 0, 0, 0, 1);
  cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert();
  return cam;
}

function refImage() {
  const r = ref(); if (!r) return null;
  const file = r.kind === 'turn' ? r.frames[S.frame].file : r.file;
  if (!images.has(file)) { const im = new Image(); im.onload = () => { dirty = true; }; im.src = 'data/' + file; images.set(file, im); }
  return images.get(file);
}

function drawRef() {
  const cv = $('ref'), [pw, ph] = paneSize(), d = Math.min(window.devicePixelRatio || 1, 2);
  if (cv.width !== Math.round(pw * d) || cv.height !== Math.round(ph * d)) { cv.width = Math.round(pw * d); cv.height = Math.round(ph * d); }
  ref2d.setTransform(1, 0, 0, 1, 0, 0);
  ref2d.fillStyle = '#a8aaa9'; ref2d.fillRect(0, 0, cv.width, cv.height);
  const im = refImage(); if (!im || !im.complete || !im.naturalWidth) return;
  const v = S.view, s = scale() * d;
  ref2d.setTransform(s, 0, 0, s, cv.width / 2 - v.cx * s, cv.height / 2 - v.cy * s);
  ref2d.imageSmoothingQuality = 'high';
  ref2d.drawImage(im, 0, 0);
}

function render() {
  const [pw, ph] = paneSize(), d = Math.min(window.devicePixelRatio || 1, 2);
  if (gl.width !== Math.round(pw * d) || gl.height !== Math.round(ph * d)) renderer.setSize(pw, ph, false), renderer.setPixelRatio(d);
  if (ref()) { if (!S.view) resetView(); drawRef(); renderer.render(scene, lockedCamera()); }
  else { freeCam.aspect = pw / ph; freeCam.updateProjectionMatrix(); renderer.render(scene, freeCam); }
}

// ---------- 화면의 배치 ----------
function layout() {
  const stage = $('stage'), r = ref();
  stage.dataset.mode = r ? S.mode : 'free';
  if (r && S.mode === 'side') { const b = baseRect(), W = stage.clientWidth, H = stage.clientHeight; stage.dataset.split = Math.min(W / 2 / b.w, H / b.h) >= Math.min(W / b.w, H / 2 / b.h) ? 'row' : 'col'; }
  const pm = $('pane-model');
  pm.style.opacity = r && S.mode === 'over' ? S.mix : 1;
  pm.style.clipPath = r && S.mode === 'wipe' ? `inset(0 0 0 ${S.mix * 100}%)` : 'none';
  pm.style.borderLeft = r && S.mode === 'wipe' ? '0' : '';
  pm.style.visibility = 'visible';
  $('mix-row').hidden = !(r && (S.mode === 'over' || S.mode === 'wipe'));
  $('mix-label').textContent = S.mode === 'wipe' ? '가르는 자리' : '모델의 짙기';
  $('mix-out').textContent = Math.round(S.mix * 100) + '%';
  $('compare-group').hidden = !r;
  $('frame-row').hidden = !(r && r.kind === 'turn');
  $('fit-row').hidden = !(r && r.kind === 'still');
  $('focus-row').hidden = !!r;
  controls.enabled = !r;
  $('hint').textContent = r ? HINTS.lock : HINTS.free;
  $('tag-ref').textContent = r ? '원본 · ' + r.label : '';
  $('tag-model').textContent = '모델 · ' + M.versions[S.ver].label;
  $('ref-about').textContent = r ? [r.about, r.kind === 'still' ? '자리와 크기는 그림의 바깥 칸으로 대강 맞춘 것이다. 아래에서 손으로 고칠 수 있다.' : '카메라는 장마다 영상에서 푼 값이다.'].filter(Boolean).join(' ') : '원본 없이 모델만 자유롭게 돌려 본다.';
  $('version-about').textContent = M.versions[S.ver].about + ' · ' + M.versions[S.ver].source;
  $('shade-about').textContent = SHADES.find((s) => s[0] === S.shade)[2];
  if (r && r.kind === 'turn') { $('frame').max = r.frames.length - 1; $('frame').value = S.frame; $('frame-out').textContent = r.frames[S.frame].cam.yaw.toFixed(0) + '°'; }
  if (r && r.kind === 'still') {
    const f = S.fit[r.id] || { s: 1, x: 0, y: 0 };
    $('fit-scale').value = f.s; $('fit-x').value = f.x; $('fit-y').value = f.y;
    $('fit-scale-out').textContent = (f.s * 100).toFixed(1) + '%'; $('fit-x-out').textContent = (f.x * 100).toFixed(1) + ' cm'; $('fit-y-out').textContent = (f.y * 100).toFixed(1) + ' cm';
  }
  if (S.viewOf !== (r && r.id)) { S.view = null; S.viewOf = r && r.id; }
  dirty = true;
}

let blinkOn = true;
setInterval(() => { if (!M || !ref() || S.mode !== 'blink') return; blinkOn = !blinkOn; $('pane-model').style.visibility = blinkOn ? 'visible' : 'hidden'; }, 600);

function focus() {
  const box = M.versions[S.ver].stats.box, top = box[1][1];
  if (S.focus === 'face') { controls.target.set(0, top - 0.115, 0.03); freeCam.position.set(0, top - 0.115, 1.25); }
  else { controls.target.set(0, top / 2, 0); freeCam.position.set(0, top / 2, 4.4); }
  controls.update(); dirty = true;
}

// ---------- 자세 ----------
function pose() {
  const v = V[S.ver]; if (!v) return;
  V.forEach((u) => { u.mixer.stopAllAction(); u.action = null; if (u.skeleton) u.skeleton.bones.forEach((b, i) => { b.position.copy(u.rest[i][0]); b.quaternion.copy(u.rest[i][1]); b.scale.copy(u.rest[i][2]); }); });
  if (S.pose === 'bind' && v.skeleton) v.skeleton.pose();
  const clip = v.clips.find((c) => c.name === S.pose);
  $('time-row').hidden = !clip;
  if (clip) { v.action = v.mixer.clipAction(clip); v.action.play(); v.action.paused = !S.playing; v.action.time = $('time').value * clip.duration; v.mixer.update(0); }
  $('play').setAttribute('aria-pressed', S.playing); $('play').textContent = S.playing ? '멈춤' : '재생';
  dirty = true;
}

// ---------- 설정 점검 ----------
function flatten(o, pre, out) {
  for (const [k, v] of Object.entries(o || {})) {
    if (k === 'note') continue;
    if (v && typeof v === 'object' && !Array.isArray(v)) flatten(v, pre + k + '.', out); else out[pre + k] = Array.isArray(v) ? v.join(', ') : String(v);
  }
  return out;
}

function settings() {
  const cols = M.versions.map((v) => {
    const s = v.stats, a = { '출처': v.source, '만든 스크립트': s.generator || '', '파일 크기 (MB)': (s.bytes / 1e6).toFixed(2), '뼈': s.bones, '키 (m)': (s.box[1][1] - s.box[0][1]).toFixed(3), '정수리의 높이 (m)': s.box[1][1].toFixed(3) };
    for (const [n, t] of Object.entries(s.animations)) a['동작 ' + n + ' (초)'] = t;
    const b = {}; for (const [n, p] of Object.entries(s.parts)) b[(PART_NAMES[n] || n) + ' 삼각형'] = p.triangles;
    const c = {}; for (const [n, t] of Object.entries(v.textures)) c[(PART_NAMES[n] || n)] = `${t.path.split('/').pop()} ${t.size.join('×')} ${t.file.split('/').pop().slice(0, 8)}`;
    return [['모델', a], ['부위', b], ['그림', c], ['게임이 읽는 값', flatten(v.info, '', {})]];
  });
  const rows = [`<thead><tr><th>항목</th>${M.versions.map((v) => `<th>${v.label}</th>`).join('')}</tr></thead><tbody>`];
  cols[0].forEach(([title], si) => {
    const keys = [...new Set(cols.flatMap((c) => Object.keys(c[si][1])))];
    const body = keys.map((k) => {
      const vals = cols.map((c) => (k in c[si][1] ? String(c[si][1][k]) : ''));
      const differs = new Set(vals).size > 1 && k !== '출처';
      if (S.onlyDiff && !differs) return '';
      return `<tr class="${differs ? 'differs' : ''}"><th>${k}</th>${vals.map((x) => `<td>${x}</td>`).join('')}</tr>`;
    }).join('');
    if (body) rows.push(`<tr class="section"><th colspan="${cols.length + 1}">${title}</th></tr>` + body);
  });
  $('settings').innerHTML = rows.join('') + '</tbody>';
}

// ---------- 단추 ----------
function chips(box, items, get, set, multi) {
  const el = $(box); el.innerHTML = '';
  for (const [id, label] of items) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.dataset.id = id;
    b.setAttribute(multi ? 'aria-pressed' : 'role', multi ? String(get(id)) : 'radio');
    if (!multi) b.setAttribute('aria-checked', String(get() === id));
    b.addEventListener('click', () => { set(id); for (const c of el.children) { if (multi) c.setAttribute('aria-pressed', String(get(c.dataset.id))); else c.setAttribute('aria-checked', String(String(get()) === c.dataset.id)); } });
    el.append(b);
  }
}

function build() {
  $('subject').textContent = M.title;
  chips('versions', M.versions.map((v, i) => [String(i), v.label]), () => String(S.ver), (id) => { S.ver = +id; partsChips(); poseChips(); applyMaterials(); pose(); layout(); if (!ref()) focus(); });
  chips('refs', [['-1', '자유 시점'], ...M.refs.map((r, i) => [String(i), r.label])], () => String(S.ref), (id) => { S.ref = +id; S.frame = 0; layout(); if (!ref()) focus(); });
  chips('modes', MODES, () => S.mode, (id) => { S.mode = id; layout(); });
  chips('shades', SHADES, () => S.shade, (id) => { S.shade = id; applyMaterials(); layout(); });
  chips('focus', [['body', '전신'], ['face', '얼굴']], () => S.focus, (id) => { S.focus = id; focus(); });
  partsChips(); poseChips(); settings();
  $('frame').addEventListener('input', (e) => { S.frame = +e.target.value; $('frame-out').textContent = ref().frames[S.frame].cam.yaw.toFixed(0) + '°'; dirty = true; });
  $('mix').addEventListener('input', (e) => { S.mix = +e.target.value; layout(); });
  for (const [id, k] of [['fit-scale', 's'], ['fit-x', 'x'], ['fit-y', 'y']]) $(id).addEventListener('input', (e) => { const r = ref(); S.fit[r.id] = { s: 1, x: 0, y: 0, ...S.fit[r.id], [k]: +e.target.value }; layout(); });
  $('fit-reset').addEventListener('click', () => { delete S.fit[ref().id]; layout(); });
  $('view-reset').addEventListener('click', resetView);
  $('gain').addEventListener('input', (e) => { S.gain = +e.target.value; $('gain-out').textContent = Math.round(S.gain * 100) + '%'; applyMaterials(); });
  $('time').addEventListener('input', () => { S.playing = false; pose(); });
  $('play').addEventListener('click', () => { S.playing = !S.playing; pose(); });
  $('only-diff').addEventListener('click', (e) => { S.onlyDiff = !S.onlyDiff; e.target.setAttribute('aria-pressed', S.onlyDiff); settings(); });
}

function partsChips() {
  const have = new Set(V[S.ver].meshes.map((m) => m.part));
  chips('parts', Object.entries(PART_NAMES).filter(([k]) => have.has(k)), (id) => !S.hidden[id], (id) => { S.hidden[id] = !S.hidden[id]; applyMaterials(); }, true);
}

function poseChips() {
  const names = V[S.ver].clips.map((c) => c.name);
  const bound = V[S.ver].bound;
  if (S.pose !== 'rest' && !names.includes(S.pose) && !(S.pose === 'bind' && bound)) S.pose = 'rest';
  chips('poses', [['rest', '쉬는 자세'], ...(bound ? [['bind', '묶은 자세 (T)']] : []), ...names.map((n) => [n, n])], () => S.pose, (id) => { S.pose = id; S.playing = false; pose(); });
}

// ---------- 잠긴 화면에서 옮기고 키우기 ----------
const touches = new Map();
const stage = $('stage');
function zoomAt(px, py, factor) {
  const v = S.view, rect = $('pane-model').getBoundingClientRect(), [pw, ph] = paneSize(), k0 = scale();
  const ix = v.cx + (px - rect.left - pw / 2) / k0, iy = v.cy + (py - rect.top - ph / 2) / k0;
  v.z = Math.min(Math.max(v.z * factor, 0.5), 24);
  const k = scale();
  v.cx = ix - (px - rect.left - pw / 2) / k; v.cy = iy - (py - rect.top - ph / 2) / k; dirty = true;
}
function local(e) {                // 나란히 놓았을 때 원본 칸을 잡아도 같은 자리가 움직이게, 잡은 칸을 기준으로 옮긴다
  const p = e.target.closest('.pane') || $('pane-model'), a = p.getBoundingClientRect(), b = $('pane-model').getBoundingClientRect();
  return [e.clientX - a.left + b.left, e.clientY - a.top + b.top];
}
stage.addEventListener('pointerdown', (e) => { if (!ref()) return; stage.setPointerCapture(e.pointerId); const [x, y] = local(e); touches.set(e.pointerId, { x, y, dx: x - e.clientX, dy: y - e.clientY }); });
stage.addEventListener('pointermove', (e) => {
  const t = touches.get(e.pointerId); if (!t || !ref() || !S.view) return;
  const x = e.clientX + t.dx, y = e.clientY + t.dy;
  if (touches.size === 1) { S.view.cx -= (x - t.x) / scale(); S.view.cy -= (y - t.y) / scale(); dirty = true; }
  else if (touches.size === 2) {
    const o = [...touches.entries()].find(([id]) => id !== e.pointerId)[1];
    const before = Math.hypot(t.x - o.x, t.y - o.y), after = Math.hypot(x - o.x, y - o.y);
    if (before > 0) zoomAt((x + o.x) / 2, (y + o.y) / 2, after / before);
    S.view.cx -= (x - t.x) / 2 / scale(); S.view.cy -= (y - t.y) / 2 / scale();
  }
  t.x = x; t.y = y;
});
for (const n of ['pointerup', 'pointercancel']) stage.addEventListener(n, (e) => { touches.delete(e.pointerId); });
stage.addEventListener('wheel', (e) => { if (!ref() || !S.view) return; e.preventDefault(); const [x, y] = local(e); zoomAt(x, y, Math.exp(-e.deltaY * 0.0015)); }, { passive: false });
stage.addEventListener('dblclick', () => { if (ref()) resetView(); });

new ResizeObserver(() => { if (M) layout(); }).observe(stage);

// ---------- 시작 ----------
const clock = new THREE.Clock();
function tick() {
  requestAnimationFrame(tick);
  const dt = clock.getDelta(), v = V[S.ver];
  if (v && v.action && S.playing) { v.mixer.update(dt); $('time').value = (v.action.time % v.action.getClip().duration) / v.action.getClip().duration; dirty = true; }
  if (dirty && M && V.length === M.versions.length) { dirty = false; render(); }
}

async function start() {
  try {
    M = await (await fetch('data/manifest.json')).json();
    const cache = new Map();
    for (const ver of M.versions) { status(`판을 읽는 중 (${V.length + 1}/${M.versions.length})`); V.push(await loadVersion(ver, cache)); }
    build(); applyMaterials(); pose(); layout(); focus();
    status(`판 ${M.versions.length}개 · 원본 ${M.refs.length}개`);
    window.bench = { S, M, V, layout, render: () => { dirty = true; } };
  } catch (err) { status('자료를 읽지 못했다: ' + err.message, true); console.error(err); }
  tick();
}
start();
