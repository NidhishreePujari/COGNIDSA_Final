/**
 * CogniDSA: eight proportional type sorts carry the wordmark as solid isometric
 * letters with visible side walls and open counters; the pointer lifts them in a
 * dune and the socket stays on the stick. The slider is the radius, in sorts.
 */
const {
  Cam, clamp, facing, fit, prism, proj, rings, ringAt, spring, stepS,
  mk, poly, pointer, put, register, disposer, solid,
} = HL;

const WORD = "CogniDSA";
const SORTS = [
  { x: 0, w: 31.5, d: "M56.3 126.45L56.3 126.45Q49.96 123.28 45.46 118.3Q40.95 113.33 38.61 106.42Q36.27 99.52 36.27 90.66L36.27 90.66Q36.27 77.6 41.52 73.87Q46.76 70.14 56.3 74.91L56.3 74.91Q61.52 77.52 65.67 81.77Q69.81 86.02 72.21 91.58Q74.61 97.13 74.61 103.74L74.61 103.74L65.73 99.29Q65.73 95.81 64.57 92.84Q63.41 89.86 61.31 87.54Q59.21 85.22 56.42 83.83L56.42 83.83Q52.63 81.93 50.17 82.52Q47.71 83.1 46.55 86.04Q45.4 88.98 45.4 94.07L45.4 94.07L45.4 96.32Q45.4 101.54 46.58 105.65Q47.77 109.77 50.17 112.75Q52.57 115.72 56.36 117.62L56.36 117.62Q59.32 119.1 61.52 118.96Q63.71 118.83 64.9 117.02Q66.08 115.22 66.08 111.74L66.08 111.74L74.61 116Q74.61 122.61 72.27 125.79Q69.93 128.98 65.78 129.05Q61.64 129.11 56.3 126.45" },
  { x: 34.5, w: 26.35, d: "M99.32 147.95L99.32 147.95Q94.22 145.4 90.66 141.49Q87.11 137.57 85.27 132.18Q83.43 126.8 83.43 120.05L83.43 120.05Q83.43 113.16 85.27 109.68Q87.11 106.21 90.66 105.85Q94.22 105.48 99.32 108.03L99.32 108.03Q104.53 110.64 108.06 114.54Q111.58 118.45 113.42 123.76Q115.26 129.07 115.26 135.96L115.26 135.96Q115.26 142.71 113.42 146.26Q111.58 149.8 108.06 150.18Q104.53 150.56 99.32 147.95M99.32 140.11L99.32 140.11Q102.04 141.48 103.67 141.06Q105.3 140.64 106.07 138.48Q106.84 136.33 106.84 132.63L106.84 132.63L106.84 130.88Q106.84 127.18 106.07 124.26Q105.3 121.33 103.67 119.25Q102.04 117.16 99.32 115.8L99.32 115.8Q96.65 114.47 95.02 114.92Q93.39 115.38 92.62 117.53Q91.85 119.69 91.85 123.39L91.85 123.39L91.85 125.13Q91.85 128.83 92.62 131.76Q93.39 134.68 95.02 136.73Q96.65 138.78 99.32 140.11" },
  { x: 63.85, w: 26.09, d: "M145.35 183.74L130.54 176.34Q128.46 175.3 126.62 173.33Q124.79 171.36 123.66 168.76Q122.54 166.17 122.54 163.34L122.54 163.34Q122.54 160.14 124.05 158.98Q125.56 157.81 127.45 157.81L127.45 157.81Q126.09 156.19 125.23 154.23Q124.37 152.28 124.37 150.25L124.37 150.25Q124.37 147.42 126.06 146.48Q127.75 145.55 129.94 146.14L129.94 146.14Q127.75 143.37 126.54 140.19Q125.32 137 125.32 133.81L125.32 133.81Q125.32 129.67 127.01 127.69Q128.7 125.7 131.87 125.8Q135.04 125.89 139.37 128.06L139.37 128.06Q141.08 128.92 142.6 129.89Q144.11 130.86 145.35 131.99L145.35 131.99Q147.54 131.49 148.34 129.97Q149.14 128.45 149.2 127.31L149.2 127.31L156.85 131.14Q156.85 133.82 156.05 135.38Q155.25 136.94 153.77 137.47Q152.29 138 150.21 137.54L150.21 137.54Q151.75 139.91 152.58 142.58Q153.41 145.24 153.41 147.85L153.41 147.85Q153.41 151.92 151.81 153.99Q150.21 156.05 147.28 156.11Q144.34 156.17 140.25 154.12L140.25 154.12L135.51 151.75Q134.09 151.04 133.38 151.3Q132.67 151.56 132.67 152.73L132.67 152.73Q132.67 153.67 133.29 154.67Q133.91 155.67 135.34 156.38L135.34 156.38L148.31 162.87Q152.23 164.83 154.57 168.94Q156.91 173.05 156.91 177.62L156.91 177.62Q156.91 181.1 155.43 183.05Q153.94 184.99 151.34 185.21Q148.73 185.43 145.35 183.74L145.35 183.74M133.97 171.31L133.97 171.31L144.94 176.79Q146 177.32 146.83 177.26Q147.66 177.21 148.14 176.61Q148.61 176.01 148.61 174.92L148.61 174.92Q148.61 173.04 147.66 171.62Q146.71 170.2 145.29 169.49L145.29 169.49L133.97 163.83Q132.55 163.12 131.63 163.68Q130.71 164.23 130.71 165.9L130.71 165.9Q130.71 167.57 131.63 169.08Q132.55 170.59 133.97 171.31M139.37 147.15L139.37 147.15Q142.27 148.6 143.78 147.72Q145.29 146.84 145.29 143.8L145.29 143.8Q145.29 140.75 143.78 138.36Q142.27 135.97 139.37 134.52L139.37 134.52Q136.52 133.09 135.01 133.97Q133.5 134.85 133.5 137.9L133.5 137.9Q133.5 139.86 134.15 141.64Q134.8 143.41 136.11 144.79Q137.41 146.17 139.37 147.15" },
  { x: 92.94, w: 25.87, d: "M173.79 184.32L165.55 180.2L165.55 142.02L172.36 145.43L173.02 150.98L173.43 151.19Q174.5 149.83 176.01 149.21Q177.52 148.59 179.42 148.81Q181.31 149.03 183.56 150.16L183.56 150.16Q186.65 151.7 188.96 154.23Q191.27 156.77 192.54 160.38Q193.82 163.99 193.82 168.78L193.82 168.78L193.82 194.33L185.58 190.21L185.58 166.26Q185.58 164.45 185.22 163Q184.87 161.55 184.19 160.38Q183.51 159.2 182.5 158.33Q181.49 157.47 180.25 156.84L180.25 156.84Q178.41 155.93 176.93 156.27Q175.45 156.62 174.62 158.09Q173.79 159.57 173.79 162.03L173.79 162.03L173.79 184.32" },
  { x: 121.81, w: 11.48, d: "M213.6 160.46L205.36 156.34L205.36 147.63L213.6 151.75L213.6 160.46M213.6 204.22L205.36 200.1L205.36 161.93L213.6 166.04L213.6 204.22" },
  { x: 136.29, w: 31.76, d: "M242.63 218.74L226.03 210.44L226.03 160.65L242.63 168.95Q248.97 172.12 253.41 177.02Q257.86 181.93 260.26 188.61Q262.66 195.29 262.66 203.86L262.66 203.86Q262.66 212.35 260.26 216.66Q257.86 220.98 253.41 221.44Q248.97 221.91 242.63 218.74L242.63 218.74M234.86 173.92L234.86 205.93L242.57 209.78Q245.23 211.11 247.31 211.21Q249.38 211.3 250.75 210.13Q252.11 208.96 252.82 206.52Q253.53 204.08 253.53 200.38L253.53 200.38L253.53 198.2Q253.53 194.5 252.82 191.35Q252.11 188.2 250.75 185.67Q249.38 183.14 247.31 181.12Q245.23 179.1 242.57 177.77L242.57 177.77L234.86 173.92" },
  { x: 171.05, w: 29.18, d: "M289.79 243.19L289.79 243.19Q286.23 241.41 283.03 238.94Q279.83 236.47 277.37 233.32Q274.91 230.16 273.52 226.53Q272.13 222.89 272.13 218.68L272.13 218.68Q272.13 218.32 272.13 217.92Q272.13 217.52 272.19 217.33L272.19 217.33L280.96 221.72Q280.9 221.9 280.9 222.27Q280.9 222.63 280.9 222.92L280.9 222.92Q280.9 225.24 281.94 227.36Q282.97 229.47 284.99 231.28Q287 233.09 289.67 234.42L289.67 234.42Q291.39 235.28 292.72 235.69Q294.05 236.1 295.09 236.15Q296.13 236.2 296.81 235.89Q297.49 235.57 297.82 234.86Q298.14 234.16 298.14 233.07L298.14 233.07Q298.14 231.11 297.11 229.36Q296.07 227.6 294.26 225.83Q292.45 224.05 290.2 222.2Q287.95 220.35 285.58 218.4Q283.21 216.46 280.96 214.2Q278.71 211.95 276.93 209.47Q275.15 206.98 274.08 203.98Q273.02 200.98 273.02 197.5L273.02 197.5Q273.02 193.79 274.29 191.75Q275.56 189.7 277.88 189.11Q280.19 188.52 283.21 189.2Q286.23 189.88 289.79 191.66L289.79 191.66Q293.11 193.31 296.07 195.63Q299.03 197.95 301.28 200.89Q303.54 203.83 304.81 207.22Q306.09 210.62 306.09 214.39L306.09 214.39L306.09 215.26L297.49 210.97L297.49 210.39Q297.49 208.43 296.54 206.57Q295.6 204.72 293.88 203.06Q292.16 201.41 289.85 200.25L289.85 200.25Q287.36 199.01 285.61 198.71Q283.86 198.42 282.94 199.08Q282.02 199.75 282.02 201.27L282.02 201.27Q282.02 203.02 283.06 204.66Q284.1 206.3 285.91 208.04Q287.71 209.78 289.97 211.56Q292.22 213.34 294.59 215.32Q296.96 217.31 299.21 219.52Q301.46 221.74 303.24 224.26Q305.02 226.78 306.09 229.71Q307.15 232.64 307.15 235.98L307.15 235.98Q307.15 241.71 304.9 244.07Q302.65 246.43 298.74 246.07Q294.83 245.71 289.79 243.19" },
  { x: 203.23, w: 31.12, d: "M323.32 259.08L314.19 254.52L329.84 212.55L340.74 218L356.39 275.62L346.85 270.85L343.94 259.6L326.22 250.74L323.32 259.08M332.39 232.84L328.77 243.3L341.39 249.61L337.78 235.54Q337.54 234.62 337.22 233.33Q336.89 232.05 336.53 230.49Q336.18 228.93 335.85 227.43Q335.53 225.92 335.23 224.68L335.23 224.68L334.88 224.51Q334.58 225.74 334.1 227.35Q333.63 228.96 333.16 230.43Q332.68 231.9 332.39 232.84L332.39 232.84" },
];
const LO = -8.5, HI = 31.5, FRONT = 7, HMAX = 14, RD = 2.8;
const X0 = -8, X1 = 242.35243553008598, Y0 = -4, Y1 = 11;
const REST = [7, 5, 3.5, 2, 1, 0.5, 0, 0];
const ZF = Math.sqrt(0.75);
const PITCH = (SORTS[7].x + SORTS[7].w / 2 - SORTS[0].x - SORTS[0].w / 2) / 7;

