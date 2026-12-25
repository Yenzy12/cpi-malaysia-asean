/* =====================================================================
   scene.js - the three.js layer (r149). Two separate things:
   1. Backdrop: a length of songket cloth that moves slowly behind the
      pages. It is decoration only and carries no data.
   2. The 3D chart on "The scores in 3D": one ribbon per ASEAN country,
      2012 to 2025, height = CPI score. It is drawn inside its own box
      (.sk-view) with names, scores, years and a 0-100 scale.
   Public API used by app.js: setSceneMode, sceneSelect, sceneControl and
   the "scene:state" event.
   ===================================================================== */
(function () {
  const canvas = document.getElementById("stage");
  if (!window.THREE || !canvas || !window.STATS) return;
  const T = THREE, S = window.STATS, M = S.matrix;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  let renderer;
  try {
    renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  } catch (e) { return; } // no WebGL: the page still works on its plain background
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75));
  renderer.outputEncoding = T.LinearEncoding; // the shaders write display colours directly

  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(36, 1, 0.1, 200);

  // ---------- layout ----------
  const nY = M.years.length, nC = M.countries.length;
  const SX = 1.2, SZ = 1.42, W = 1.02, H = 0.08, SEG = 12, SOLID = 0.3, FR = 1.9;
  const x0 = -((nY - 1) * SX) / 2, z0 = -((nC - 1) * SZ) / 2;
  const mysRow = M.countries.indexOf("Malaysia");
  const cx = (yi) => x0 + yi * SX, cz = (ci) => z0 + ci * SZ;
  const root = new T.Group(); scene.add(root);

  // ---------- one country's score as a continuous line that is exact at every year ----------
  function curveOf(row) {
    const known = row.map((v, i) => (v == null ? null : [i, v])).filter(Boolean);
    const n = known.length, d = [], m = [];
    for (let i = 0; i < n - 1; i++) d.push((known[i + 1][1] - known[i][1]) / (known[i + 1][0] - known[i][0]));
    for (let i = 0; i < n; i++) { // monotone tangents: never overshoots a real score
      if (i === 0) m.push(d[0]); else if (i === n - 1) m.push(d[n - 2]);
      else m.push(d[i - 1] * d[i] <= 0 ? 0 : 2 * d[i - 1] * d[i] / (d[i - 1] + d[i]));
    }
    const at = (u) => {
      if (u <= known[0][0]) return known[0][1];
      if (u >= known[n - 1][0]) return known[n - 1][1];
      let k = 0; while (u > known[k + 1][0]) k++;
      const h = known[k + 1][0] - known[k][0], s = (u - known[k][0]) / h, s2 = s * s, s3 = s2 * s;
      return (2 * s3 - 3 * s2 + 1) * known[k][1] + (s3 - 2 * s2 + s) * h * m[k] + (-2 * s3 + 3 * s2) * known[k + 1][1] + (s3 - s2) * h * m[k + 1];
    };
    const has = (i) => i < 0 || i > nY - 1 ? true : row[i] != null;
    const present = (u) => { // years without a published score stay a real gap in the cloth
      const a = Math.floor(u), b = Math.ceil(u);
      if (has(a) && has(b)) return 1;
      const r = Math.round(u); return has(r) && Math.abs(u - r) < 0.3 ? 1 : 0;
    };
    return { at, present, base: known[0][1] };
  }

  // ---------- shaders ----------
  const COMMON = `
    uniform float uTime, uGold, uDim, uTeal, uReveal, uGlint, uMotion;
    varying float vU, vV, vS, vP, vFog;
    vec3 ramp(float s){ // same dark-wine to pearl ramp as the heatmap
      vec3 a=vec3(.33,.11,.22), b=vec3(.62,.34,.42), c=vec3(.97,.89,.85);
      float k=clamp((s-14.)/72.,0.,1.); return k<.45?mix(a,b,k/.45):mix(b,c,(k-.45)/.55); }
    vec3 cloth(){ vec3 c=mix(ramp(vS),vec3(.86,.57,.13),uGold); return mix(c,vec3(.13,.68,.63),uTeal); }`;
  const VERT = `
    attribute float aU, aV, aS, aP, aC, aSl, aSlC;
    uniform float uMorph; varying vec3 vN, vT, vW;
    ${COMMON}
    void main(){
      vU=aU; vV=aV; vS=aS; vP=aP;
      vec3 p=position; p.y=mix(position.y,aC,uMorph);
      float sl=mix(aSl,aSlC,uMorph);
      float d=max(0.,max(-${SOLID.toFixed(2)}-aU, aU-${(nY - 1 + SOLID).toFixed(2)}));
      p.y+=-d*d*.42+sin(uTime*1.3+aV*8.+aU*1.7+modelMatrix[3].z)*.13*d*uMotion;
      p.z+=sin(uTime*.9+aV*13.+modelMatrix[3].z*2.)*.10*d*uMotion;
      vec4 w=modelMatrix*vec4(p,1.); vW=w.xyz;
      vN=normalize(vec3(-sl,1.,(aV-.5)*1.1)); vT=normalize(vec3(1.,sl,0.));
      vec4 mv=viewMatrix*w; vFog=smoothstep(60.,140.,-mv.z);
      gl_Position=projectionMatrix*mv; }`;
  const FRAG = `
    precision highp float;
    uniform float uHover; varying vec3 vN, vT, vW;
    ${COMMON}
    float aa(float d,float w){ return 1.-smoothstep(-w,w,d); }
    void main(){
      if(vP<.5||vU>uReveal) discard;
      float d=max(0.,max(-${SOLID.toFixed(2)}-vU, vU-${(nY - 1 + SOLID).toFixed(2)}));
      vec3 V=normalize(cameraPosition-vW), L=normalize(vec3(-.45,.8,.55)), Hf=normalize(L+V);
      vec3 n=normalize(vN);
      vec3 base=cloth();
      // warp and weft
      float tv=vV*26., tu=vU*24.; float fw=clamp(1.-max(fwidth(tv),fwidth(tu))*1.1,0.,1.);
      float over=mod(floor(tv)+floor(tu),2.);
      float rib=mix(abs(sin(tv*3.14159)),abs(sin(tu*3.14159)),over);
      float weave=mix(1.,.70+.38*rib,fw);
      // songket motif: nested diamonds down the middle, bamboo-shoot points on both edges
      vec2 c=vec2(fract(vU*2.+.5)-.5,(vV-.5)*1.12);
      float r=abs(c.x)+abs(c.y), w=max(fwidth(r),.002);
      float m=aa(abs(r-.36)-.032,w)+aa(r-.13,w)+aa(abs(r-.235)-.016,w);
      float e=min(vV,1.-vV), q=abs(fract(vU*6.)-.5)*2., g=e-.15*(1.-q)-.025;
      m+=aa(g,max(fwidth(g),.002)); m=clamp(m,0.,1.);
      float fringe=smoothstep(0.,.06,d);
      m*=1.-fringe;
      vec3 col=mix(base,mix(base*1.22+.03,vec3(1.,.87,.52),uGold),m*mix(.5,.95,uGold));
      col*=mix(1.,mix(.92,.62,uGold),(1.-m)*(1.-fringe));
      // silk light: highlight runs across the thread direction
      float dif=.42+.62*abs(dot(n,L));
      float th=dot(normalize(vT),Hf); float sheen=pow(max(0.,1.-th*th),38.)*max(0.,.35+.65*abs(dot(n,Hf)));
      col=col*dif*weave+mix(vec3(.30,.20,.22),vec3(.62,.42,.14),uGold)*sheen*(.45+.8*m*uGold);
      // a glint travels along the thread; the weaving edge is lit on load
      col+=base*exp(-pow((vU-uGlint)*1.1,2.))*mix(.22,.75,uGold);
      col+=vec3(1.,.8,.45)*exp(-max(0.,uReveal-vU)*3.5)*.8*step(uReveal,${(nY + 1).toFixed(1)});
      // hovered year
      col+=vec3(.55,.45,.35)*aa(abs(vU-uHover)-.42,.04)*.8;
      float a=1.;
      if(d>0.){ float t=abs(fract(vV*17.)-.5)*2.; a=mix(1.,aa(t-.52,fwidth(vV*17.)*2.+.02),fringe)*(1.-smoothstep(.5,${(FR - SOLID).toFixed(2)},d)); }
      a*=uDim*(1.-vFog*.75);
      if(a<.02) discard;
      gl_FragColor=vec4(mix(col,vec3(.20,.05,.13),vFog*.7),a); }`;
  // fine vertical warp threads that tie every ribbon to the ground, so height reads as height
  const WARP_FRAG = `
    precision highp float; varying vec3 vN, vT, vW;
    ${COMMON}
    void main(){
      if(vP<.5||vU>uReveal||vU<0.||vU>${(nY - 1).toFixed(1)}) discard;
      float f=fract(vU*8.+.5)-.5, w=fwidth(vU*8.);
      float line=1.-smoothstep(0.,w*1.3+.03,abs(f));
      float yr=abs(fract(vU+.5)-.5), y=1.-smoothstep(0.,fwidth(vU)*1.4+.006,yr);
      float a=(line*.20+y*.40)*pow(vV,1.6)*mix(.75,1.5,uGold)*uDim*(1.-vFog);
      if(a<.004) discard;
      gl_FragColor=vec4(cloth()*1.15,a); }`;

  // ---------- build the ribbons ----------
  const ribbons = [];
  const U0 = -FR, U1 = nY - 1 + FR, nU = Math.round((U1 - U0) * SEG);
  M.countries.forEach((country, ci) => {
    const row = M.scores[ci], cv = curveOf(row), isM = ci === mysRow;
    const uni = {
      uTime: { value: 0 }, uGold: { value: isM ? 1 : 0 }, uTeal: { value: 0 }, uDim: { value: 1 }, uMorph: { value: 0 },
      uReveal: { value: reduce ? 99 : -3 }, uGlint: { value: -9 }, uHover: { value: -99 }, uMotion: { value: reduce ? 0 : 1 },
    };
    const make = (rows, yOf, zOf) => {
      const pos = [], A = { aU: [], aV: [], aS: [], aP: [], aC: [], aSl: [], aSlC: [] }, idx = [];
      for (let i = 0; i <= nU; i++) {
        const u = U0 + (i / nU) * (U1 - U0), s = cv.at(u), e = 0.04;
        const dS = (cv.at(u + e) - cv.at(u - e)) / (2 * e) / SX;
        const change = 3.1 + (s - cv.base) * 0.24;
        for (let j = 0; j <= rows; j++) {
          const v = j / rows;
          pos.push(cx(u), yOf(s * H, v), zOf(v));
          A.aU.push(u); A.aV.push(v); A.aS.push(s); A.aP.push(cv.present(u)); A.aC.push(yOf(change, v));
          A.aSl.push(dS * H); A.aSlC.push(dS * 0.24);
        }
      }
      for (let i = 0; i < nU; i++) for (let j = 0; j < rows; j++) {
        const a = i * (rows + 1) + j, b = a + rows + 1; idx.push(a, b, a + 1, b, b + 1, a + 1);
      }
      const g = new T.BufferGeometry(); g.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
      Object.entries(A).forEach(([k, v]) => g.setAttribute(k, new T.Float32BufferAttribute(v, 1)));
      g.setIndex(idx); return g;
    };
    const mat = (frag, depth) => new T.ShaderMaterial({ uniforms: uni, vertexShader: VERT, fragmentShader: frag,
      transparent: true, side: T.DoubleSide, depthWrite: depth, extensions: { derivatives: true } });
    const mesh = new T.Mesh(make(6, (y) => y, (v) => (v - 0.5) * W), mat(FRAG, true));
    const warp = new T.Mesh(make(1, (y, v) => y * v, () => 0), mat(WARP_FRAG, false));
    mesh.position.z = warp.position.z = cz(ci); mesh.frustumCulled = warp.frustumCulled = false;
    mesh.userData = { country, ci }; root.add(warp, mesh);
    ribbons.push({ country, ci, isM, row, uni, mesh, dim: 1, teal: 0 });
  });

  // ---------- ground: dark cloth scattered with small woven flowers ----------
  const ground = new T.Mesh(new T.PlaneGeometry(90, 90), new T.ShaderMaterial({
    transparent: true, depthWrite: false, extensions: { derivatives: true },
    vertexShader: `varying vec2 p; void main(){ p=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: `precision highp float; varying vec2 p; void main(){
      vec2 g=p/1.6; g.x+=.5*mod(floor(g.y),2.); vec2 c=abs(fract(g)-.5); float r=c.x+c.y, w=fwidth(r)+.004;
      float m=(1.-smoothstep(.055-w,.055+w,r))+(1.-smoothstep(.010,.010+w,abs(r-.11)));
      float f=1.-smoothstep(6.,30.,length(p)); gl_FragColor=vec4(.86,.52,.42,clamp(m,0.,1.)*f*.26); }`,
  }));
  ground.rotation.x = -Math.PI / 2; ground.position.y = -0.02; ground.renderOrder = -5; root.add(ground);

  // ---------- height scale 0 to 100, standing at the ribbon in focus so its height reads true ----------
  const wallX0 = cx(-FR) - 0.2, wallX1 = cx(nY - 1) + 0.6; let wallZ = cz(mysRow);
  const SCALE = [0, 25, 50, 75, 100];
  const wall = new T.LineSegments(new T.BufferGeometry().setFromPoints(SCALE.flatMap((v) =>
    [new T.Vector3(wallX0, v * H, 0), new T.Vector3(wallX1, v * H, 0)])),
  new T.LineBasicMaterial({ color: 0xdcc4c8, transparent: true, opacity: 0.34, depthWrite: false }));
  root.add(wall);

  // ---------- the backdrop: one length of songket, moving slowly (decoration, not data) ----------
  const cScene = new T.Scene(), cCam = new T.PerspectiveCamera(36, 1, 0.1, 80); cCam.position.z = 20;
  const cUni = { uT: { value: 0 } }, CW = 34, CH = 8;
  const cloth = new T.Mesh(new T.PlaneGeometry(CW, CH, 200, 48), new T.ShaderMaterial({
    uniforms: cUni, side: T.DoubleSide, extensions: { derivatives: true },
    vertexShader: `uniform float uT; varying vec2 vP; varying vec3 vN, vW;
      float f(vec2 p){ return .95*sin(p.x*.42+uT*.45+p.y*.22)+.42*sin(p.x*.95-uT*.6+p.y*.5)+.16*sin(p.y*1.5+uT*.7+p.x*.35); }
      void main(){ vP=position.xy; float e=.05, z=f(vP);
        vec3 n=normalize(vec3(-(f(vP+vec2(e,0.))-z)/e, -(f(vP+vec2(0.,e))-z)/e, 1.));
        vec4 w=modelMatrix*vec4(vP.x, vP.y+.35*sin(vP.x*.3+uT*.4), z, 1.);
        vN=normalize(mat3(modelMatrix)*n); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }`,
    fragmentShader: `precision highp float; varying vec2 vP; varying vec3 vN, vW;
      float aa(float d){ float w=clamp(fwidth(d),.002,.045); return 1.-smoothstep(-w,w,d); }
      void main(){
        float y=vP.y, e=${(CH / 2).toFixed(1)}-abs(y);
        // field: rows of nested diamonds, every second row shifted
        vec2 g=vec2(vP.x/1.5,y/1.24); g.x+=.5*mod(floor(g.y+.5),2.); vec2 c=vec2(fract(g.x)-.5,fract(g.y+.5)-.5);
        float r=abs(c.x)+abs(c.y);
        float m=(aa(r-.075)+aa(abs(r-.17)-.022)+aa(abs(r-.27)-.013))*step(abs(floor(g.y+.5)),1.5);
        // border: gold bands and tall bamboo-shoot points facing the field
        float q=abs(fract(vP.x/.75)-.5)*2., k=e-.62;
        m+=aa(abs(e-.13)-.05)+aa(abs(e-.34)-.085)+aa(abs(e-.55)-.025);
        m+=smoothstep(.585,.615,e)*(aa(k-1.0*(1.-q))-aa(abs(k-.62*(1.-q))-.05)); m=clamp(m,0.,1.);
        float tx=vP.x*26., ty=y*26., fw=clamp(1.-max(fwidth(tx),fwidth(ty))*.9,0.,1.);
        float weave=mix(1.,.8+.28*mix(abs(sin(tx*3.14159)),abs(sin(ty*3.14159)),mod(floor(tx)+floor(ty),2.)),fw);
        vec3 V=normalize(cameraPosition-vW), n=normalize(vN); if(dot(n,V)<0.) n=-n;
        vec3 L=normalize(vec3(-.5,.7,.75)), h=normalize(L+V);
        float d=.25+.85*max(0.,dot(n,L)), s=pow(max(0.,dot(n,h)),14.), s2=pow(max(0.,dot(n,h)),60.);
        vec3 col=mix(vec3(.40,.06,.20),vec3(.84,.55,.14),m)*d*weave+mix(vec3(.30,.08,.16),vec3(.55,.38,.14),m)*s+vec3(1.,.85,.55)*s2*m*.6;
        gl_FragColor=vec4(col,1.); }`,
  }));
  cScene.add(cloth);
  // where the cloth hangs on each page: x,y as a share of the half-screen, then tilt, turn, roll, size
  const POSE = {
    hero: [0.42, 0.42, -0.75, -0.3, -0.3, 1], q1: [0.5, 0.86, -0.8, -0.2, -0.1, 0.8], q2: [0.4, 0.88, -0.7, 0.25, 0.1, 0.8],
    q3: [0.55, 0.86, -0.85, -0.3, 0.07, 0.8], q4: [0.4, 0.88, -0.75, 0.2, -0.12, 0.8], end: [0.35, 0.72, -0.85, 0.25, 0.14, 0.85],
    explore: [0.3, 2.6, -0.8, 0, 0.2, 0.8],
  };
  const NARROW = { hero: [0, 0.5, -0.7, -0.2, -0.32, 0.62], explore: POSE.explore }, narrowPose = [0, 0.95, -0.8, -0.1, -0.12, 0.6];
  const poseOf = (m) => innerWidth > 1100 ? POSE[m] : NARROW[m] || narrowPose;

  // ---------- the 3D chart lives inside its own box on the page (.sk-view), with readable HTML labels ----------
  const view = document.querySelector(".sk-view"), layer = document.createElement("div");
  layer.className = "sk-labels"; layer.setAttribute("aria-hidden", "true"); if (view) view.appendChild(layer);
  const tag = (text, cls) => { const s = document.createElement("span"); s.textContent = text; s.className = cls; layer.appendChild(s); return s; };
  const rowTags = ribbons.map((r) => tag(`${r.country} ${r.row[nY - 1]}`, "l-row" + (r.isM ? " mys" : "")));
  const yearTags = M.years.map((y) => tag(y, "l-year")), valTags = M.years.map(() => tag("", "l-val")), scaleTags = SCALE.map((v) => tag(v, "l-scale"));
  const v3 = new T.Vector3();
  function put(el, x, y, z, w, h) {
    v3.set(x, y, z).project(camera); el._x = (v3.x + 1) / 2 * w; el._y = (1 - v3.y) / 2 * h;
  }
  const show = (el, on) => { el.style.opacity = on ? "" : 0; if (on) el.style.transform = `translate(${el._x.toFixed(1)}px,${el._y.toFixed(1)}px)`; };
  function placeLabels(w, h) {
    const fr = cx(nY - 1 + FR);
    ribbons.forEach((r, i) => put(rowTags[i], fr, Math.max(0.3, r.row[nY - 1] * H - 0.9), cz(r.ci), w, h));
    const byY = [...rowTags].sort((a, b) => a._y - b._y); // keep names from sitting on each other
    for (let i = 1; i < byY.length; i++) if (byY[i]._y - byY[i - 1]._y < 16) byY[i]._y = byY[i - 1]._y + 16;
    rowTags.forEach((el, i) => { el._x = Math.max(4, Math.min(w - el.offsetWidth - 2, el._x)); el.classList.toggle("dim", sel >= 0 && i !== sel); el.classList.toggle("focus", i === sel && i !== mysRow); show(el, true); });
    // years and values: from 2025 backwards, only as many as fit
    let last = null; const f = ribbons[sel >= 0 ? sel : mysRow];
    for (let i = nY - 1; i >= 0; i--) {
      const el = yearTags[i]; put(el, cx(i), 0, cz(nC - 1) + 1.1, w, h);
      const ok = !last || Math.hypot(el._x - last._x, el._y - last._y) > 38; if (el._x < 16 || el._x > w - 16) { show(el, false); continue; } if (ok) last = el; show(el, ok);
    }
    last = null;
    for (let i = nY - 1; i >= 0; i--) {
      const el = valTags[i], v = f.row[i]; if (v == null) { show(el, false); continue; }
      put(el, cx(i), v * H + 0.3, cz(f.ci), w, h);
      const ok = !last || Math.abs(el._x - last._x) > 25; if (ok) { last = el; if (el.textContent !== String(v)) el.textContent = v; } show(el, ok);
    }
    layer.classList.toggle("teal", sel >= 0 && sel !== mysRow);
    SCALE.forEach((v, i) => { put(scaleTags[i], wallX0 - 0.15, v * H, wallZ, w, h); show(scaleTags[i], true); });
  }

  // ---------- state and the API used by app.js ----------
  let mode = "hero", sel = -1, auto = !reduce, zoom = 1, elev = 0, swayT = 0, orbitA = 0.17, homing = null;
  let dragging = false, dragMoved = 0, lastX = 0, lastY = 0, entered = 0;
  function highlight() {
    ribbons.forEach((r) => { r.dim = sel < 0 || r.ci === sel ? 1 : 0.16; r.teal = r.ci === sel && !r.isM ? 0.8 : 0; });
  }
  function emit() { dispatchEvent(new CustomEvent("scene:state", { detail: { sel: sel >= 0 ? M.countries[sel] : null, auto, zoom } })); }
  window.sceneSelect = function (name) {
    const i = M.countries.indexOf(name); sel = i === sel || i < 0 ? -1 : i; highlight(); emit();
  };
  window.sceneControl = function (cmd) {
    if (cmd === "in") zoom = Math.max(0.45, zoom * 0.8);
    if (cmd === "out") zoom = Math.min(1.6, zoom * 1.25);
    if (cmd === "auto") auto = !auto;
    if (cmd === "reset") { zoom = 1; elev = 0; sel = -1; auto = !reduce; homing = 0.17; highlight(); }
    emit();
  };
  window.setSceneMode = function (m) { if (POSE[m] && m !== mode) { mode = m; if (m === "explore") entered = 0; else hover(null, -1); } };

  // ---------- interaction: only inside the 3D box ----------
  const mouse = new T.Vector2(0, 0), mouseN = new T.Vector2(), ray = new T.Raycaster(), tip = document.getElementById("tip3d");
  let hovered = null, hoverYear = -1, inside = false;
  const pages = document.body.classList;
  addEventListener("pointermove", (e) => {
    mouse.set((e.clientX / innerWidth) * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
    inside = mode === "explore" && !!view && view.contains(e.target) && !pages.contains("menu-open"); point(e);
    if (dragging) {
      const dx = e.clientX - lastX, dy = e.clientY - lastY; lastX = e.clientX; lastY = e.clientY;
      dragMoved += Math.abs(dx) + Math.abs(dy); homing = null; orbitA -= dx * 0.006;
      if (e.pointerType !== "touch") elev = Math.max(-8, Math.min(12, elev + dy * 0.04));
    }
    pages.toggle("can-drag", (inside || dragging) && e.pointerType !== "touch"); pages.toggle("dragging", dragging);
  }, { passive: true });
  function point(e) {
    if (!view) return; const b = view.getBoundingClientRect();
    mouseN.set(((e.clientX - b.left) / b.width) * 2 - 1, -((e.clientY - b.top) / b.height) * 2 + 1);
    if (tip) { tip.style.left = e.clientX + "px"; tip.style.top = e.clientY + "px"; tip.classList.toggle("flip", e.clientX > innerWidth - 230); }
  }
  if (view) view.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    dragging = true; inside = true; dragMoved = 0; lastX = e.clientX; lastY = e.clientY; point(e); if (e.pointerType !== "touch") e.preventDefault();
  });
  const drop = (e) => {
    if (dragging && e.type === "pointerup" && dragMoved < 6) { pick(); if (hovered) window.sceneSelect(hovered.country); }
    else if (dragging && dragMoved >= 6 && auto) { auto = false; emit(); }
    dragging = false; pages.remove("dragging"); if (e.pointerType === "touch") inside = false;
  };
  addEventListener("pointerup", drop); addEventListener("pointercancel", drop);
  function hover(r, yi) {
    if (r === hovered && yi === hoverYear) return;
    if (hovered) hovered.uni.uHover.value = -99;
    hovered = r; hoverYear = yi; pages.toggle("on-bar", !!r); if (!tip) return;
    if (!r) { tip.classList.remove("on"); return; }
    const v = r.row[yi]; if (v != null) r.uni.uHover.value = yi;
    tip.innerHTML = `${r.country}, ${M.years[yi]} <b>${v == null ? "no score" : v}</b><span class="hint">Click to focus ${r.country}</span>`; tip.classList.add("on");
  }
  const meshes = ribbons.map((r) => r.mesh);
  function pick() {
    camera.updateMatrixWorld(); ray.setFromCamera(mouseN, camera); const hit = ray.intersectObjects(meshes, false)[0];
    if (hit) hover(ribbons[hit.object.userData.ci], Math.max(0, Math.min(nY - 1, Math.round((hit.point.x - x0) / SX)))); else hover(null, -1);
  }

  function resize() {
    renderer.setSize(innerWidth, innerHeight, false); cCam.aspect = innerWidth / innerHeight; cCam.updateProjectionMatrix();
    pose = null; // jump straight to the new layout instead of drifting across
  }
  let pose = null; renderer.autoClear = false; renderer.setClearColor(0, 0);
  addEventListener("resize", resize); resize();

  // ---------- loop ----------
  const clock = new T.Clock(), tgt = new T.Vector3(0, 3, 0), wantTgt = new T.Vector3(); let t = 0, dist = 34;
  document.addEventListener("visibilitychange", () => { if (!document.hidden) clock.getDelta(); });
  function frame() {
    requestAnimationFrame(frame);
    if (document.hidden) return;
    const dt = Math.min(clock.getDelta(), 0.05); t += dt; const ease = reduce ? 1 : 1 - Math.pow(0.03, dt);
    renderer.setScissorTest(false); renderer.setViewport(0, 0, innerWidth, innerHeight); renderer.clear();

    // backdrop cloth
    const want = poseOf(mode); if (!pose) pose = want.slice(); want.forEach((v, i) => { pose[i] += (v - pose[i]) * ease * 0.6; });
    if (pose[1] < 2.3) {
      const hh = Math.tan(cCam.fov * Math.PI / 360) * 20, hw = hh * cCam.aspect, drift = reduce ? 0 : 1;
      cUni.uT.value = reduce ? 2 : t;
      cloth.position.set(pose[0] * hw, pose[1] * hh, 0); cloth.scale.setScalar(pose[5]);
      cloth.rotation.set(pose[2] - mouse.y * 0.05 * drift, pose[3] + mouse.x * 0.07 * drift, pose[4]);
      renderer.render(cScene, cCam);
    }

    // 3D chart, drawn exactly inside its box
    const b = mode === "explore" && view ? view.getBoundingClientRect() : null;
    if (!b || b.width < 10 || b.bottom < 0 || b.top > innerHeight) return;
    entered += dt; const w = b.width, h = b.height;
    const glint = reduce ? -9 : ((t * 2.6) % (nY + 10)) - 4;
    ribbons.forEach((r) => {
      const u = r.uni; u.uTime.value = t; u.uGlint.value = glint - (r.isM ? 0 : 0.35 * r.ci);
      u.uDim.value += (r.dim - u.uDim.value) * ease; u.uTeal.value += (r.teal - u.uTeal.value) * ease;
      if (!reduce) { // woven in from 2012 to 2025 when the page opens
        const k = Math.min(1, Math.max(0, (entered - 0.3 - (r.isM ? 0.6 : r.ci * 0.05)) / 1.5)), e = k * k * (3 - 2 * k);
        u.uReveal.value = k >= 1 ? 99 : U0 + e * (U1 - U0 + 0.2);
      }
    });
    if (homing != null) { const d = Math.atan2(Math.sin(homing - orbitA), Math.cos(homing - orbitA)); orbitA += d * ease; if (Math.abs(d) < 0.01) homing = null; }
    wallZ += (cz(sel >= 0 ? sel : mysRow) - wallZ) * ease; wall.position.z = wallZ;
    if (auto && !dragging) swayT += dt;
    camera.aspect = w / h; const wantD = Math.max(27, 38 / camera.aspect) * zoom; dist += (wantD - dist) * ease;
    const a = orbitA + Math.sin(swayT * 0.25) * 0.12;
    wantTgt.set(0.2, 2.8, sel >= 0 ? cz(sel) * 0.35 : 0); tgt.lerp(wantTgt, ease);
    camera.position.set(tgt.x + Math.sin(a) * dist, Math.max(1.2, dist * 0.4 + elev), tgt.z + Math.cos(a) * dist);
    camera.lookAt(tgt); camera.updateProjectionMatrix(); camera.updateMatrixWorld();
    if (inside && !dragging) pick(); else if (hovered && !dragging) hover(null, -1);
    placeLabels(w, h);
    renderer.setViewport(b.left, innerHeight - b.bottom, w, h); renderer.setScissor(b.left, innerHeight - b.bottom, w, h); renderer.setScissorTest(true);
    renderer.render(scene, camera);
  }
  highlight(); emit(); frame();
})();
