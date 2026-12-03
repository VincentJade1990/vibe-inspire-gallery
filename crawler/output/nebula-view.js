import * as THREE from 'https://unpkg.com/three@0.160.0/build/three.module.js';

// ==================== 全部：气泡星云 ====================
// 数据来自 gallery.html 的 window.__vbNebulaItems（真实灵感），不足 1200 条时用占位数据补齐。
// 真实气泡可点开现有详情；占位气泡点击后显示“示例数据”，不会跳外链。

const DOMAINS = [
  { name: '效率工具', color: '#a78bfa', glow: '#8b5cf6' },
  { name: '生活助手', color: '#f472b6', glow: '#ec4899' },
  { name: '小游戏', color: '#34d399', glow: '#10b981' },
  { name: '萌宠', color: '#fbbf24', glow: '#f59e0b' },
  { name: '内容创作', color: '#60a5fa', glow: '#3b82f6' },
  { name: '创意设计', color: '#22d3ee', glow: '#06b6d4' },
  { name: '传统文化', color: '#fb7185', glow: '#f43f5e' },
  { name: '数据可视化', color: '#a3e635', glow: '#84cc16' },
  { name: '其他', color: '#94a3b8', glow: '#64748b' }
];
const CENTERS_RAW = [
  [-820, -140, -180],
  [-620, 300, 130],
  [-390, -330, -60],
  [-160, 110, 260],
  [60, -210, -260],
  [260, 340, 60],
  [470, -110, -200],
  [700, 180, 180],
  [860, -290, 20]
];
// 星团之间收近一点，避免页面上出现大片空白
const CLUSTER_SCALE = 0.8;
const CENTERS = CENTERS_RAW.map(c => [c[0] * CLUSTER_SCALE, c[1] * CLUSTER_SCALE, c[2] * CLUSTER_SCALE]);

// 近景玻璃球：滚轮放大到团内后，小点会变成可读的大气泡
const SPHERE_MAX = 20;
const SPHERE_PALETTES = DOMAINS.map(d => {
  const c1 = new THREE.Color(d.color);
  const c2 = new THREE.Color(d.glow);
  const c3 = c1.clone().lerp(new THREE.Color('#ffffff'), 0.5);
  return [c1, c2, c3];
});
const SPHERE_VERT = `
  varying vec3 vNormal;
  varying vec3 vPosition;
  varying vec2 vUv;
  void main() {
    vNormal = normalize(normalMatrix * normal);
    vPosition = (modelViewMatrix * vec4(position, 1.0)).xyz;
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;
const SPHERE_FRAG = `
  uniform float uTime;
  uniform vec3 uColor1;
  uniform vec3 uColor2;
  uniform vec3 uColor3;
  uniform float uOpacity;
  varying vec3 vNormal;
  varying vec3 vPosition;
  varying vec2 vUv;
  vec3 thinFilmIridescence(float cosTheta, float filmThickness) {
    float phase = filmThickness * sqrt(1.0 - cosTheta * cosTheta) * 3.14159;
    float r = 0.5 + 0.5 * cos(phase);
    float g = 0.5 + 0.5 * cos(phase - 2.094);
    float b = 0.5 + 0.5 * cos(phase - 4.189);
    return vec3(r, g, b);
  }
  void main() {
    vec3 viewDir = normalize(-vPosition);
    vec3 normal = normalize(vNormal);
    float ndotv = abs(dot(viewDir, normal));
    float fresnel = pow(1.0 - ndotv, 1.5);
    float fresnelSoft = pow(1.0 - ndotv, 0.8);
    float filmThickness = 6.0 + sin(uTime * 0.8) * 3.0 + sin(uTime * 1.3 + vUv.x * 6.28) * 1.5;
    vec3 irid = thinFilmIridescence(ndotv, filmThickness);
    vec3 filmColor = mix(uColor1, uColor2, irid.r * 0.45);
    filmColor = mix(filmColor, uColor3, irid.g * 0.3);
    vec3 lightDir = normalize(vec3(1.0, 1.0, 2.0));
    vec3 halfDir = normalize(lightDir + viewDir);
    float spec = pow(max(dot(normal, halfDir), 0.0), 48.0);
    vec3 reflectDir = reflect(-viewDir, normal);
    float envSpec = pow(max(dot(reflectDir, vec3(0.0, 1.0, 0.0)), 0.0), 2.0);
    vec3 innerReflect = uColor2 * (1.0 - fresnelSoft) * 0.10;
    vec3 color = vec3(0.0);
    color += filmColor * fresnel * 1.45;
    color += vec3(1.0, 0.95, 0.9) * spec * 1.5;
    color += vec3(0.7, 0.8, 1.0) * envSpec * 0.22;
    color += uColor1 * fresnel * 0.16;
    color += innerReflect;
    float alpha = fresnel * uOpacity + spec * 0.45 + 0.05;
    alpha = clamp(alpha, 0.0, 0.9);
    float rim = pow(1.0 - ndotv, 4.0);
    color += vec3(0.9, 0.85, 1.0) * rim * 0.32;
    gl_FragColor = vec4(color, alpha);
  }