/** The share of full lift at u radii from the chosen sort: 1 → .31 at 42% → .09 at the edge. */
const falloff = (u) =>
  u <= 0 ? 1 : u <= 0.417 ? 1 - (u / 0.417) * 0.6875 : u <= 1 ? 0.3125 - ((u - 0.417) / 0.583) * 0.2185 : 0.094;

/** Sample a projected glyph path into closed contours, for the side walls. */
function contours(d, cs = 6, qs = 4) {
  const tok = d.match(/[MLCQZ]|-?\d*\.?\d+/g) || [];
  const out = [];
  let cur = null, x = 0, y = 0, sx = 0, sy = 0, i = 0;
  const n = () => parseFloat(tok[i++]);
  while (i < tok.length) {
    const t = tok[i++];
    if (t === "M") {
      x = n(); y = n(); sx = x; sy = y;
      cur = [[x, y]];
      out.push(cur);
    } else if (t === "L") {
      x = n(); y = n(); cur.push([x, y]);
    } else if (t === "C") {
      const x1 = n(), y1 = n(), x2 = n(), y2 = n(), x3 = n(), y3 = n();
      for (let k = 1; k <= cs; k++) {
        const u = k / cs, v = 1 - u;
        cur.push([
          v * v * v * x + 3 * v * v * u * x1 + 3 * v * u * u * x2 + u * u * u * x3,
          v * v * v * y + 3 * v * v * u * y1 + 3 * v * u * u * y2 + u * u * u * y3,
        ]);
      }
      x = x3; y = y3;
    } else if (t === "Q") {
      const x1 = n(), y1 = n(), x2 = n(), y2 = n();
      for (let k = 1; k <= qs; k++) {
        const u = k / qs, v = 1 - u;
        cur.push([
          v * v * x + 2 * v * u * x1 + u * u * x2,
          v * v * y + 2 * v * u * y1 + u * u * y2,
        ]);
      }
      x = x2; y = y2;
    } else if (t === "Z") {
      cur.push([sx, sy]);
    }
  }
  return out;
}