`;
const NAMES = ['阿澈','林深','Kiko','南屿','小满','晚风','江屿','夏树','青禾','山岚','木白','陆离','阿柚','知夏','星野','拾光','望舒','云舒'];
const SUBJECTS = ['咖啡','宠物','健身','考研','旅行','租房','菜谱','记账','穿搭','摄影','露营','手账','播客','独立开发','设计','剪辑','电商','招聘','养老','口腔','睡眠','备孕','装修','面试','留学','考公','驾照','球鞋','汉服','植物','乐器','桌游','花艺','烘焙','徒步','骑行','滑雪','冥想','瑜伽','跑步','篮球','滑板','茶艺'];
const FORMS = ['记录器','提醒助手','灵感收集器','素材管家','生成器','规划师','陪练','清单','地图','小站','工作台','小游戏','看板','教练','分析器','模拟器','归档器','陪跑营'];
const SUMMARIES = [
  '把 {s} 里零散的信息自动收拢成卡片，回看时一眼就能找到关键节点。',
  '用一个极简的 {s} 面板，把每天重复的动作变成一键完成。',
  '面向 {s} 新手的一页式引导，先给结论，再给可以照着做的步骤。',
  '把 {s} 的数据变成可视化时间线，能看出自己什么时候状态最好。',
  '一个可以和同好共享的 {s} 看板，进度、素材和想法放在同一处。'
];

const rnd = Math.random;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
// 标准正态分布：让团内气泡自然向外散开，而不是挤在球心
function gauss() {
  let u = 0, v = 0;
  while (!u) u = rnd();
  while (!v) v = rnd();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

let stage, host, canvas, labelsEl;
let renderer, scene, camera, group, points;
let posAttr, colorAttr, sizeAttr, alphaAttr, phaseAttr;
let items = [];
let labels = [];
let spherePool = [];
let bubbleLabelEls = [];
let sphereHits = [];
let nearActive = false;
const sphereTime = { value: 0 };
let inited = false;
let active = false;
let raf = 0;
let dpr = 1;
let filterState = { query: '', cats: [], platforms: [], active: false };
let cam = { yaw: 0.7, pitch: 0.18, dist: 1200, targetDist: 1200, drag: null, auto: true };
let lastPointer = null;
let hoveredIndex = -1;

function domainIndex(name) {
  const i = DOMAINS.findIndex(d => d.name === name);
  return i < 0 ? 8 : i;
}

/* ---------- 数据构建 ---------- */
function makeSynthetic(di, n) {
  const subject = SUBJECTS[n % SUBJECTS.length];
  const title = subject + FORMS[n % FORMS.length];
  const summary = SUMMARIES[n % SUMMARIES.length].replace('{s}', subject);
  return {
    id: 'sample-' + n,
    title: title,
    summary: summary,
    username: NAMES[n % NAMES.length],
    likes: Math.floor(6 + Math.pow(rnd(), 2.2) * 900),
    category: DOMAINS[di].name,
    platform_slug: 'other',
    sample: true
  };
}

function buildItems(real) {
  const target = 1200;
  const list = real.slice(0, target).map(c => Object.assign({}, c, { sample: false }));
  const per = 133;
  const counts = new Array(DOMAINS.length).fill(0);
  list.forEach(c => { counts[domainIndex(c.category)]++; });

  let n = 0;
  DOMAINS.forEach((d, di) => {
    while (counts[di] < per && list.length < target) {
      list.push(makeSynthetic(di, n++));
      counts[di]++;
    }
  });
  while (list.length < target) {
    const di = list.length % DOMAINS.length;
    list.push(makeSynthetic(di, n++));
    counts[di]++;
  }
  if (list.length > target) list.length = target;

  items = list.map((it, i) => {
    const di = domainIndex(it.category);
    const base = new THREE.Color(DOMAINS[di].color);
    const accent = new THREE.Color(DOMAINS[di].glow);
    const useAccent = rnd() < 0.2;
    const col = (useAccent ? accent : base).clone();
    col.offsetHSL((rnd() - 0.5) * 0.04, (rnd() - 0.5) * 0.08, (rnd() - 0.5) * 0.16);

    const c = CENTERS[di];
    const tail = rnd() < 0.12;
    const sd = tail ? 190 : 82;
    const x = c[0] + gauss() * sd * 1.1;
    const y = c[1] + gauss() * sd * 0.8;
    const z = c[2] + gauss() * sd * 0.9;

    return {
      data: it,
      domain: di,
      x: x, y: y, z: z,
      color: col,
      size: 4.2 + Math.min(1, (it.likes || 0) / 1200) * 2.8,
      alpha: 0.62,
      occ: 0,
      occT: 0,
      phase: rnd() * Math.PI * 2,
      visible: true
    };
  });
}

/* ---------- 渲染 ---------- */
function init() {
  stage = document.getElementById('nebulaStage');
  if (!stage) return;
  host = document.getElementById('nebulaCanvasHost');
  labelsEl = document.getElementById('nebulaLabels');
  canvas = document.createElement('canvas');
  host.appendChild(canvas);

  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(55, 1, 1, 4000);
  camera.position.set(0, 0, cam.dist);
  renderer = new THREE.WebGLRenderer({ canvas: canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  dpr = renderer.getPixelRatio();

  group = new THREE.Group();
  scene.add(group);
  scene.add(createStarField());

  const geo = new THREE.BufferGeometry();
  posAttr = new THREE.BufferAttribute(new Float32Array(1200 * 3), 3);
  colorAttr = new THREE.BufferAttribute(new Float32Array(1200 * 3), 3);
  sizeAttr = new THREE.BufferAttribute(new Float32Array(1200), 1);
  alphaAttr = new THREE.BufferAttribute(new Float32Array(1200), 1);
  phaseAttr = new THREE.BufferAttribute(new Float32Array(1200), 1);
  geo.setAttribute('position', posAttr);
  geo.setAttribute('aColor', colorAttr);
  geo.setAttribute('aSize', sizeAttr);
  geo.setAttribute('aAlpha', alphaAttr);
  geo.setAttribute('aPhase', phaseAttr);

  const mat = new THREE.ShaderMaterial({
    uniforms: { uPixelRatio: { value: dpr }, uTime: { value: 0 } },
    vertexShader: `
      attribute vec3 aColor;
      attribute float aSize;
      attribute float aAlpha;
      attribute float aPhase;
      uniform float uPixelRatio;
      uniform float uTime;
      varying vec3 vColor;
      varying float vAlpha;
      void main() {
        vec3 p = position;
        // 单粒气泡的轻微漂浮：竖向为主，水平带一点摆动
        p.y += sin(uTime * 0.9 + aPhase) * 3.6;
        p.x += cos(uTime * 0.6 + aPhase) * 2.2;
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        gl_PointSize = clamp(aSize * (680.0 / max(1.0, -mv.z)) * uPixelRatio, 2.0, 26.0);
        gl_Position = projectionMatrix * mv;
        vColor = aColor;
        vAlpha = aAlpha;
      }
    `,
    fragmentShader: `
      varying vec3 vColor;
      varying float vAlpha;
      void main() {
        vec2 uv = gl_PointCoord - 0.5;
        float d = length(uv);
        if (d > 0.5) discard;
        float edge = smoothstep(0.5, 0.34, d);
        float rim = smoothstep(0.26, 0.44, d) * smoothstep(0.5, 0.42, d);
        float hl = smoothstep(0.2, 0.0, length(uv - vec2(-0.14, -0.12)));
        vec3 col = vColor + vec3(hl * 0.4) + vColor * rim * 0.55;
        gl_FragColor = vec4(col, vAlpha * edge);
      }
    `,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending
  });
  points = new THREE.Points(geo, mat);
  group.add(points);

  // 每团两层柔光
  const glowTex = makeGlowTexture();
  DOMAINS.forEach((d, i) => {
    const c = CENTERS[i];
    const outer = new THREE.Sprite(new THREE.SpriteMaterial({
      map: glowTex, color: new THREE.Color(d.glow),
      transparent: true, opacity: 0.2, depthWrite: false, depthTest: false,
      blending: THREE.AdditiveBlending
    }));
    outer.position.set(c[0], c[1], c[2]);
    outer.scale.set(350, 350, 1);
    group.add(outer);

    const inner = new THREE.Sprite(new THREE.SpriteMaterial({
      map: glowTex, color: new THREE.Color(d.color),
      transparent: true, opacity: 0.12, depthWrite: false, depthTest: false,
      blending: THREE.AdditiveBlending
    }));
    inner.position.set(c[0], c[1], c[2]);
    inner.scale.set(165, 165, 1);
    group.add(inner);
  });

  buildLabels();
  buildSpheres();
  resize();
  bindEvents();
  inited = true;
  if (window.__vbNebulaItems) rebuild();
  loop();
  if (document.body.classList.contains('nebula-active')) show();
}

function buildSpheres() {
  const geo = new THREE.SphereGeometry(0.5, 24, 24);
  for (let i = 0; i < SPHERE_MAX; i++) {
    const mat = new THREE.ShaderMaterial({
      uniforms: {
        uTime: sphereTime,
        uColor1: { value: new THREE.Vector3(0.6, 0.2, 0.9) },
        uColor2: { value: new THREE.Vector3(0.95, 0.4, 0.7) },
        uColor3: { value: new THREE.Vector3(0.4, 0.6, 1.0) },
        uOpacity: { value: 0.85 }
      },
      vertexShader: SPHERE_VERT,
      fragmentShader: SPHERE_FRAG,
      transparent: true,
      depthWrite: false,
      side: THREE.FrontSide
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.visible = false;
    group.add(mesh);
    spherePool.push({ mesh: mesh, item: null, cur: 1, alpha: 0, cand: null, goneAt: 0 });
  }

  bubbleLabelEls = [];
  for (let i = 0; i < SPHERE_MAX; i++) {
    const el = document.createElement('div');
    el.className = 'nebula-bubble-label';
    el.style.opacity = '0';
    labelsEl.appendChild(el);
    bubbleLabelEls.push(el);
  }
}

const _wv = new THREE.Vector3();
const _proj = new THREE.Vector3();

// 近景：把视野内的气泡升级成玻璃球，并让被球盖住的小点淡出
function updateSpheres(now) {
  const W = window.innerWidth, H = window.innerHeight;
  const sk = (H * 0.5) / Math.tan(camera.fov * Math.PI / 360);
  const fade = clamp((980 - cam.dist) / 220, 0, 1);
  nearActive = fade > 0.001;
  const cands = [];
  if (nearActive) {
    for (let i = 0; i < items.length; i++) {
      const it = items[i];
      it.occT = 0;
      if (it.alpha < 0.05) continue;
      _wv.set(it.x, it.y, it.z).applyMatrix4(group.matrixWorld);
      const dist = _wv.distanceTo(camera.position);
      if (dist < 1) continue;
      const px = Math.min(132, it.size * 5.0 * sk / dist);
      if (px < 28) continue;
      _proj.copy(_wv).project(camera);
      if (_proj.z < -1 || _proj.z > 1) continue;
      const sx = (_proj.x * 0.5 + 0.5) * W;
      const sy = (-_proj.y * 0.5 + 0.5) * H;
      if (sx < -30 || sx > W + 30 || sy < 20 || sy > H - 40) continue;
      cands.push({ it: it, px: px, dist: dist, sx: sx, sy: sy });
    }
  }

  const map = new Map();
  cands.forEach(c => map.set(c.it, c));

  // 已占用的槽位保持黏性，离开视野一小段时间后才释放，避免闪动
  for (let s = 0; s < SPHERE_MAX; s++) {
    const slot = spherePool[s];
    if (!slot.item) continue;
    const c0 = map.get(slot.item);
    if (c0) { slot.cand = c0; slot.goneAt = 0; }
    else {
      slot.cand = null;
      if (!slot.goneAt) slot.goneAt = now;
      if (now - slot.goneAt > 0.6) {
        slot.item = null;
        slot.mesh.visible = false;
        slot.mesh.userData.item = null;
        slot.alpha = 0;
      }
    }
  }

  const accepted = [];
  spherePool.forEach(sl => {
    if (sl.item && sl.cand) accepted.push({ x: sl.cand.sx, y: sl.cand.sy, r: sl.cand.px * 0.5 });
  });

  // 只补空槽，新球与已有球保持屏幕间距
  cands.sort((a, b) => a.dist - b.dist);
  const used = new Set();
  spherePool.forEach(sl => { if (sl.item) used.add(sl.item); });
  for (let s = 0; s < SPHERE_MAX; s++) {
    const slot = spherePool[s];
    if (slot.item) continue;
    for (let k = 0; k < cands.length; k++) {
      const cc = cands[k];
      if (used.has(cc.it)) continue;
      const overlapped = accepted.some(a =>
        Math.hypot(a.x - cc.sx, a.y - cc.sy) < (a.r + cc.px * 0.5) * 0.88
      );
      if (overlapped) continue;
      slot.item = cc.it;
      slot.cand = cc;
      slot.goneAt = 0;
      slot.cur = cc.px * cc.dist / sk * 0.8;
      slot.mesh.userData.item = cc.it;
      used.add(cc.it);
      accepted.push({ x: cc.sx, y: cc.sy, r: cc.px * 0.5 });
      const pal = SPHERE_PALETTES[cc.it.domain % SPHERE_PALETTES.length];
      const u1 = slot.mesh.material.uniforms.uColor1.value;
      const u2 = slot.mesh.material.uniforms.uColor2.value;
      const u3 = slot.mesh.material.uniforms.uColor3.value;
      u1.set(pal[0].r, pal[0].g, pal[0].b);
      u2.set(pal[1].r, pal[1].g, pal[1].b);
      u3.set(pal[2].r, pal[2].g, pal[2].b);
      break;
    }
  }

  sphereHits = [];
  for (let s = 0; s < SPHERE_MAX; s++) {
    const slot = spherePool[s];
    if (!slot.item) continue;
    const cd = slot.cand;
    if (!cd) {
      slot.alpha += (0 - slot.alpha) * 0.18;
      slot.mesh.material.uniforms.uOpacity.value = 0.9 * slot.alpha;
      if (slot.alpha < 0.02) slot.mesh.visible = false;
      continue;
    }
    const targetOpacity = clamp((cd.px - 24) / 16, 0, 1);
    const targetScale = cd.px * cd.dist / sk;
    slot.cur += (targetScale - slot.cur) * 0.14;
    slot.alpha += (targetOpacity - slot.alpha) * 0.16;

    const ph = slot.item.phase || 0;
    slot.mesh.position.set(
      slot.item.x + Math.cos(now * 0.6 + ph) * 2.2,
      slot.item.y + Math.sin(now * 0.9 + ph) * 3.6,
      slot.item.z
    );
    slot.mesh.scale.setScalar(slot.cur);
    slot.mesh.material.uniforms.uOpacity.value = 0.9 * slot.alpha;
    slot.mesh.visible = slot.alpha > 0.02;
    slot.item.occT = Math.max(slot.item.occT, slot.alpha);

    if (slot.mesh.visible) {
      sphereHits.push({
        item: slot.item, x: cd.sx, y: cd.sy,
        r: slot.cur * 0.5 * sk / Math.max(cd.dist, 1), a: slot.alpha
      });
    }
  }

  // 球体覆盖范围内的小点淡出，避免泡心残留碎点
  if (sphereHits.length) {
    for (let i = 0; i < items.length; i++) {
      const it = items[i];
      if (it.alpha < 0.05) continue;
      _proj.set(it.x, it.y, it.z).applyMatrix4(group.matrixWorld).project(camera);
      if (_proj.z < -1 || _proj.z > 1) continue;
      const sx = (_proj.x * 0.5 + 0.5) * W;
      const sy = (-_proj.y * 0.5 + 0.5) * H;
      for (let h = 0; h < sphereHits.length; h++) {
        const hit = sphereHits[h];
        if (Math.hypot(sx - hit.x, sy - hit.y) < hit.r * 0.92) { it.occT = 1; break; }
      }
    }
  }
}

function applyPointOcc() {
  let changed = false;
  for (let i = 0; i < items.length; i++) {
    const it = items[i];
    const target = nearActive ? it.occT : 0;
    it.occ += (target - it.occ) * 0.2;
    if (it.occ < 0.001) it.occ = 0;
    const v = it.alpha * (1 - it.occ);
    if (Math.abs(alphaAttr.array[i] - v) > 0.002) {
      alphaAttr.array[i] = v;
      changed = true;
    }
  }
  if (changed) alphaAttr.needsUpdate = true;
}

function updateBubbleLabels() {
  bubbleLabelEls.forEach(el => { el.style.opacity = '0'; });
  if (!sphereHits.length) return;
  const H = window.innerHeight;
  const shown = [];
  for (let i = 0; i < sphereHits.length && shown.length < SPHERE_MAX; i++) {
    const h = sphereHits[i];
    if (h.r < 26 || h.a < 0.4) continue;
    if (h.y < 70 || h.y > H - 80) continue;
    let ok = true;
    for (let k = 0; k < shown.length; k++) {
      if (Math.hypot(shown[k].x - h.x, shown[k].y - h.y) < (shown[k].r + h.r) * 0.85) { ok = false; break; }
    }
    if (!ok) continue;
    shown.push(h);
  }
  shown.forEach((h, idx) => {
    const el = bubbleLabelEls[idx];
    if (!el) return;
    el.textContent = h.item.data.title || '';
    el.style.maxWidth = Math.max(72, h.r * 1.9) + 'px';
    el.style.fontSize = clamp(h.r * 0.22, 11, 15).toFixed(1) + 'px';
    el.style.transform = 'translate(-50%,-50%) translate(' + h.x.toFixed(1) + 'px,' + h.y.toFixed(1) + 'px)';
    el.style.opacity = (Math.min(1, h.a) * 0.95).toFixed(2);
  });
}

function createStarField() {
  const n = 700;
  const arr = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const r = 1500 + rnd() * 1100;
    const theta = rnd() * Math.PI * 2;
    const phi = Math.acos(2 * rnd() - 1);
    arr[i * 3] = r * Math.sin(phi) * Math.cos(theta);
    arr[i * 3 + 1] = r * Math.cos(phi);
    arr[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(arr, 3));
  const mat = new THREE.PointsMaterial({
    color: 0xb9c6ff, size: 3.2, sizeAttenuation: true,
    transparent: true, opacity: 0.32, depthWrite: false,
    blending: THREE.AdditiveBlending
  });
  const stars = new THREE.Points(geo, mat);
  stars.rotation.x = 0.3;
  return stars;
}

function makeGlowTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const ctx = c.getContext('2d');
  const g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  g.addColorStop(0, 'rgba(255,255,255,0.85)');
  g.addColorStop(0.16, 'rgba(255,255,255,0.46)');
  g.addColorStop(0.34, 'rgba(255,255,255,0.22)');
  g.addColorStop(0.52, 'rgba(255,255,255,0.1)');
  g.addColorStop(0.72, 'rgba(255,255,255,0.035)');
  g.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}

function buildLabels() {
  labelsEl.innerHTML = '';
  labels = DOMAINS.map((d, i) => {
    const el = document.createElement('div');
    el.className = 'nebula-label';
    el.innerHTML = '<b>' + d.name + '</b><span>0 条</span>';
    labelsEl.appendChild(el);
    return { el: el, idx: i, count: el.querySelector('span') };
  });
}

function rebuild() {
  const real = window.__vbNebulaItems || [];
  if (!real.length) return;
  buildItems(real);
  updateBuffers();
  updateLabelCounts();
  applyFilter();
}

function updateBuffers() {
  const n = items.length;
  for (let i = 0; i < n; i++) {
    const it = items[i];
    posAttr.array[i * 3] = it.x;
    posAttr.array[i * 3 + 1] = it.y;
    posAttr.array[i * 3 + 2] = it.z;
    colorAttr.array[i * 3] = it.color.r;
    colorAttr.array[i * 3 + 1] = it.color.g;
    colorAttr.array[i * 3 + 2] = it.color.b;
    sizeAttr.array[i] = it.size;
    alphaAttr.array[i] = it.alpha * (1 - it.occ);
    phaseAttr.array[i] = it.phase;
  }
  posAttr.needsUpdate = true;
  colorAttr.needsUpdate = true;
  sizeAttr.needsUpdate = true;
  alphaAttr.needsUpdate = true;
  phaseAttr.needsUpdate = true;
}

function updateAlphaBuffer() {
  for (let i = 0; i < items.length; i++) alphaAttr.array[i] = items[i].alpha * (1 - items[i].occ);
  alphaAttr.needsUpdate = true;
}

function updateLabelCounts() {
  const counts = new Array(DOMAINS.length).fill(0);
  items.forEach(it => { if (it.alpha > 0.01) counts[it.domain]++; });
  labels.forEach((l, i) => {
    l.count.textContent = counts[i] + ' 条';
    l.el.style.opacity = counts[i] ? '1' : '0';
  });
}

function resize() {
  if (!renderer) return;
  const w = window.innerWidth;
  const h = window.innerHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}

function bindEvents() {
  window.addEventListener('resize', resize);

  canvas.addEventListener('pointerdown', e => {
    cam.drag = { x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, moved: false };
    canvas.setPointerCapture && canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', e => {
    if (!cam.drag) return;
    const dx = e.clientX - cam.drag.x;
    const dy = e.clientY - cam.drag.y;
    if (Math.abs(e.clientX - cam.drag.sx) + Math.abs(e.clientY - cam.drag.sy) > 5) cam.drag.moved = true;
    cam.yaw += dx * 0.004;
    cam.pitch = clamp(cam.pitch + dy * 0.003, -0.5, 0.5);
    cam.drag.x = e.clientX;
    cam.drag.y = e.clientY;
  });
  canvas.addEventListener('pointerup', e => {
    if (cam.drag && !cam.drag.moved) pick(e.clientX, e.clientY);
    cam.drag = null;
  });
  canvas.addEventListener('pointercancel', () => { cam.drag = null; });
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    // 指数缩放：和 demo 一样可以一路推进到团内
    cam.targetDist = clamp(cam.targetDist * Math.exp(e.deltaY * 0.0012), 130, 2400);
  }, { passive: false });
}

function pick(clientX, clientY) {
  if (!items.length) return;
  const rect = canvas.getBoundingClientRect();
  const ndc = new THREE.Vector2(
    ((clientX - rect.left) / rect.width) * 2 - 1,
    -((clientY - rect.top) / rect.height) * 2 + 1
  );
  const ray = new THREE.Raycaster();
  ray.setFromCamera(ndc, camera);

  // 近景大气泡优先
  const meshes = [];
  spherePool.forEach(sl => { if (sl.mesh.visible && sl.item) meshes.push(sl.mesh); });
  if (meshes.length) {
    const sh = ray.intersectObjects(meshes, false);
    if (sh.length) {
      const slot = spherePool.find(sl => sl.mesh === sh[0].object);
      if (slot && slot.item) { openItem(slot.item); return; }
    }
  }

  ray.params.Points.threshold = 16;
  const hits = ray.intersectObject(points, false);
  for (let i = 0; i < hits.length; i++) {
    const idx = hits[i].index;
    const it = items[idx];
    if (!it || it.alpha < 0.05 || it.occ > 0.6) continue;
    openItem(it);
    return;
  }
}

function openItem(it) {
  const d = it.data;
  if (d.sample) { showSample(d); return; }
  if (typeof window.openDetail === 'function') {
    const raw = d.raw || d;
    raw.difficulty = raw.difficulty || '—';
    window.openDetail(raw);
  }
}

function showSample(d) {
  let el = document.getElementById('nebulaSample');
  if (!el) {
    el = document.createElement('div');
    el.id = 'nebulaSample';
    el.className = 'nebula-sample';
    document.body.appendChild(el);
    el.addEventListener('click', ev => {
      if (ev.target === el || ev.target.classList.contains('nebula-sample-close')) el.classList.remove('show');
    });
  }
  el.innerHTML =
    '<div class="nebula-sample-card">' +
    '<button class="nebula-sample-close">×</button>' +
    '<span class="nebula-sample-badge">示例数据</span>' +
    '<h3>' + escapeHtml(d.title) + '</h3>' +
    '<p>' + escapeHtml(d.summary || '') + '</p>' +
    '<div class="nebula-sample-meta">' + escapeHtml(d.username || '匿名') + ' · ' + escapeHtml(d.category) + ' · ♥ ' + (d.likes || 0) + '</div>' +
    '</div>';
  el.classList.add('show');
}

function escapeHtml(s) {
  return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

function loop(now) {
  raf = requestAnimationFrame(loop);
  if (!active || !renderer) return;
  now = now || performance.now();
  // 远景自转快一些，拉近后放慢，但不会完全停住
  if (cam.auto && !cam.drag) cam.yaw += cam.dist > 1000 ? 0.00032 : 0.00014;
  cam.dist += (cam.targetDist - cam.dist) * 0.08;
  camera.position.set(0, 0, cam.dist);
  group.rotation.y = cam.yaw;
  group.rotation.x = cam.pitch;
  group.updateMatrixWorld(true);
  sphereTime.value = now * 0.001;
  points.material.uniforms.uTime.value = now * 0.001;
  updateSpheres(now * 0.001);
  applyPointOcc();
  renderer.render(scene, camera);
  updateLabelPositions();
  updateBubbleLabels();
}

function updateLabelPositions() {
  if (!labels.length) return;
  const w = window.innerWidth, h = window.innerHeight;
  const v = new THREE.Vector3();
  labels.forEach(l => {
    // 近景时把画面让给气泡标题
    if (cam.dist < 900) { l.el.style.opacity = '0'; return; }
    const c = CENTERS[l.idx];
    v.set(c[0], c[1], c[2]).applyMatrix4(group.matrixWorld).project(camera);
    if (v.z > 1) { l.el.style.opacity = '0'; return; }
    l.el.style.opacity = l.count.textContent === '0 条' ? '0' : '1';
    l.el.style.transform = 'translate(-50%,-50%) translate(' + ((v.x * 0.5 + 0.5) * w) + 'px,' + ((-v.y * 0.5 + 0.5) * h) + 'px)';
  });
}

/* ---------- 筛选 ---------- */
function setFilter(f) {
  filterState = {
    query: (f && f.query || '').toLowerCase(),
    cats: (f && f.cats) || [],
    platforms: (f && f.platforms) || [],
    active: !!(f && f.active)
  };
  applyFilter();
}

function applyFilter() {
  if (!items.length) return;
  const q = filterState.query;
  const cats = filterState.cats;
  const plats = filterState.platforms;
  items.forEach(it => {
    const d = it.data;
    let ok = true;
    if (q) {
      const text = ((d.title || '') + ' ' + (d.summary || '') + ' ' + (d.username || '')).toLowerCase();
      ok = text.indexOf(q) >= 0;
    }
    if (ok && cats.length) ok = cats.indexOf(d.category) >= 0;
    if (ok && plats.length) ok = plats.indexOf(d.platform_slug) >= 0;
    if (filterState.active && d.sample) ok = false;
    it.alpha = ok ? 0.62 : 0;
  });
  updateAlphaBuffer();
  updateLabelCounts();
}

/* ---------- 对外 ---------- */
export function show() {
  if (!inited) init();
  if (!stage) return;
  active = true;
  stage.classList.add('show');
  document.body.classList.add('nebula-active');
  resize();
}
export function hide() {
  active = false;
  if (stage) stage.classList.remove('show');
  document.body.classList.remove('nebula-active');
}
export function rebuildNebula() { if (inited) rebuild(); }

window.VibeNebula = { show: show, hide: hide, setFilter: setFilter, rebuild: rebuildNebula };

window.addEventListener('vb:data-ready', () => {
  if (!inited) return;
  rebuild();
});

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', () => { if (!inited) init(); });
} else {
  init();
}