/** The side wall between a contour on the sort face and the raised face. */
function wall(pts, sh) {
  let d = "";
  for (let k = 0; k < pts.length; k++) {
    d += `${k ? "L" : "M"}${pts[k][0].toFixed(2)} ${pts[k][1].toFixed(2)}`;
  }
  d += "Z";
  for (let k = 0; k < pts.length; k++) {
    d += `${k ? "L" : "M"}${(pts[k][0] + sh[0]).toFixed(2)} ${(pts[k][1] + sh[1]).toFixed(2)}`;
  }
  return d + "Z";
}

function mount({ stage, svg, read }, value) {
  const bag = disposer();
  const C = Cam(45, 0.5, 1.95);
  fit(C, [[X0, Y0, -14], [X1, Y1, -14], [X0, Y0, HI + HMAX], [X1, Y1, HI + HMAX]], 200, 166);
  const P = proj(C), front = facing(C);
  let R = value * PITCH;

  const g = mk("g", {}, svg);
  const [pr, pi] = rings(X0, Y0, X1, Y1, 5, 1.8);
  put(solid(g), prism(P, front, pr, pi, -14, LO));

  // +y is toward the viewer: the raised face is this far left and down in screen.
  const SH = [P(0, RD, 0)[0] - P(0, 0, 0)[0], P(0, RD, 0)[1] - P(0, 0, 0)[1]];
  const socketLayer = mk("g", {}, g);
  const bodyLayer = mk("g", {}, g);
  const glyphLayer = mk("g", {}, g);
  const sorts = [];

  for (let i = 0; i < SORTS.length; i++) {
    const s = SORTS[i];
    // the socket: a dim outline on the stick, painted before the sort that fills it
    const [sr] = rings(s.x + 1.4, Y0 + 3.4, s.x + s.w - 1.4, FRONT - 1.4, 2.2, 0.8);
    mk("path", { d: poly(ringAt(P, sr, LO + 0.06)), class: "nf lo" }, socketLayer);

    const [br, bi] = rings(s.x, 0, s.x + s.w, FRONT, 2.4, 0.8);
    const body = solid(bodyLayer);
    sorts.push({ i, x: s.x, w: s.w, body, br, bi, sp: spring(REST[i], { k: 55, c: 18 }), drawn: NaN });
  }

  // All bodies first, then all raised letters, so a letter can stand in front of
  // its neighbour without being clipped by the next body.
  const tr = `translate(${SH[0].toFixed(2)} ${SH[1].toFixed(2)})`;
  for (let i = 0; i < SORTS.length; i++) {
    const s = SORTS[i];
    const grp = mk("g", { class: "glyph" }, glyphLayer);
    for (const pts of contours(s.d)) {
      mk("path", { d: wall(pts, SH), class: "side" }, grp);
    }
    mk("path", { d: s.d, class: "edge" }, grp);
    mk("path", { d: s.d, class: "face", transform: tr }, grp);
    mk("path", { d: s.d, class: "edge", transform: tr }, grp);
    sorts[i].glyph = grp;
  }

  let over = -1;

  function draw(s) {
    const z = s.sp.x;
    if (z === s.drawn) return;
    s.drawn = z;
    put(s.body, prism(P, front, s.br, s.bi, LO + z, HI + z));
    s.glyph.setAttribute("transform", `translate(0 ${-ZF * C.S * z})`);
  }
  function accent(a) {
    for (const s of sorts) s.glyph.classList.toggle("hi", s.i === a);
  }

  const B = register(stage, (dt) => {
    let m = false;
    for (const s of sorts) { if (stepS(s.sp, dt)) m = true; draw(s); }
    return m;
  });
  bag.add(B.unregister);
  accent(0);

  function retarget() {
    for (const s of sorts) {
      if (over < 0) { s.sp.t = REST[s.i]; continue; }
      const d = Math.abs(s.x + s.w / 2 - SORTS[over].x - SORTS[over].w / 2) / R;
      s.sp.t = HMAX * falloff(d);
    }
    B.wake();
  }

  // static bands: a sort's screen x never changes with its lift, so the hit is exact.
  const centres = sorts.map((s) => P(s.x + s.w / 2, FRONT / 2, 0)[0]);
  const yPts = [P(X0, Y0, -14), P(X1, Y1, -14), P(X0, Y0, HI + HMAX), P(X1, Y1, HI + HMAX)];
  const TOP = Math.min(...yPts.map((p) => p[1])) - 10, BOT = Math.max(...yPts.map((p) => p[1])) + 10;
  const HALF = 24;

  bag.add(pointer(stage, {
    move: (p) => {
      let best = -1, bd = 1e9;
      centres.forEach((cx, i) => { const d = Math.abs(p[0] - cx); if (d < bd) { bd = d; best = i; } });
      const a = p[1] < TOP || p[1] > BOT || bd > HALF ? -1 : best;
      if (a === over) return;
      over = a;
      read.textContent = a < 0 ? "rest" : WORD[a];
      accent(a < 0 ? 0 : a);
      retarget();
    },
    leave: () => {
      if (over < 0) return;
      over = -1;
      read.textContent = "rest";
      accent(0);
      retarget();
    },
  }));
  bag.add(() => svg.replaceChildren());

  return {
    set: (v) => { R = v * PITCH; if (over >= 0) retarget(); },
    destroy: bag.dispose,
  };
}

hairline({
  name: "cognidsa",
  means: "Eight proportional type sorts carry the CogniDSA wordmark as solid isometric letters; the pointer lifts them in a dune.",
  rules: [1, 3, 4, 5, 9, 10],
  range: [1.2, 2.2, 3.5],
  tour: [[60, 97], [184, 159], [340, 237], null],
  mount,
});
