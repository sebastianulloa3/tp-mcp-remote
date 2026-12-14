/* WOLFPACK · visor 3D de ejercicios (prueba). Maniquí generado con código + Three.js r128.
   Cuerpo mirando a +Z, Y hacia arriba, metros. Ángulos en grados.
   Piernas y brazos: flexión desde la vertical hacia abajo (+ = adelante) y apertura lateral (+ = afuera).
   Tronco: inclinación desde la vertical hacia arriba (+ = adelante). */
const WP3 = (() => {
  const L = { pelvis: .1, torso: .5, neck: .1, head: .105, th: .44, sh: .43, ua: .29, fa: .27, sw: .19, ank: .085 };
  const R = Math.PI / 180;
  const v = (x, y, z) => [x, y, z];
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
  const dir = (flex, abd, side) => {
    const f = flex * R, a = abd * R;
    return [side * Math.sin(a), -Math.cos(f) * Math.cos(a), Math.sin(f) * Math.cos(a)];
  };

  // Puntos del cuerpo en su propio marco (pelvis en el origen)
  function body(p) {
    const t = p.tr * R;
    const up = [0, Math.cos(t), Math.sin(t)], fwd = [0, -Math.sin(t), Math.cos(t)];
    const pts = { pelvis: v(0, 0, 0) };
    pts.chest = mul(up, L.torso);
    pts.neck = mul(up, L.torso + .04);
    const h = ((p.hd || 0) + p.tr) * R;
    pts.head = add(pts.neck, mul([0, Math.cos(h), Math.sin(h)], L.neck + L.head));
    pts.face = add(pts.head, mul([0, -Math.sin(h), Math.cos(h)], .085));
    for (const [s, k] of [[-1, 'L'], [1, 'R']]) {
      const lg = p['leg' + k] || p.leg, am = p['arm' + k] || p.arm;
      const hip = [s * L.pelvis, -.03, 0];
      const knee = add(hip, mul(dir(lg.hf, lg.ha, s), L.th));
      const ank = add(knee, mul(dir(lg.kf, lg.ka, s), L.sh));
      const fy = (lg.ft || 0) * R;
      const fd = p.footFree ? dir(lg.kf + 90, 0, s) : [s * Math.sin(fy), 0, Math.cos(fy)];
      const toe = add(add(ank, mul(fd, .19)), p.footFree ? [0, 0, 0] : [0, -.05, 0]);
      const sh = add(pts.chest, [s * L.sw, -.04 * Math.cos(t), 0]);
      const elb = add(sh, mul(dir(am.sf, am.sa, s), L.ua));
      const hand = add(elb, mul(dir(am.ef, am.ea, s), L.fa));
      const pn = am.pn || { x: 0, y: 0, z: 1 }, pv = [-s * pn.x, pn.y, pn.z], pl = Math.hypot(...pv) || 1;
      const palm = add(hand, mul(pv, .1 / pl));
      Object.assign(pts, { ['hip' + k]: hip, ['knee' + k]: knee, ['ank' + k]: ank, ['toe' + k]: toe, ['sh' + k]: sh, ['elb' + k]: elb, ['hand' + k]: hand, ['palm' + k]: palm });
    }
    if (p.lat) {   // inclinación lateral del tronco (+ = hacia la izquierda del motor)
      const a = p.lat * R, c = Math.cos(a), sn = Math.sin(a);
      for (const k of ['chest', 'neck', 'head', 'face', 'shL', 'elbL', 'handL', 'palmL', 'shR', 'elbR', 'handR', 'palmR'])
        pts[k] = [pts[k][0] * c - pts[k][1] * sn, pts[k][0] * sn + pts[k][1] * c, pts[k][2]];
    }
    if (p.tw) {   // giro del tronco alrededor de la vertical (+ = el pecho mira hacia la derecha del atleta)
      const a = p.tw * R, c = Math.cos(a), sn = Math.sin(a);
      for (const k of ['chest', 'neck', 'head', 'face', 'shL', 'elbL', 'handL', 'palmL', 'shR', 'elbR', 'handR', 'palmR'])
        pts[k] = [pts[k][0] * c + pts[k][2] * sn, pts[k][1], -pts[k][0] * sn + pts[k][2] * c];
    }
    return { pts, fwd };
  }

  // Giro del cuerpo entero (roll alrededor de Z) y fijación de una articulación a un punto.
  function place(p, pin) {
    const { pts } = body(p);
    const pt = (p.pitch || 0) * R, cp = Math.cos(pt), sp = Math.sin(pt);
    const rx = a => [a[0], a[1] * cp - a[2] * sp, a[1] * sp + a[2] * cp];
    const r = (p.roll || 0) * R, c = Math.cos(r), s = Math.sin(r);
    const rot = a => { const b = rx(a); return [b[0] * c - b[1] * s, b[0] * s + b[1] * c, b[2]]; };
    for (const k in pts) pts[k] = rot(pts[k]);
    const src = pts[pin.joint], d = pin.at.map((x, i) => x === null ? 0 : x - src[i]);
    for (const k in pts) pts[k] = add(pts[k], d);
    return pts;
  }

  const ease = t => t < .5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
  const lerp = (a, b, u) => {
    if (typeof a === 'number') return a + (b - a) * u;
    const o = {}; for (const k in a) o[k] = lerp(a[k], b[k] ?? a[k], u); return o;
  };
  function poseAt(ex, t) {
    const k = ex.keys, T = k[k.length - 1].t, tt = ((t % T) + T) % T;
    let i = 0; while (i < k.length - 2 && tt > k[i + 1].t) i++;
    const a = k[i], b = k[i + 1], u = (ex.linear ? (x => x) : ease)(Math.min(1, (tt - a.t) / Math.max(1e-6, b.t - a.t)));
    const pose = lerp(a.p, b.p, u); pose.footFree = a.p.footFree;
    return { pose, rep: Math.floor(t / T) + 1, effort: a.p.effort !== undefined ? lerp(a.p.effort, b.p.effort ?? a.p.effort, u) : .5 };
  }

  // ---------------------------------------------------------------- poses
  const SQ_UP = { tr: 4, hd: -4, effort: .2, legL: { hf: 2, ha: 6, kf: 0, ka: 2, ft: 14 }, legR: { hf: 2, ha: 6, kf: 0, ka: 2, ft: 14 },
    arm: { sf: 24, sa: 30, ef: 160, ea: -10, pn: { x: 0, y: 0, z: 1 }, grip: .85 } };
  const SQ_DN = { tr: 38, hd: -26, effort: 1, legL: { hf: 86, ha: 19, kf: -31, ka: -9, ft: 14 }, legR: { hf: 86, ha: 19, kf: -31, ka: -9, ft: 14 },
    arm: { sf: 50, sa: 32, ef: 176, ea: -10, pn: { x: 0, y: 0, z: 1 }, grip: .85 } };
  const ROW_OUT = { tr: 10, hd: -8, effort: .2, leg: { hf: 16, ha: 6, kf: -9, ka: 2, ft: 8 }, arm: { sf: 80, sa: 10, ef: 84, ea: 4, pn: { x: 1, y: 0, z: 0 }, grip: 1 } };
  const ROW_IN = { tr: 8, hd: -8, effort: 1, leg: { hf: 16, ha: 6, kf: -9, ka: 2, ft: 8 }, arm: { sf: -34, sa: 22, ef: 70, ea: 14, pn: { x: 1, y: 0, z: 0 }, grip: 1 } };
  const PLK = { tr: 0, hd: 0, roll: 74.4, effort: .8, footFree: true,
    leg: { hf: 0, ha: 0, kf: 0, ka: 0 }, legR: { hf: 0, ha: 0, kf: 0, ka: 0 },
    armL: { sf: 0, sa: 90, ef: 90, ea: 0, pn: { x: -1, y: 0, z: 0 }, grip: .35 }, armR: { sf: 6, sa: 14, ef: 20, ea: 4, pn: { x: 1, y: 0, z: 0 }, grip: .25 } };
  const PLK2 = { ...PLK, tr: 1.2, effort: 1 };

  const EX = {
    'WP-LEG-001': {
      muscles: {
        primary: [['quads', 'Cuádriceps', 'Estira la rodilla para subir y frena la bajada.'], ['glutes', 'Glúteo mayor', 'Estira la cadera y te saca del fondo de la sentadilla.']],
        secondary: [['adductors', 'Aductores', 'Ayudan a subir y mantienen las rodillas en línea.'], ['hams', 'Isquiotibiales', 'Estabilizan la rodilla y la cadera.'], ['calves', 'Gemelos y sóleo', 'Controlan el tobillo con el talón apoyado.'], ['erectors', 'Espalda baja', 'Mantiene la espalda neutra mientras el tronco se inclina.']],
        why: [['Running', 'Más fuerza para empujar y absorber el impacto en cada apoyo, sobre todo en bajadas.'], ['Ciclismo', 'Es el empuje del pedal hacia abajo: más vatios con el mismo esfuerzo.'], ['Natación', 'Impulso más fuerte en la salida y en cada vuelta contra la pared.']]
      },
     
      title: 'Sentadilla con banda', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: { band: 'squat', mat: false },
      keys: [{ t: 0, p: SQ_UP }, { t: 1.9, p: SQ_DN }, { t: 2.3, p: SQ_DN }, { t: 3.3, p: SQ_UP }, { t: 3.9, p: SQ_UP }],
      glow: ['thighL', 'thighR', 'pelvis'],
      views: {
        '3/4': { az: 38, el: 10, txt: 'Baja en 2 tiempos y sube en 1. Mira cómo la cadera va atrás mientras las rodillas se abren.' },
        Frente: { az: 0, el: 6, txt: 'Pies al ancho de la cadera, puntas un poco afuera. Al bajar, las rodillas siguen la línea de la punta del pie: nunca se juntan.' },
        Lado: { az: 90, el: 4, txt: 'Cadera atrás y abajo, pecho inclinado sin redondear la espalda. Talones siempre en el piso.' },
        'Atrás': { az: 180, el: 8, txt: 'La cadera baja pareja, sin irse a un lado. Peso repartido en los dos pies.' },
        Agarre: { az: 25, el: 22, d: 1.25, focus: 'grip', txt: 'Banda por detrás de los hombros, sobre el trapecio y nunca en el cuello. Manos a la altura de los hombros, palmas al frente, codos abajo.' }
      },
      gear: {
        name: 'Banda larga de resistencia (superbanda)', svg: 'loop',
        desc: 'Banda de látex en circuito cerrado, de unos 104 cm de largo. El ancho define la tensión: para empezar, de 1,3 a 2,1 cm.',
        sizes: [['1,3 cm', 'ligera', 'aprox. 2–7 kg', '#d13d3d', 'roja'], ['2,1 cm', 'media', 'aprox. 7–16 kg', '#2a2d2f', 'negra'], ['3,2 cm', 'fuerte', 'aprox. 11–29 kg', '#6d43a8', 'morada']],
        colorNote: 'Colores de ejemplo: cada marca usa su propio código. Guíate por el ancho y la tensión impresa en la banda.',
        steps: ['Pisa la banda con los dos pies, al ancho de la cadera, en el centro del pie.', 'Pasa la banda por detrás de los hombros, sobre el trapecio.', 'Toma cada lado con una mano a la altura del hombro, palmas al frente.', 'De pie ya debe haber tensión. Si queda floja, abre un poco más los pies o usa una banda más ancha.']
      }
    },
    'WP-SWM-001': {
      muscles: {
        primary: [['lats', 'Dorsal ancho', 'Lleva el brazo hacia atrás pegado al cuerpo.'], ['rhomb', 'Romboides y trapecio medio', 'Juntan las escápulas al final del jalón.'], ['deltP', 'Deltoides posterior', 'Lleva el codo hacia atrás.']],
        secondary: [['biceps', 'Bíceps', 'Dobla el codo durante el jalón.'], ['forearm', 'Antebrazo', 'Sostiene el agarre de las manijas.'], ['cuff', 'Manguito rotador', 'Protege y centra el hombro.'], ['erectors', 'Espalda baja', 'Mantiene el tronco quieto.']],
        why: [['Natación', 'Es la fase de tracción de la brazada: más agua empujada en cada brazada y hombros más protegidos.'], ['Running', 'Mejor postura y braceo cuando llega el cansancio.'], ['Ciclismo', 'Espalda más estable en posición de aero o en rutas largas.']]
      },
     
      title: 'Remo con cauchos de natación', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: { cords: true },
      keys: [{ t: 0, p: ROW_OUT }, { t: 1.0, p: ROW_IN }, { t: 1.4, p: ROW_IN }, { t: 2.9, p: ROW_OUT }, { t: 3.3, p: ROW_OUT }],
      glow: ['uarmL', 'uarmR', 'torso'],
      views: {
        '3/4': { az: -40, el: 10, txt: 'Jala en 1 tiempo y vuelve en 2 sin perder la tensión del caucho.' },
        Frente: { az: 0, el: 8, d: 3.6, txt: 'Los codos pasan pegados al cuerpo; hombros abajo, lejos de las orejas.' },
        Lado: { az: -90, el: 4, txt: 'Tronco quieto y apenas inclinado. La mano llega a la costilla; el codo termina detrás del cuerpo.' },
        'Atrás': { az: 180, el: 12, txt: 'Al final de cada repetición junta las escápulas, sin encoger los hombros.' },
        Agarre: { az: -30, el: 18, d: 1.3, focus: 'grip', txt: 'Agarre neutro: palmas mirándose, muñecas rectas, una manija en cada mano.' }
      },
      gear: {
        name: 'Cauchos de natación con manijas', svg: 'cords',
        desc: 'Dos tubos elásticos con manijas (o paletas) y una correa para anclarlos. Usa tensión ligera o media para aprender la técnica.',
        sizes: [['Ligera', 'técnica', 'para aprender el gesto', '#3fa34d', 'verde'], ['Media', 'trabajo', 'la mayoría de atletas', '#2f6fd1', 'azul'], ['Fuerte', 'avanzado', 'con técnica estable', '#1d1f20', 'negra']],
        colorNote: 'Colores de ejemplo: cada marca usa su propio código (amarillo, verde, azul, rojo, negro…). Mira la etiqueta: casi siempre dice la tensión o el nivel.',
        steps: ['Ancla la correa a un poste o árbol firme, a la altura del pecho, y revisa que no se suelte.', 'Toma una manija en cada mano con las palmas mirándose.', 'Da pasos atrás hasta sentir tensión con los brazos estirados.', 'Pies al ancho de la cadera, o uno adelante para más estabilidad.']
      }
    },
    'WP-CORE-006': {
      muscles: {
        primary: [['obliques', 'Oblicuos', 'Evitan que la cadera caiga hacia el piso.'], ['ql', 'Cuadrado lumbar', 'Sostiene la pelvis alineada con el tronco.']],
        secondary: [['gmed', 'Glúteo medio', 'Mantiene la cadera arriba y estable.'], ['abs', 'Abdomen profundo', 'Aprieta el tronco como un corsé.'], ['deltF', 'Hombro de apoyo', 'Sostiene el peso sobre el antebrazo.'], ['cuff', 'Manguito rotador', 'Estabiliza el hombro que apoya.']],
        why: [['Running', 'Pelvis estable en cada apoyo de una pierna: menos caída de cadera y menos lesiones de rodilla.'], ['Natación', 'Cuerpo alineado y rotación controlada en cada brazada.'], ['Ciclismo', 'Pelvis quieta en el sillín y mejor transmisión de fuerza.']]
      },
     
      title: 'Plancha lateral', pin: { joint: 'elbL', at: [-.55, .07, 0] }, props: { mat: true }, hold: 30,
      keys: [{ t: 0, p: PLK }, { t: 2, p: PLK2 }, { t: 4, p: PLK }],
      glow: ['torso', 'pelvis'],
      views: {
        Frente: { az: 0, el: 10, txt: 'Cabeza, cadera y pies en una sola línea recta: la cadera no cae ni se levanta.' },
        '3/4': { az: 35, el: 22, txt: 'Sostén 30″ respirando normal. En cada ronda cambia de lado.' },
        Lado: { az: 90, el: 6, txt: 'Visto desde los pies: el cuerpo en un solo plano, sin girar el pecho hacia el piso.' },
        'Atrás': { az: 180, el: 12, txt: 'Glúteos apretados y espalda sin arquear.' },
        Apoyo: { az: 20, el: 25, d: 1.2, focus: 'elbL', txt: 'Codo justo debajo del hombro y antebrazo apoyado al frente. Regresión: apoya la rodilla de abajo.' }
      },
      gear: {
        name: 'Colchoneta', svg: 'mat',
        desc: 'Solo necesitas una colchoneta o una superficie que no lastime el antebrazo.',
        sizes: [], steps: ['Antebrazo apoyado y codo debajo del hombro.', 'Pies uno sobre otro, o uno delante del otro para más estabilidad.', 'Si cuesta mantener la línea, apoya la rodilla de abajo.']
      }
    }
  };

  // ================================================================ TANDA 1 · ejercicios de pie (pies anclados con IK)
  const LEG0 = { hf: 0, ha: 0, kf: 0, ka: 0 };
  const RUNARM = { sf: 18, sa: 14, ef: 78, ea: 0, pn: { x: 1, y: 0, z: 0 }, grip: .55 };
  const pz = (o) => Object.assign({ tr: 0, hd: -4, leg: LEG0, arm: RUNARM, effort: .3 }, o);
  const ft = (x, z, y = .12) => [x, y, z];
  const BAND_GEAR = (steps) => ({
    name: 'Banda larga de resistencia (superbanda)', svg: 'loop',
    desc: 'Banda de látex en circuito cerrado, de unos 104 cm de largo. El ancho define la tensión.',
    sizes: [['1,3 cm', 'ligera', 'aprox. 2–7 kg', '#d13d3d', 'roja'], ['2,1 cm', 'media', 'aprox. 7–16 kg', '#2a2d2f', 'negra'], ['3,2 cm', 'fuerte', 'aprox. 11–29 kg', '#6d43a8', 'morada']],
    colorNote: 'Colores de ejemplo: cada marca usa su propio código. Guíate por el ancho y la tensión impresa en la banda.', steps });
  const CORD_GEAR = (steps) => ({
    name: 'Cauchos de natación con manijas', svg: 'cords',
    desc: 'Dos tubos elásticos con manijas (o paletas) y una correa para anclarlos. Usa tensión ligera o media para aprender la técnica.',
    sizes: [['Ligera', 'técnica', 'para aprender el gesto', '#3fa34d', 'verde'], ['Media', 'trabajo', 'la mayoría de atletas', '#2f6fd1', 'azul'], ['Fuerte', 'avanzado', 'con técnica estable', '#1d1f20', 'negra']],
    colorNote: 'Colores de ejemplo: cada marca usa su propio código (amarillo, verde, azul, rojo, negro…). Mira la etiqueta: casi siempre dice la tensión o el nivel.', steps });
  const MINI_GEAR = {
    name: 'Mini banda (circuito corto)', svg: 'mini',
    desc: 'Banda corta de unos 30 cm que rodea las dos piernas. Se pone justo encima de las rodillas; más abajo (tobillos) es más difícil.',
    sizes: [['Ligera', 'iniciación', 'aprender el patrón', '#e8c43a', 'amarilla'], ['Media', 'trabajo', 'la mayoría de atletas', '#d13d3d', 'roja'], ['Fuerte', 'avanzado', 'con técnica estable', '#2a2d2f', 'negra']],
    colorNote: 'Colores de ejemplo: cada marca usa su propio código. Guíate por el nivel impreso en la banda.',
    steps: ['Mete los dos pies en la banda y súbela hasta encima de las rodillas.', 'Pies al ancho de la cadera: la banda ya debe tener algo de tensión.', 'Si la banda se enrolla o pellizca, bájala un poco y estírala plana.'] };
  const NO_GEAR = (steps) => ({ name: 'Sin material: peso corporal', svg: 'none', desc: 'Se hace con tu propio peso. Busca un piso firme y que no resbale.', sizes: [], steps });
  const stand = (pel, aL, aR, o = {}) => pz(Object.assign({ tr: 3, ik: Object.assign({ pel, ankL: aL, ankR: aR }, o.ik || {}) }, o, { ik: undefined }, { ik: Object.assign({ pel, ankL: aL, ankR: aR }, o.ik || {}) }));
  const MW = { quads: 0, hams: 0 };

  // Caminata lateral: pasos con la pierna que lidera levantada en el medio
  function sideWalkKeys() {
    const seq = [[-.15, .15, 0], [-.15, .38, .11], [.08, .38, .23], [.08, .61, .34], [.31, .61, .46], [.08, .61, .34], [.08, .38, .23], [-.15, .38, .11], [-.15, .15, 0]];
    const keys = []; let t = 0;
    const K = (L, R, px, lift, side) => pz({ tr: 22, hd: -10, effort: .9, ik: { pel: [px, .63, -.04], ankL: [L, side === 'L' ? .2 : .12, .03], ankR: [R, side === 'R' ? .2 : .12, .03] } });
    keys.push({ t: 0, p: K(...seq[0]) });
    for (let i = 1; i < seq.length; i++) {
      const [L0, R0] = seq[i - 1], [L1, R1, px1] = seq[i], mover = L1 !== L0 ? 'L' : 'R';
      t += .32; keys.push({ t, p: K((L0 + L1) / 2, (R0 + R1) / 2, (seq[i - 1][2] + px1) / 2, true, mover) });
      t += .32; keys.push({ t, p: K(L1, R1, px1) });
    }
    keys.push({ t: t + .3, p: K(...seq[0]) });
    return keys;
  }

  Object.assign(EX, {
    'WP-LEG-002': {
      title: 'Peso muerto rumano con banda', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: { band: 'rdl' },
      keys: [
        { t: 0, p: stand([0, .75, .0], ft(-.13, .03), ft(.13, .03), { tr: 3, effort: .2, arm: { sf: 6, sa: 8, ef: 6, ea: 0, pn: { x: 0, y: 0, z: -1 }, grip: .9 } }) },
        { t: 1.7, p: stand([0, .7, -.17], ft(-.13, .03), ft(.13, .03), { tr: 72, hd: -8, effort: 1, arm: { sf: 2, sa: 8, ef: 2, ea: 0, pn: { x: 0, y: 0, z: -1 }, grip: .9 } }) },
        { t: 2.1, p: stand([0, .7, -.17], ft(-.13, .03), ft(.13, .03), { tr: 72, hd: -8, effort: 1, arm: { sf: 2, sa: 8, ef: 2, ea: 0, pn: { x: 0, y: 0, z: -1 }, grip: .9 } }) },
        { t: 3.1, p: stand([0, .75, .0], ft(-.13, .03), ft(.13, .03), { tr: 3, effort: .2, arm: { sf: 6, sa: 8, ef: 6, ea: 0, pn: { x: 0, y: 0, z: -1 }, grip: .9 } }) },
        { t: 3.5, p: stand([0, .75, .0], ft(-.13, .03), ft(.13, .03), { tr: 3, effort: .2, arm: { sf: 6, sa: 8, ef: 6, ea: 0, pn: { x: 0, y: 0, z: -1 }, grip: .9 } }) }],
      views: {
        Lado: { az: 90, el: 6, txt: 'Lleva la cadera atrás como cerrando una puerta con los glúteos. Espalda recta y rodillas apenas flexionadas: baja hasta sentir el estiramiento detrás de los muslos.' },
        '3/4': { az: 40, el: 10, txt: 'Baja en 2 tiempos y sube en 1 apretando los glúteos arriba.' },
        Frente: { az: 0, el: 6, txt: 'Pies al ancho de la cadera; la banda sube recta por delante de las piernas, sin abrirse.' },
        'Atrás': { az: 180, el: 10, txt: 'La espalda no se redondea: cadera y hombros bajan y suben juntos.' },
        Agarre: { az: 30, el: 25, d: 1.4, focus: 'grip', txt: 'Pisa la banda con el centro del pie y tómala con las palmas hacia ti. Brazos estirados todo el tiempo.' } },
      muscles: {
        primary: [['hams', 'Isquiotibiales', 'Frenan la bajada y llevan la cadera adelante al subir.'], ['glutes', 'Glúteo mayor', 'Extiende la cadera: es el motor de la subida.']],
        secondary: [['erectors', 'Espalda baja', 'Mantiene la columna recta durante la bisagra.'], ['adductors', 'Aductores', 'Ayudan a extender la cadera.'], ['forearm', 'Antebrazo', 'Sostiene el agarre de la banda.']],
        why: [['Running', 'Cadena posterior más fuerte: zancada más potente y menos riesgo de lesión en isquiotibiales.'], ['Ciclismo', 'Más fuerza en la parte alta del pedaleo y espalda que aguanta la posición.'], ['Natación', 'Patada y salidas con cadera fuerte.']] },
      gear: BAND_GEAR(['Pisa la banda con el centro de los dos pies, al ancho de la cadera.', 'Toma cada lado con una mano, palmas hacia ti, a la altura de los muslos.', 'De pie ya debe haber tensión: si queda floja, acorta el agarre.', 'Brazos estirados: el movimiento es de cadera, no de brazos.'])
    },
    'WP-UNI-003': {
      title: 'Zancada atrás alterna', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {},
      // Abajo la rodilla de atrás queda a unos cm del piso (no apoyada)
      keys: [
        { t: 0, p: stand([0, .75, .03], ft(-.1, .03), ft(.1, .03), { effort: .2 }) },
        { t: 1.3, p: stand([0, .53, -.2], ft(-.1, .03), ft(.1, -.6, .17), { tr: 8, effort: 1, ik: { toeR: [.1, .03, -.44], poleR: [0, -1, .25] } }) },
        { t: 1.6, p: stand([0, .53, -.2], ft(-.1, .03), ft(.1, -.6, .17), { tr: 8, effort: 1, ik: { toeR: [.1, .03, -.44], poleR: [0, -1, .25] } }) },
        { t: 2.6, p: stand([0, .75, .03], ft(-.1, .03), ft(.1, .03), { effort: .2 }) },
        { t: 3.9, p: stand([0, .53, -.2], ft(-.1, -.6, .17), ft(.1, .03), { tr: 8, effort: 1, ik: { toeL: [-.1, .03, -.44], poleL: [0, -1, .25] } }) },
        { t: 4.2, p: stand([0, .53, -.2], ft(-.1, -.6, .17), ft(.1, .03), { tr: 8, effort: 1, ik: { toeL: [-.1, .03, -.44], poleL: [0, -1, .25] } }) },
        { t: 5.2, p: stand([0, .75, .03], ft(-.1, .03), ft(.1, .03), { effort: .2 }) }],
      views: {
        Lado: { az: 90, el: 6, d: 4.4, txt: 'Da un paso largo atrás y baja hasta que la rodilla de atrás casi toque el piso. La rodilla de adelante queda sobre el tobillo.' },
        '3/4': { az: 40, el: 10, d: 4.4, txt: 'Alterna piernas: 8 por lado. Sube empujando con el talón de adelante.' },
        Frente: { az: 0, el: 6, d: 4.4, txt: 'Pasos en línea con la cadera, sin cruzar los pies. La rodilla de adelante no se va hacia adentro.' },
        'Atrás': { az: 180, el: 10, d: 4.4, txt: 'Cadera nivelada y tronco recto durante todo el paso.' } },
      muscles: {
        primary: [['quads', 'Cuádriceps', 'Frena la bajada y extiende la rodilla de adelante.'], ['glutes', 'Glúteo mayor', 'Te saca de la zancada extendiendo la cadera.']],
        secondary: [['gmed', 'Glúteo medio', 'Mantiene la rodilla alineada y la pelvis nivelada.'], ['adductors', 'Aductores', 'Estabilizan la pierna de apoyo.'], ['hams', 'Isquiotibiales', 'Ayudan a extender la cadera.'], ['calves', 'Gemelos y sóleo', 'Equilibran el pie de atrás.']],
        why: [['Running', 'Es una zancada en cámara lenta: más fuerza en una pierna y rodillas más estables.'], ['Ciclismo', 'Equilibra la fuerza entre piernas.'], ['Natación', 'Impulso más fuerte en salidas y vueltas.']] },
      gear: NO_GEAR(['Párate con los pies al ancho de la cadera.', 'Si te cuesta el equilibrio, apoya una mano en un poste o una pared.', 'Para más dificultad, aumenta repeticiones antes que el rango.'])
    },
    'WP-UNI-004': {
      title: 'Sentadilla dividida (split squat)', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {},
      // Abajo la rodilla de atrás queda a unos cm del piso (no apoyada) y el pie de atrás sobre la punta
      keys: [
        { t: 0, p: stand([0, .69, -.05], ft(-.1, .28), ft(.1, -.5, .17), { effort: .2, ik: { toeR: [.1, .03, -.34], poleR: [0, -.3, 1] } }) },
        { t: 1.6, p: stand([0, .53, -.1], ft(-.1, .28), ft(.1, -.5, .17), { tr: 6, effort: 1, ik: { toeR: [.1, .03, -.34], poleR: [0, -1, .25] } }) },
        { t: 1.9, p: stand([0, .53, -.1], ft(-.1, .28), ft(.1, -.5, .17), { tr: 6, effort: 1, ik: { toeR: [.1, .03, -.34], poleR: [0, -1, .25] } }) },
        { t: 2.9, p: stand([0, .69, -.05], ft(-.1, .28), ft(.1, -.5, .17), { effort: .2, ik: { toeR: [.1, .03, -.34], poleR: [0, -.3, 1] } }) },
        { t: 3.3, p: stand([0, .69, -.05], ft(-.1, .28), ft(.1, -.5, .17), { effort: .2, ik: { toeR: [.1, .03, -.34], poleR: [0, -.3, 1] } }) }],
      views: {
        Lado: { az: 90, el: 6, d: 4.2, txt: 'Pies fijos: uno adelante y otro atrás sobre la punta. Baja en vertical hasta que la rodilla de atrás casi toque el piso.' },
        '3/4': { az: 40, el: 10, d: 4.2, txt: '8 por lado: termina todas con una pierna y cambia.' },
        Frente: { az: 0, el: 6, d: 4.2, txt: 'Pies separados al ancho de la cadera, como sobre dos rieles. La rodilla de adelante sigue la punta del pie.' },
        'Atrás': { az: 180, el: 10, d: 4.2, txt: 'Tronco recto y cadera de frente; no gires la pelvis.' } },
      muscles: {
        primary: [['quads', 'Cuádriceps', 'Trabaja sobre todo en la pierna de adelante.'], ['glutes', 'Glúteo mayor', 'Te ayuda a subir desde abajo.']],
        secondary: [['gmed', 'Glúteo medio', 'Mantiene la pelvis nivelada.'], ['adductors', 'Aductores', 'Estabilizan la pierna de apoyo.'], ['calves', 'Gemelos y sóleo', 'Equilibran el pie de atrás.']],
        why: [['Running', 'Fuerza en una pierna, que es como se corre: cada zancada es apoyo unilateral.'], ['Ciclismo', 'Corrige diferencias de fuerza entre piernas.'], ['Natación', 'Piernas más fuertes para salidas y vueltas.']] },
      gear: NO_GEAR(['Da un paso largo y quédate con los pies fijos.', 'El pie de atrás se apoya en la punta.', 'Si te cuesta el equilibrio, separa un poco más los pies hacia los lados.'])
    },
    'WP-UNI-006': {
      title: 'Zancada lateral', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {},
      keys: [
        { t: 0, p: stand([0, .67, .03], ft(-.42, .03), ft(.42, .03), { effort: .2 }) },
        { t: 1.4, p: stand([-.24, .5, -.12], ft(-.42, .03), ft(.42, .03), { tr: 28, effort: 1, ik: { poleL: [-.3, 0, 1] } }) },
        { t: 1.7, p: stand([-.24, .5, -.12], ft(-.42, .03), ft(.42, .03), { tr: 28, effort: 1, ik: { poleL: [-.3, 0, 1] } }) },
        { t: 2.8, p: stand([0, .67, .03], ft(-.42, .03), ft(.42, .03), { effort: .2 }) },
        { t: 4.2, p: stand([.24, .5, -.12], ft(-.42, .03), ft(.42, .03), { tr: 28, effort: 1, ik: { poleR: [.3, 0, 1] } }) },
        { t: 4.5, p: stand([.24, .5, -.12], ft(-.42, .03), ft(.42, .03), { tr: 28, effort: 1, ik: { poleR: [.3, 0, 1] } }) },
        { t: 5.6, p: stand([0, .67, .03], ft(-.42, .03), ft(.42, .03), { effort: .2 }) }],
      views: {
        Frente: { az: 0, el: 8, d: 4.6, txt: 'Pies bien abiertos. Baja hacia un lado llevando la cadera atrás; la otra pierna queda estirada.' },
        '3/4': { az: 35, el: 10, d: 4.6, txt: 'Alterna lados: 8 por lado. Sube empujando con el talón de la pierna doblada.' },
        'Atrás': { az: 180, el: 10, d: 4.6, txt: 'Planta completa en el piso en las dos piernas; el talón no se levanta.' },
        Lado: { az: 90, el: 6, d: 4.6, txt: 'Pecho arriba y espalda recta mientras la cadera va atrás.' } },
      muscles: {
        primary: [['adductors', 'Aductores', 'Se estiran en la pierna recta y trabajan al volver al centro.'], ['quads', 'Cuádriceps', 'Frenan la bajada en la pierna doblada.'], ['glutes', 'Glúteo mayor', 'Empujan para volver al centro.']],
        secondary: [['gmed', 'Glúteo medio', 'Estabiliza la cadera en el movimiento lateral.'], ['hams', 'Isquiotibiales', 'Ayudan a extender la cadera.']],
        why: [['Running', 'Fuerza en el plano lateral: tobillos y rodillas más estables en curvas y terreno irregular.'], ['Ciclismo', 'Cadera más móvil y aductores fuertes.'], ['Natación', 'Movilidad de cadera para la patada de pecho.']] },
      gear: NO_GEAR(['Abre los pies casi el doble del ancho de la cadera, puntas al frente o un poco afuera.', 'Baja solo hasta donde mantengas la espalda recta y el talón apoyado.'])
    },
    'WP-RUN-001': {
      title: 'Elevación de talones a una pierna', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {},
      keys: [
        { t: 0, p: stand([-.03, .75, .03], ft(-.08, .03), ft(.1, -.25, .42), { effort: .2, ik: { toeL: [-.09, .04, .2], toeR: [.1, .36, -.1] } }) },
        { t: 1.0, p: stand([-.03, .83, .05], ft(-.08, .08, .21), ft(.1, -.22, .5), { effort: 1, ik: { toeL: [-.09, .03, .21], toeR: [.1, .44, -.07] } }) },
        { t: 1.4, p: stand([-.03, .83, .05], ft(-.08, .08, .21), ft(.1, -.22, .5), { effort: 1, ik: { toeL: [-.09, .03, .21], toeR: [.1, .44, -.07] } }) },
        { t: 3.2, p: stand([-.03, .75, .03], ft(-.08, .03), ft(.1, -.25, .42), { effort: .2, ik: { toeL: [-.09, .04, .2], toeR: [.1, .36, -.1] } }) },
        { t: 3.6, p: stand([-.03, .75, .03], ft(-.08, .03), ft(.1, -.25, .42), { effort: .2, ik: { toeL: [-.09, .04, .2], toeR: [.1, .36, -.1] } }) }],
      views: {
        Lado: { az: -90, el: 6, txt: 'Sube en 1 tiempo sobre la punta del pie y baja en 2 hasta apoyar el talón. Rodilla estirada pero no bloqueada.' },
        'Atrás': { az: 180, el: 8, txt: 'El talón sube derecho, sin irse hacia afuera: tobillo alineado con la rodilla.' },
        Frente: { az: 0, el: 6, txt: 'Cadera nivelada sobre la pierna de apoyo. 8 por lado.' },
        Pie: { az: -60, el: 12, d: 1.3, focus: 'ankL', txt: 'Apoya la planta completa al bajar. Para más rango, hazlo en el borde de un escalón.' } },
      muscles: {
        primary: [['calves', 'Gemelos y sóleo', 'Suben el talón y absorben el impacto de cada apoyo.']],
        secondary: [['gmed', 'Glúteo medio', 'Mantiene la pelvis estable sobre una pierna.'], ['quads', 'Cuádriceps', 'Mantienen la rodilla firme.']],
        why: [['Running', 'El sóleo y el gemelo soportan varias veces tu peso en cada zancada: menos riesgo de lesión en Aquiles y pantorrilla.'], ['Ciclismo', 'Tobillo más firme en el empuje del pedal.'], ['Natación', 'Impulso en salidas y vueltas.']] },
      gear: NO_GEAR(['Párate cerca de una pared o un poste por si necesitas apoyo con una mano.', 'Pie de apoyo derecho al frente; la otra pierna doblada atrás.'])
    },
    'WP-ACT-002': {
      title: 'Caminata lateral con mini banda', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: { band: 'mini' },
      keys: sideWalkKeys(),
      views: {
        Frente: { az: 0, el: 8, d: 4.8, txt: 'Media sentadilla y pasos cortos al lado: la banda nunca pierde tensión y los pies no se juntan del todo.' },
        '3/4': { az: 35, el: 12, d: 4.8, txt: '10 pasos a cada lado manteniendo la altura de la cadera.' },
        'Atrás': { az: 180, el: 10, d: 4.8, txt: 'Las rodillas empujan contra la banda hacia afuera; no se juntan.' },
        Banda: { az: 20, el: 18, d: 1.6, focus: 'knees', txt: 'Banda justo encima de las rodillas, plana y sin enrollarse.' } },
      muscles: {
        primary: [['gmed', 'Glúteo medio', 'Abre la cadera contra la banda en cada paso.'], ['glutes', 'Glúteo mayor', 'Mantiene la media sentadilla.']],
        secondary: [['quads', 'Cuádriceps', 'Sostienen la flexión de rodillas.'], ['adductors', 'Aductores', 'Controlan el pie que se acerca.']],
        why: [['Running', 'Activa el glúteo medio: rodillas más alineadas y menos dolor de rodilla y cadera.'], ['Ciclismo', 'Rodillas que no se van hacia adentro al pedalear.'], ['Natación', 'Cadera estable para la patada.']] },
      gear: MINI_GEAR
    },
    'WP-UPP-006': {
      title: 'Separación de banda (pull-apart)', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: { band: 'apart' },
      keys: [
        { t: 0, p: stand([0, .75, .03], ft(-.12, .03), ft(.12, .03), { effort: .2, arm: { sf: 88, sa: 4, ef: 88, ea: 4, pn: { x: 0, y: -1, z: 0 }, grip: 1 } }) },
        { t: 1.0, p: stand([0, .75, .03], ft(-.12, .03), ft(.12, .03), { effort: 1, arm: { sf: 88, sa: 82, ef: 88, ea: 82, pn: { x: 0, y: -1, z: 0 }, grip: 1 } }) },
        { t: 1.4, p: stand([0, .75, .03], ft(-.12, .03), ft(.12, .03), { effort: 1, arm: { sf: 88, sa: 82, ef: 88, ea: 82, pn: { x: 0, y: -1, z: 0 }, grip: 1 } }) },
        { t: 2.6, p: stand([0, .75, .03], ft(-.12, .03), ft(.12, .03), { effort: .2, arm: { sf: 88, sa: 4, ef: 88, ea: 4, pn: { x: 0, y: -1, z: 0 }, grip: 1 } }) },
        { t: 3.0, p: stand([0, .75, .03], ft(-.12, .03), ft(.12, .03), { effort: .2, arm: { sf: 88, sa: 4, ef: 88, ea: 4, pn: { x: 0, y: -1, z: 0 }, grip: 1 } }) }],
      views: {
        Frente: { az: 0, el: 8, txt: 'Brazos estirados a la altura del pecho; abre hasta que la banda toque el pecho, juntando las escápulas.' },
        'Atrás': { az: 180, el: 12, txt: 'Las escápulas se juntan al final; hombros abajo, lejos de las orejas.' },
        Lado: { az: 90, el: 6, txt: 'Tronco quieto, sin arquear la espalda baja para ayudarte.' },
        '3/4': { az: 35, el: 12, txt: 'Abre en 1 tiempo y vuelve en 2 sin soltar la tensión.' } },
      muscles: {
        primary: [['deltP', 'Deltoides posterior', 'Lleva los brazos hacia atrás.'], ['rhomb', 'Romboides y trapecio medio', 'Juntan las escápulas.']],
        secondary: [['trap', 'Trapecio superior', 'Estabiliza (no debe subir los hombros).'], ['cuff', 'Manguito rotador', 'Centra y protege el hombro.']],
        why: [['Natación', 'Hombros equilibrados: compensa todo el trabajo de empuje de la brazada.'], ['Running', 'Postura erguida cuando llega el cansancio.'], ['Ciclismo', 'Contrarresta la espalda encorvada sobre la bici.']] },
      gear: BAND_GEAR(['Usa una banda ligera: el ejercicio es de control, no de fuerza.', 'Tómala con las manos al ancho de los hombros, palmas hacia abajo.', 'Brazos estirados al frente, a la altura del pecho.'])
    },
    'WP-SWM-003': {
      title: 'Jalón con cauchos de natación', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: { cords: { y: 1.95 } },
      keys: [
        { t: 0, p: stand([0, .74, -.02], ft(-.13, .03), ft(.13, .03), { tr: 18, hd: -6, effort: .2, arm: { sf: 145, sa: 10, ef: 145, ea: 10, pn: { x: 0, y: 0, z: -1 }, grip: 1 } }) },
        { t: 1.1, p: stand([0, .74, -.02], ft(-.13, .03), ft(.13, .03), { tr: 18, hd: -6, effort: 1, arm: { sf: -8, sa: 10, ef: -8, ea: 10, pn: { x: 0, y: 0, z: -1 }, grip: 1 } }) },
        { t: 1.5, p: stand([0, .74, -.02], ft(-.13, .03), ft(.13, .03), { tr: 18, hd: -6, effort: 1, arm: { sf: -8, sa: 10, ef: -8, ea: 10, pn: { x: 0, y: 0, z: -1 }, grip: 1 } }) },
        { t: 3.0, p: stand([0, .74, -.02], ft(-.13, .03), ft(.13, .03), { tr: 18, hd: -6, effort: .2, arm: { sf: 145, sa: 10, ef: 145, ea: 10, pn: { x: 0, y: 0, z: -1 }, grip: 1 } }) },
        { t: 3.4, p: stand([0, .74, -.02], ft(-.13, .03), ft(.13, .03), { tr: 18, hd: -6, effort: .2, arm: { sf: 145, sa: 10, ef: 145, ea: 10, pn: { x: 0, y: 0, z: -1 }, grip: 1 } }) }],
      views: {
        Lado: { az: -90, el: 6, d: 4.4, txt: 'Brazos estirados: baja las manos en arco desde arriba hasta los muslos, como en la tracción de la brazada.' },
        '3/4': { az: -40, el: 10, d: 4.4, txt: 'Baja en 1 tiempo y sube en 2 controlando el caucho.' },
        Frente: { az: 0, el: 8, d: 4.8, txt: 'Manos al ancho de los hombros; los brazos no se abren hacia los lados.' },
        'Atrás': { az: 180, el: 12, d: 4.4, txt: 'Hombros abajo y abdomen firme: no arquees la espalda al bajar.' } },
      muscles: {
        primary: [['lats', 'Dorsal ancho', 'Baja el brazo estirado: es el músculo principal de la tracción en natación.']],
        secondary: [['triceps', 'Tríceps', 'Mantiene el codo estirado.'], ['abs', 'Abdomen', 'Evita que la espalda se arquee.'], ['deltP', 'Deltoides posterior', 'Acompaña el final del jalón.']],
        why: [['Natación', 'Es el gesto de la tracción: más agua empujada en cada brazada.'], ['Running', 'Mejor braceo y postura.'], ['Ciclismo', 'Tronco estable en la bici.']] },
      gear: CORD_GEAR(['Ancla los cauchos arriba: en un poste o una barra a más altura que tu cabeza.', 'Toma una manija en cada mano y da pasos atrás hasta sentir tensión con los brazos arriba.', 'Tronco un poco inclinado hacia adelante y rodillas suaves.'])
    }
  });

  // ================================================================ TANDA 2 · en el piso, en cuatro apoyos y con apoyos anclados
  const MAT_GEAR = (steps) => ({ name: 'Colchoneta', svg: 'mat', desc: 'Una colchoneta o una superficie blanda que no resbale.', sizes: [], steps });
  const kk = (t, p) => ({ t, p });
  const seqKeys = (list) => list.map(([t, p]) => kk(t, p));

  // Bird dog: apoyos anclados al piso, extremidad que se estira con objetivo en el aire
  const BD = (ext) => {
    const ik = { pel: [0, .41, 0], handL: [-.25, .07, .53], handR: [.25, .07, .53], ankL: [-.11, .09, -.3], ankR: [.11, .09, -.3],
      poleL: [0, -1, 0], poleR: [0, -1, 0], poleArmL: [-.2, 0, -1], poleArmR: [.2, 0, -1],
      toeL: [-.11, .02, -.38], toeR: [.11, .02, -.38] };
    if (ext === 'R') { ik.handR = [.2, .74, 1.03]; ik.ankL = [-.1, .22, -.6]; ik.toeL = [-.1, .2, -.72]; }
    if (ext === 'L') { ik.handL = [-.2, .74, 1.03]; ik.ankR = [.1, .22, -.6]; ik.toeR = [.1, .2, -.72]; }
    return pz({ pitch: 72, tr: 0, hd: -14, effort: ext ? 1 : .3, ik, arm: { sf: 90, sa: 0, ef: 90, ea: 0, pn: { x: 0, y: 0, z: 1 }, grip: .2 } });
  };
  // Flexión: manos y puntas de pies fijas; cambia la inclinación del cuerpo
  const PU = (down) => pz({ pitch: down ? 82 : 67, tr: 0, hd: -10, effort: down ? 1 : .3,
    ik: { pel: [0, down ? .19 : .36, 0], handL: [-.3, .07, .52], handR: [.3, .07, .52], ankL: [-.1, .1, down ? -.65 : -.61], ankR: [.1, .1, down ? -.65 : -.61],
      toeL: [-.1, .02, -.5], toeR: [.1, .02, -.5], poleL: [0, 1, 0], poleR: [0, 1, 0], poleArmL: [-.6, .2, -1], poleArmR: [.6, .2, -1] },
    arm: { sf: 90, sa: 0, ef: 90, ea: 0, pn: { x: 0, y: 0, z: 1 }, grip: .15 } });
  // Puente: hombros en el piso, pies anclados
  const BR = (up, single) => {
    // Arriba: cadera en línea rodilla–cadera–hombro (sin arquear la espalda) y nuca apoyada con la barbilla hacia el pecho
    const ik = { pel: up ? [0, .36, -.04] : [0, .14, 0], ankL: [-.13, .1, .46], ankR: [.13, .1, .46], toeL: [-.15, .03, .62], toeR: [.15, .03, .62],
      poleL: [0, 1, .2], poleR: [0, 1, .2], handL: [-.29, .07, .02], handR: [.29, .07, .02], poleArmL: [-1, -.3, 0], poleArmR: [1, -.3, 0] };
    if (single) { ik.ankR = up ? [.1, .71, .74] : [.1, .52, .7]; ik.toeR = up ? [.1, .77, .9] : [.1, .6, .85]; }
    return pz({ pitch: up ? -112 : -90, tr: 0, hd: up ? 60 : 0, effort: up ? 1 : .3, ik, arm: { sf: 0, sa: 10, ef: 0, ea: 0, pn: { x: 0, y: -1, z: 0 }, grip: .1 } });
  };

  Object.assign(EX, {
    'WP-CORE-005': {
      title: 'Bicho muerto (dead bug)', pin: { joint: 'pelvis', at: [0, .14, 0] }, props: { mat: true },
      keys: seqKeys([
        [0, pz({ pitch: -90, tr: 0, hd: 6, effort: .4, leg: { hf: 90, ha: 4, kf: 0, ka: 2 }, arm: { sf: 90, sa: 6, ef: 90, ea: 6, pn: { x: 1, y: 0, z: 0 }, grip: .3 } })],
        [1.6, pz({ pitch: -90, tr: 0, hd: 6, effort: 1, legL: { hf: 10, ha: 4, kf: 10, ka: 2 }, legR: { hf: 90, ha: 4, kf: 0, ka: 2 }, armL: { sf: 90, sa: 6, ef: 90, ea: 6, pn: { x: 1, y: 0, z: 0 }, grip: .3 }, armR: { sf: 172, sa: 8, ef: 172, ea: 8, pn: { x: 1, y: 0, z: 0 }, grip: .3 } })],
        [1.9, pz({ pitch: -90, tr: 0, hd: 6, effort: 1, legL: { hf: 10, ha: 4, kf: 10, ka: 2 }, legR: { hf: 90, ha: 4, kf: 0, ka: 2 }, armL: { sf: 90, sa: 6, ef: 90, ea: 6, pn: { x: 1, y: 0, z: 0 }, grip: .3 }, armR: { sf: 172, sa: 8, ef: 172, ea: 8, pn: { x: 1, y: 0, z: 0 }, grip: .3 } })],
        [3.0, pz({ pitch: -90, tr: 0, hd: 6, effort: .4, leg: { hf: 90, ha: 4, kf: 0, ka: 2 }, arm: { sf: 90, sa: 6, ef: 90, ea: 6, pn: { x: 1, y: 0, z: 0 }, grip: .3 } })],
        [4.6, pz({ pitch: -90, tr: 0, hd: 6, effort: 1, legR: { hf: 10, ha: 4, kf: 10, ka: 2 }, legL: { hf: 90, ha: 4, kf: 0, ka: 2 }, armR: { sf: 90, sa: 6, ef: 90, ea: 6, pn: { x: 1, y: 0, z: 0 }, grip: .3 }, armL: { sf: 172, sa: 8, ef: 172, ea: 8, pn: { x: 1, y: 0, z: 0 }, grip: .3 } })],
        [4.9, pz({ pitch: -90, tr: 0, hd: 6, effort: 1, legR: { hf: 10, ha: 4, kf: 10, ka: 2 }, legL: { hf: 90, ha: 4, kf: 0, ka: 2 }, armR: { sf: 90, sa: 6, ef: 90, ea: 6, pn: { x: 1, y: 0, z: 0 }, grip: .3 }, armL: { sf: 172, sa: 8, ef: 172, ea: 8, pn: { x: 1, y: 0, z: 0 }, grip: .3 } })],
        [6.0, pz({ pitch: -90, tr: 0, hd: 6, effort: .4, leg: { hf: 90, ha: 4, kf: 0, ka: 2 }, arm: { sf: 90, sa: 6, ef: 90, ea: 6, pn: { x: 1, y: 0, z: 0 }, grip: .3 } })]]),
      views: {
        Lado: { az: 90, el: 14, d: 3.8, txt: 'Boca arriba, brazos al techo y rodillas a 90°. Estira el brazo y la pierna contrarios sin que la espalda baja se despegue del piso.' },
        '3/4': { az: 45, el: 28, d: 3.8, txt: 'Alterna lados despacio: 30″ de trabajo. Exhala al estirar.' },
        Arriba: { az: 10, el: 70, d: 3.4, txt: 'Brazo y pierna contrarios se alejan a la vez, en línea con el cuerpo.' },
        Frente: { az: 0, el: 16, d: 3.8, txt: 'La cadera no se mueve ni rota: el movimiento es solo de brazo y pierna.' } },
      muscles: {
        primary: [['abs', 'Abdomen profundo y recto', 'Mantiene la espalda baja pegada al piso.']],
        secondary: [['obliques', 'Oblicuos', 'Evitan que el tronco rote.'], ['quads', 'Flexores de cadera', 'Controlan la pierna que se estira.'], ['deltF', 'Hombros', 'Controlan el brazo que se estira.']],
        why: [['Running', 'Tronco estable mientras brazos y piernas se mueven en direcciones opuestas, como al correr.'], ['Natación', 'Cuerpo alineado y rotación controlada.'], ['Ciclismo', 'Pelvis quieta: más fuerza al pedal.']] },
      gear: MAT_GEAR(['Acuéstate boca arriba con la espalda baja apoyada.', 'Brazos estirados al techo, rodillas a 90° encima de la cadera.', 'Regresión: estira solo la pierna o solo el brazo.'])
    },
    'WP-CORE-007': {
      title: 'Cuadrupedia alterna (bird dog)', pin: { joint: 'pelvis', at: [0, .41, 0] }, props: { mat: true },
      keys: seqKeys([[0, BD()], [1.4, BD('R')], [2.0, BD('R')], [3.2, BD()], [4.6, BD('L')], [5.2, BD('L')], [6.4, BD()]]),
      views: {
        Lado: { az: 90, el: 10, d: 3.9, txt: 'Manos debajo de los hombros y rodillas debajo de la cadera. Estira brazo y pierna contrarios hasta la línea del cuerpo.' },
        '3/4': { az: 40, el: 18, d: 3.9, txt: 'Sostén 2″ arriba y vuelve despacio. Alterna lados.' },
        'Atrás': { az: 180, el: 22, d: 3.9, txt: 'La cadera no se inclina hacia un lado cuando levantas la pierna.' },
        Arriba: { az: 0, el: 72, d: 3.4, txt: 'Espalda plana como una mesa: podrías apoyar un vaso de agua.' } },
      muscles: {
        primary: [['erectors', 'Espalda baja', 'Mantiene la columna recta.'], ['glutes', 'Glúteo mayor', 'Estira la cadera de la pierna que sube.']],
        secondary: [['abs', 'Abdomen', 'Evita que la espalda se hunda.'], ['deltF', 'Hombros', 'Sostienen el brazo estirado.'], ['gmed', 'Glúteo medio', 'Nivela la pelvis.']],
        why: [['Running', 'Coordinación cruzada brazo-pierna, como en la zancada.'], ['Natación', 'Estabilidad en la rotación de la brazada.'], ['Ciclismo', 'Espalda baja más resistente en posición.']] },
      gear: MAT_GEAR(['Apoya rodillas y manos en la colchoneta.', 'Manos debajo de los hombros, rodillas debajo de la cadera.', 'Mira al piso, un poco adelante de las manos.'])
    },
    'WP-UPP-005': {
      title: 'Flexión de brazos', pin: { joint: 'pelvis', at: [0, .36, 0] }, props: { mat: true }, mocap: 'push_up', mocapSpeed: .62,
      keys: seqKeys([[0, PU()], [1.24, PU(1)], [2.47, PU()]]),
      views: {
        Lado: { az: 90, el: 8, d: 3.9, txt: 'Cuerpo en una sola línea de la cabeza a los talones. Baja el pecho en 2 tiempos y sube en 1.' },
        '3/4': { az: 40, el: 16, d: 3.9, txt: 'Codos a unos 45° del cuerpo, no abiertos en T.' },
        Frente: { az: 0, el: 12, d: 3.6, txt: 'Manos un poco más abiertas que los hombros, dedos al frente.' },
        'Atrás': { az: 160, el: 14, d: 3.9, txt: 'Codos a unos 45° del cuerpo y hombros lejos de las orejas. Regresión: apoya las rodillas.' } },
      muscles: {
        primary: [['pecs', 'Pectoral', 'Empuja el cuerpo hacia arriba.'], ['triceps', 'Tríceps', 'Estira los codos.']],
        secondary: [['deltF', 'Deltoides anterior', 'Ayuda al empuje.'], ['abs', 'Abdomen', 'Mantiene el cuerpo recto como una tabla.']],
        why: [['Natación', 'Hombros y pecho fuertes para la fase final de la brazada.'], ['Running', 'Tren superior y tronco firmes para el braceo.'], ['Ciclismo', 'Brazos y hombros que aguantan el peso sobre el manubrio.']] },
      gear: MAT_GEAR(['Manos en el piso un poco más abiertas que los hombros.', 'Puntas de los pies apoyadas, abdomen y glúteos firmes.', 'Si no logras 12 con buena técnica, apoya las rodillas.'])
    },
    'WP-UPP-007': {
      title: 'Y-T boca abajo', pin: { joint: 'pelvis', at: [0, .13, 0] }, props: { mat: true },
      keys: seqKeys([
        [0, pz({ pitch: 90, hd: -8, effort: .3, leg: LEG0, arm: { sf: 176, sa: 34, ef: 176, ea: 34, pn: { x: 0, y: -1, z: 0 }, grip: .3 } })],
        [1.0, pz({ pitch: 90, hd: -4, effort: 1, leg: LEG0, arm: { sf: 194, sa: 34, ef: 194, ea: 34, pn: { x: 0, y: -1, z: 0 }, grip: .3 } })],
        [1.4, pz({ pitch: 90, hd: -4, effort: 1, leg: LEG0, arm: { sf: 194, sa: 34, ef: 194, ea: 34, pn: { x: 0, y: -1, z: 0 }, grip: .3 } })],
        [2.4, pz({ pitch: 90, hd: -8, effort: .3, leg: LEG0, arm: { sf: 176, sa: 34, ef: 176, ea: 34, pn: { x: 0, y: -1, z: 0 }, grip: .3 } })],
        [3.2, pz({ pitch: 90, hd: -8, effort: .3, leg: LEG0, arm: { sf: -2, sa: 88, ef: -2, ea: 88, pn: { x: 0, y: -1, z: 0 }, grip: .3 } })],
        [4.2, pz({ pitch: 90, hd: -4, effort: 1, leg: LEG0, arm: { sf: -16, sa: 88, ef: -16, ea: 88, pn: { x: 0, y: -1, z: 0 }, grip: .3 } })],
        [4.6, pz({ pitch: 90, hd: -4, effort: 1, leg: LEG0, arm: { sf: -16, sa: 88, ef: -16, ea: 88, pn: { x: 0, y: -1, z: 0 }, grip: .3 } })],
        [5.6, pz({ pitch: 90, hd: -8, effort: .3, leg: LEG0, arm: { sf: -2, sa: 88, ef: -2, ea: 88, pn: { x: 0, y: -1, z: 0 }, grip: .3 } })],
        [6.4, pz({ pitch: 90, hd: -8, effort: .3, leg: LEG0, arm: { sf: 176, sa: 34, ef: 176, ea: 34, pn: { x: 0, y: -1, z: 0 }, grip: .3 } })]]),
      views: {
        '3/4': { az: 140, el: 30, d: 3.8, txt: 'Boca abajo: sube los brazos en Y y luego en T, apenas unos centímetros del piso. Pulgares hacia el techo.' },
        Arriba: { az: 0, el: 75, d: 3.4, txt: 'En Y los brazos forman una letra Y con el cuerpo; en T, salen a los lados.' },
        Lado: { az: 90, el: 10, d: 3.8, txt: 'La frente mira al piso: no levantes la cabeza para ayudarte.' } },
      muscles: {
        primary: [['trap', 'Trapecio medio e inferior', 'Bajan y juntan las escápulas.'], ['rhomb', 'Romboides', 'Juntan las escápulas en la T.']],
        secondary: [['deltP', 'Deltoides posterior', 'Levanta el brazo.'], ['cuff', 'Manguito rotador', 'Protege el hombro.'], ['erectors', 'Espalda baja', 'Mantiene el pecho estable.']],
        why: [['Natación', 'Escápulas fuertes y hombros sanos ante miles de brazadas.'], ['Running', 'Postura erguida en los kilómetros finales.'], ['Ciclismo', 'Compensa la espalda encorvada sobre la bici.']] },
      gear: MAT_GEAR(['Acuéstate boca abajo con la frente sobre la colchoneta.', 'Pulgares hacia arriba durante todo el ejercicio.', 'Sube poco: el objetivo es control, no altura.'])
    },
    'WP-ACT-003': {
      title: 'Puente de glúteo con mini banda', pin: { joint: 'pelvis', at: [0, .14, 0] }, props: { mat: true, band: 'mini' },
      keys: seqKeys([[0, BR()], [1.1, BR(1)], [1.6, BR(1)], [2.8, BR()], [3.2, BR()]]),
      views: {
        Lado: { az: 90, el: 8, d: 3.8, txt: 'Boca arriba, pies apoyados. Sube la cadera hasta formar una línea de rodillas a hombros; aprieta glúteos 1″ arriba.' },
        '3/4': { az: 40, el: 16, d: 3.8, txt: 'Sube en 1 tiempo, baja en 2. Las rodillas empujan la banda hacia afuera.' },
        Frente: { az: 0, el: 14, d: 3.6, txt: 'Rodillas alineadas con los pies: la banda no deja que se junten.' },
        Banda: { az: 20, el: 30, d: 1.5, focus: 'knees', txt: 'Mini banda justo encima de las rodillas.' } },
      muscles: {
        primary: [['glutes', 'Glúteo mayor', 'Sube la cadera.'], ['gmed', 'Glúteo medio', 'Empuja las rodillas contra la banda.']],
        secondary: [['hams', 'Isquiotibiales', 'Ayudan a extender la cadera.'], ['erectors', 'Espalda baja', 'Estabiliza (no debe arquearse).']],
        why: [['Running', 'Activa los glúteos antes de correr: más empuje y menos carga en la espalda baja.'], ['Ciclismo', 'Glúteos activos en el pedaleo.'], ['Natación', 'Cadera firme para la patada.']] },
      gear: MINI_GEAR
    },
    'WP-UNI-005': {
      title: 'Puente de glúteo a una pierna', pin: { joint: 'pelvis', at: [0, .14, 0] }, props: { mat: true },
      keys: seqKeys([[0, BR(0, 1)], [1.1, BR(1, 1)], [1.6, BR(1, 1)], [2.8, BR(0, 1)], [3.2, BR(0, 1)]]),
      views: {
        Lado: { az: -90, el: 8, d: 3.8, txt: 'Una pierna estirada en línea con el muslo. Sube la cadera empujando con el talón de apoyo.' },
        '3/4': { az: -40, el: 16, d: 3.8, txt: '8 por lado: termina un lado y cambia.' },
        Frente: { az: 0, el: 14, d: 3.6, txt: 'La cadera sube pareja: no se cae hacia el lado de la pierna estirada.' } },
      muscles: {
        primary: [['glutes', 'Glúteo mayor', 'Sube la cadera con una sola pierna.']],
        secondary: [['hams', 'Isquiotibiales', 'Ayudan a extender la cadera.'], ['gmed', 'Glúteo medio', 'Evita que la pelvis caiga.'], ['abs', 'Abdomen', 'Estabiliza el tronco.']],
        why: [['Running', 'Cada zancada es apoyo de una pierna: glúteo fuerte y pelvis estable.'], ['Ciclismo', 'Iguala la fuerza entre piernas.'], ['Natación', 'Cadera estable.']] },
      gear: MAT_GEAR(['Boca arriba, pie de apoyo cerca de la cadera.', 'Estira la otra pierna en línea con el muslo.', 'Regresión: puente con los dos pies.'])
    },
    'WP-CORE-008': {
      title: 'Press Pallof con banda', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: { pallof: [1.5, 1.12, .32] },
      keys: [
        { t: 0, p: stand([0, .73, .02], ft(-.16, .03), ft(.16, .03), { effort: .4, arm: { sf: 32, sa: -18, ef: 122, ea: -30, pn: { x: 1, y: 0, z: 0 }, grip: 1 } }) },
        { t: 1.0, p: stand([0, .73, .02], ft(-.16, .03), ft(.16, .03), { effort: 1, arm: { sf: 88, sa: -12, ef: 88, ea: -12, pn: { x: 1, y: 0, z: 0 }, grip: 1 } }) },
        { t: 2.6, p: stand([0, .73, .02], ft(-.16, .03), ft(.16, .03), { effort: 1, arm: { sf: 88, sa: -12, ef: 88, ea: -12, pn: { x: 1, y: 0, z: 0 }, grip: 1 } }) },
        { t: 3.6, p: stand([0, .73, .02], ft(-.16, .03), ft(.16, .03), { effort: .4, arm: { sf: 32, sa: -18, ef: 122, ea: -30, pn: { x: 1, y: 0, z: 0 }, grip: 1 } }) },
        { t: 4.0, p: stand([0, .73, .02], ft(-.16, .03), ft(.16, .03), { effort: .4, arm: { sf: 32, sa: -18, ef: 122, ea: -30, pn: { x: 1, y: 0, z: 0 }, grip: 1 } }) }],
      views: {
        Frente: { az: 0, el: 8, d: 4.6, txt: 'De lado al anclaje, banda a la altura del pecho. Empuja las manos al frente y aguanta: el tronco no gira hacia la banda.' },
        '3/4': { az: 30, el: 12, d: 4.6, txt: 'Sostén 2″ con los brazos estirados y vuelve al pecho. Cambia de lado en cada ronda.' },
        Arriba: { az: 0, el: 70, d: 3.8, txt: 'Las manos salen y vuelven en línea recta frente al esternón.' },
        Lado: { az: -90, el: 8, d: 4.2, txt: 'Rodillas suaves, glúteos y abdomen firmes.' } },
      muscles: {
        primary: [['obliques', 'Oblicuos', 'Frenan la rotación hacia la banda.'], ['abs', 'Abdomen profundo', 'Mantiene el tronco quieto.']],
        secondary: [['gmed', 'Glúteo medio', 'Estabiliza la cadera.'], ['deltF', 'Hombros', 'Sostienen los brazos estirados.']],
        why: [['Running', 'Controla la rotación del tronco en cada zancada.'], ['Natación', 'Rotación controlada del cuerpo en la brazada.'], ['Ciclismo', 'Tronco estable en sprints y subidas de pie.']] },
      gear: BAND_GEAR(['Ancla la banda a un poste firme a la altura del pecho.', 'Ponte de lado y aléjate hasta que tenga tensión con las manos en el pecho.', 'Toma la banda con las dos manos juntas.'])
    },
    'WP-PRE-001': {
      title: 'Rotación externa de hombro con banda', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: { band: 'hands' },
      keys: [
        { t: 0, p: stand([0, .75, .03], ft(-.12, .03), ft(.12, .03), { effort: .3, arm: { sf: 2, sa: 6, ef: 88, ea: 4, pn: { x: 0, y: 1, z: 0 }, grip: .85 } }) },
        { t: 1.0, p: stand([0, .75, .03], ft(-.12, .03), ft(.12, .03), { effort: 1, arm: { sf: 2, sa: 6, ef: 88, ea: 58, pn: { x: 0, y: 1, z: 0 }, grip: .85 } }) },
        { t: 1.4, p: stand([0, .75, .03], ft(-.12, .03), ft(.12, .03), { effort: 1, arm: { sf: 2, sa: 6, ef: 88, ea: 58, pn: { x: 0, y: 1, z: 0 }, grip: .85 } }) },
        { t: 2.6, p: stand([0, .75, .03], ft(-.12, .03), ft(.12, .03), { effort: .3, arm: { sf: 2, sa: 6, ef: 88, ea: 4, pn: { x: 0, y: 1, z: 0 }, grip: .85 } }) },
        { t: 3.0, p: stand([0, .75, .03], ft(-.12, .03), ft(.12, .03), { effort: .3, arm: { sf: 2, sa: 6, ef: 88, ea: 4, pn: { x: 0, y: 1, z: 0 }, grip: .85 } }) }],
      views: {
        Frente: { az: 0, el: 10, d: 3.6, txt: 'Codos pegados a las costillas y doblados a 90°. Abre los antebrazos hacia afuera sin despegar los codos.' },
        Arriba: { az: 0, el: 70, d: 3.2, txt: 'Los antebrazos giran como las agujas de un reloj; el codo es el eje.' },
        '3/4': { az: 35, el: 14, d: 3.6, txt: 'Abre en 1 tiempo y vuelve en 2. Banda ligera.' } },
      muscles: {
        primary: [['cuff', 'Manguito rotador (infraespinoso)', 'Gira el brazo hacia afuera y centra el hombro.']],
        secondary: [['deltP', 'Deltoides posterior', 'Acompaña el giro.'], ['rhomb', 'Romboides', 'Mantienen las escápulas atrás.']],
        why: [['Natación', 'Prevención número uno del hombro del nadador.'], ['Running', 'Hombros equilibrados para un braceo relajado.'], ['Ciclismo', 'Compensa la postura de hombros adelante.']] },
      gear: BAND_GEAR(['Usa la banda más ligera.', 'Tómala con las dos manos, palmas hacia arriba y la banda tensa entre las manos; codos pegados al cuerpo.', 'Si se despegan los codos, pon una toalla enrollada entre codo y costilla.'])
    },
    'WP-SWM-002': {
      title: 'Tracción de brazada con cauchos', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: { cords: { y: .95 } },
      keys: (() => {
        const ARM = { sf: 90, sa: 10, ef: 90, ea: 8, pn: { x: 0, y: 0, z: -1 }, grip: 1 };
        const K = (t, hy, hz, hx, pole, palm, eff) => ({ t, p: stand([0, .72, -.06], ft(-.15, .03), ft(.15, .03), { tr: 58, hd: -28, effort: eff, arm: ARM,
          ik: { handL: [-hx, hy, hz], handR: [hx, hy, hz], poleArmL: [-pole[0], pole[1], pole[2]], poleArmR: pole, palmL: palm, palmR: palm } }) });
        return [
          K(0, .9, .84, .2, [.5, .6, .2], [0, -.6, .8], .3),       // brazos estirados al frente (entrada)
          K(.55, .66, .64, .23, [.4, 1, .2], [0, -.35, -1], .8),   // agarre: codo alto, la mano cae por debajo del codo
          K(.95, .55, .3, .21, [.5, 1, -.2], [0, -.2, -1], 1),     // tracción bajo el pecho
          K(1.3, .66, -.04, .24, [.3, .4, -1], [0, .3, -1], 1),    // empuje hasta la cadera
          K(1.5, .66, -.04, .24, [.3, .4, -1], [0, .3, -1], 1),
          K(2.05, .8, .42, .3, [1, .3, 0], [0, -1, 0], .3),        // recobro por el costado
          K(2.6, .9, .84, .2, [.5, .6, .2], [0, -.6, .8], .3)];
      })(),
      views: {
        Lado: { az: -90, el: 8, d: 4.2, txt: 'Tronco inclinado como nadando. Codo alto primero (agarre del agua) y luego empuja hasta la cadera.' },
        '3/4': { az: -40, el: 14, d: 4.2, txt: 'Tira en 1 tiempo y vuelve en 2. 30″ por serie.' },
        Frente: { az: 0, el: 10, d: 4.6, txt: 'Manos al ancho de los hombros; los codos quedan por encima de las manos en el agarre.' },
        Agarre: { az: -30, el: 20, d: 1.5, focus: 'grip', txt: 'Manijas o paletas con la palma hacia atrás, como empujando el agua.' } },
      muscles: {
        primary: [['lats', 'Dorsal ancho', 'Es el motor de la tracción.'], ['triceps', 'Tríceps', 'Termina el empuje hasta la cadera.']],
        secondary: [['deltP', 'Deltoides posterior', 'Lleva el brazo atrás.'], ['cuff', 'Manguito rotador', 'Sostiene el codo alto.'], ['abs', 'Abdomen', 'Sostiene el tronco inclinado.']],
        why: [['Natación', 'Es la brazada completa fuera del agua: agarre con codo alto y empuje final.'], ['Running', 'Braceo más potente.'], ['Ciclismo', 'Espalda y tronco firmes.']] },
      gear: CORD_GEAR(['Ancla los cauchos a la altura de la cadera.', 'Da pasos atrás e inclina el tronco hasta quedar casi horizontal.', 'Rodillas suaves y espalda recta.'])
    },
    'WP-MOB-003': {
      title: 'Flexor de cadera desde rodilla', pin: { joint: 'ankR', at: [null, L.ank, 0] }, props: { mat: true },
      keys: seqKeys([
        [0, stand([0, .45, -.08], [-.12, .09, -.45], [.12, .12, .36], { effort: .3, ik: { toeL: [-.12, .02, -.32], poleL: [0, -1, .3] }, arm: { sf: 8, sa: 10, ef: 8, ea: 4 } })],
        [1.6, stand([0, .43, .04], [-.12, .09, -.45], [.12, .12, .36], { tr: -6, effort: 1, ik: { toeL: [-.12, .02, -.32], poleL: [0, -1, .3] }, armL: { sf: 172, sa: 12, ef: 172, ea: 12, pn: { x: 1, y: 0, z: 0 }, grip: .2 }, armR: { sf: 8, sa: 10, ef: 8, ea: 4, pn: { x: 1, y: 0, z: 0 }, grip: .3 } })],
        [3.2, stand([0, .43, .04], [-.12, .09, -.45], [.12, .12, .36], { tr: -6, effort: 1, ik: { toeL: [-.12, .02, -.32], poleL: [0, -1, .3] }, armL: { sf: 172, sa: 12, ef: 172, ea: 12, pn: { x: 1, y: 0, z: 0 }, grip: .2 }, armR: { sf: 8, sa: 10, ef: 8, ea: 4, pn: { x: 1, y: 0, z: 0 }, grip: .3 } })],
        [4.6, stand([0, .45, -.08], [-.12, .09, -.45], [.12, .12, .36], { effort: .3, ik: { toeL: [-.12, .02, -.32], poleL: [0, -1, .3] }, arm: { sf: 8, sa: 10, ef: 8, ea: 4 } })]]),
      views: {
        Lado: { az: -90, el: 6, d: 4, txt: 'Una rodilla en el piso y el otro pie adelante. Aprieta el glúteo de la rodilla apoyada y lleva la cadera adelante; estira ese brazo hacia arriba.' },
        '3/4': { az: 40, el: 12, d: 4, txt: '5 por lado, 2″ en la posición de estiramiento.' },
        Frente: { az: 0, el: 8, d: 4, txt: 'Cadera de frente; el estiramiento se siente al frente de la cadera de la rodilla apoyada.' } },
      muscles: {
        primary: [['quads', 'Flexores de cadera (psoas) y recto femoral', 'Se estiran al llevar la cadera adelante.']],
        secondary: [['glutes', 'Glúteo de la rodilla apoyada', 'Se activa para abrir la cadera.'], ['obliques', 'Oblicuos', 'Acompañan el brazo que sube.']],
        why: [['Running', 'Cadera libre para una zancada completa.'], ['Ciclismo', 'Compensa las horas en flexión de cadera sobre la bici.'], ['Natación', 'Mejor posición horizontal del cuerpo.']] },
      gear: MAT_GEAR(['Rodilla de atrás sobre la colchoneta.', 'Pie de adelante con la planta completa apoyada.', 'No arquees la espalda baja: el movimiento sale de la cadera.'])
    }
  });

  // ================================================================ TANDA 3 · calentamiento WOLFPACK (tobillos → hombros) y core de Diego
  const HH = { sf: -10, sa: 40, ef: 30, ea: -40, pn: { x: 1, y: 0, z: 0 }, grip: .2 };           // manos en la cintura (motor)
  const HIP = (pel) => ({ handL: [pel[0] - .2, pel[1] + .17, pel[2] + .03], handR: [pel[0] + .2, pel[1] + .17, pel[2] + .03], poleArmL: [-1, .1, -.9], poleArmR: [1, .1, -.9] });
  const W = (pel, aL, aR, ik = {}, o = {}) => stand(pel, aL, aR, Object.assign({ tr: 2, hd: -2, effort: .4, arm: HH }, o, { ik: Object.assign(HIP(pel), ik) }));
  const SL = [-.13, .12, .03], SR = [.13, .12, .03];                                              // pies de apoyo
  const PL = [-.03, .745, .03], PR = [.03, .745, .03], P0 = [0, .745, .03];                       // pelvis sobre el pie de apoyo
  const WARM_GEAR = (steps) => NO_GEAR(steps);
  const WARM_WHY = (r, c, n) => [['Running', r], ['Ciclismo', c], ['Natación', n]];

  // Círculo de la pelvis (giros de cadera)
  function hipCircleKeys() {
    const keys = [];
    for (let k = 0; k <= 12; k++) {
      const a = k / 12 * Math.PI * 2, pel = [.065 * Math.cos(a), .735, .03 + .065 * Math.sin(a)];
      keys.push(kk(k * .3, W(pel, [-.2, .12, .03], [.2, .12, .03], { toeL: [-.23, .04, .2], toeR: [.23, .04, .2] }, { tr: -6 * Math.sin(a), effort: .5 })));
    }
    return keys;
  }
  // Círculos de brazos estirados a los lados (las manos dibujan un círculo)
  function armCircleKeys() {
    const keys = [];
    for (let k = 0; k <= 12; k++) {
      const a = k / 12 * Math.PI * 2, y = 1.32 + .21 * Math.sin(a), z = .04 + .21 * Math.cos(a);
      keys.push(kk(k * .22, stand(P0, SL, SR, { tr: 2, hd: -2, effort: .5, arm: { sf: 10, sa: 85, ef: 10, ea: 85, pn: { x: 0, y: -1, z: 0 }, grip: .1 },
        ik: { handL: [-.7, y, z], handR: [.7, y, z], poleArmL: [0, -1, 0], poleArmR: [0, -1, 0] } })));
    }
    return keys;
  }
  // Plancha manos/codos: l, r = 0 codo apoyado, 1 mano apoyada
  const UD = (l, r) => {
    const n = l + r, side = (s, up) => up ? [s * .3, .07, .52] : [s * .15, .06, .68];
    return pz({ pitch: [78, 72.5, 67][n], tr: 0, hd: -10, effort: .9,
      ik: { pel: [0, [.25, .3, .36][n], 0], handL: side(-1, l), handR: side(1, r), ankL: [-.1, .12, -.68], ankR: [.1, .12, -.68],
        toeL: [-.1, .02, -.56], toeR: [.1, .02, -.56], poleL: [0, -1, 0], poleR: [0, -1, 0],
        poleArmL: l ? [-.6, .2, -1] : [-.2, -1, -.6], poleArmR: r ? [.6, .2, -1] : [.2, -1, -.6] },
      arm: { sf: 90, sa: 0, ef: 90, ea: 0, pn: { x: 0, y: 0, z: 1 }, grip: .15 } });
  };
  const HOL = (rk) => pz({ pitch: -90 + rk, tr: 24, hd: 8, effort: .9, footFree: true, leg: { hf: 30, ha: 3, kf: 30, ka: 3 },
    arm: { sf: 160, sa: 10, ef: 165, ea: 10, pn: { x: 1, y: 0, z: 0 }, grip: .2 } });
  const PRN = (up) => pz({ pitch: 90, tr: up ? -32 : -4, hd: up ? -6 : 0, effort: up ? 1 : .3, leg: LEG0,
    arm: { sf: up ? 22 : 8, sa: 12, ef: up ? 22 : 8, ea: 12, pn: { x: 0, y: 1, z: 0 }, grip: .2 } });
  const DC = (c) => pz({ pitch: -90, tr: c ? 32 : 2, hd: c ? 14 : 4, effort: c ? 1 : .35, footFree: true,
    leg: { hf: c ? 118 : 62, ha: 4, kf: c ? 40 : 20, ka: 3 }, arm: { sf: c ? 55 : 20, sa: 8, ef: c ? 55 : 20, ea: 8, pn: { x: 1, y: 0, z: 0 }, grip: .2 } });

  Object.assign(EX, {
    'WP-MOB-006': {
      title: 'Tobillos: punta arriba y abajo', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {},
      keys: seqKeys([
        [0, W(PL, SL, SR)],
        [.6, W(PL, SL, [.12, .27, .22], { toeR: [.12, .2, .39], poleR: [0, 0, 1] })],
        [1.2, W(PL, SL, [.12, .27, .22], { toeR: [.12, .36, .36], poleR: [0, 0, 1] }, { effort: .8 })],
        [1.9, W(PL, SL, [.12, .27, .22], { toeR: [.12, .13, .37], poleR: [0, 0, 1] }, { effort: .8 })],
        [2.6, W(PL, SL, [.12, .27, .22], { toeR: [.12, .36, .36], poleR: [0, 0, 1] }, { effort: .8 })],
        [3.3, W(PL, SL, [.12, .27, .22], { toeR: [.12, .13, .37], poleR: [0, 0, 1] }, { effort: .8 })],
        [4.0, W(PL, SL, [.12, .27, .22], { toeR: [.12, .2, .39], poleR: [0, 0, 1] })],
        [4.6, W(PL, SL, SR)]]),
      views: {
        Lado: { az: 90, el: 6, d: 4, txt: 'Levanta un pie unos centímetros. Lleva la punta hacia arriba y luego hacia abajo, despacio y en todo el rango.' },
        Pie: { az: 70, el: 10, d: 1.4, focus: 'ankR', txt: 'Se mueve solo el tobillo: la rodilla y la pierna se quedan quietas.' },
        Frente: { az: 0, el: 6, d: 4, txt: '10 por pie. Si te cuesta el equilibrio, apoya una mano en un poste.' } },
      muscles: {
        primary: [['calves', 'Tobillo: gemelo, sóleo y tibial', 'Llevan la punta del pie arriba y abajo y calientan el tendón de Aquiles.']],
        secondary: [['gmed', 'Glúteo medio', 'Te sostiene en equilibrio sobre una pierna.']],
        why: WARM_WHY('El tobillo recibe cada impacto: llega caliente y con rango completo.', 'Tobillo suelto para un pedaleo redondo.', 'Patada con el tobillo estirado y flexible.') },
      gear: WARM_GEAR(['Párate derecho con las manos en la cintura.', 'Si te cuesta el equilibrio, apoya una mano en un poste o una pared.'])
    },
    'WP-MOB-007': {
      title: 'Talón a la cola', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {},
      keys: seqKeys([
        [0, W(P0, SL, SR)],
        [.7, W(PR, [-.1, .64, -.13], SR, { toeL: [-.1, .72, -.3], poleL: [0, -.5, 1] }, { effort: .8 })],
        [1.0, W(PR, [-.1, .64, -.13], SR, { toeL: [-.1, .72, -.3], poleL: [0, -.5, 1] }, { effort: .8 })],
        [1.6, W(P0, SL, SR)],
        [2.3, W(PL, SL, [.1, .64, -.13], { toeR: [.1, .72, -.3], poleR: [0, -.5, 1] }, { effort: .8 })],
        [2.6, W(PL, SL, [.1, .64, -.13], { toeR: [.1, .72, -.3], poleR: [0, -.5, 1] }, { effort: .8 })],
        [3.2, W(P0, SL, SR)]]),
      views: {
        '3/4 atrás': { az: 140, el: 8, d: 4, txt: 'Dobla la rodilla y lleva el talón hacia la cola. La rodilla apunta al piso, no adelante.' },
        Lado: { az: 90, el: 6, d: 4, txt: 'Alterna piernas: 10 con cada una, a ritmo suave.' },
        'Atrás': { az: 180, el: 8, d: 4, txt: 'El tronco se mantiene derecho; no te inclines hacia adelante para alcanzar.' } },
      muscles: {
        primary: [['quads', 'Cuádriceps', 'Se estiran cuando el talón llega a la cola.'], ['hams', 'Isquiotibiales', 'Doblan la rodilla para subir el talón.']],
        secondary: [['gmed', 'Glúteo medio', 'Estabiliza la cadera sobre la pierna de apoyo.']],
        why: WARM_WHY('Prepara la recogida de la pierna en cada zancada.', 'Rodilla lista para la fase de subida del pedal.', 'Calienta la rodilla para la patada.') },
      gear: WARM_GEAR(['Pies al ancho de la cadera y manos en la cintura.', 'Si quieres más estiramiento, sostén el pie con la mano un segundo.'])
    },
    'WP-MOB-008': {
      title: 'Balanceo de pierna adelante y atrás', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {},
      keys: seqKeys([
        [0, stand(PL, SL, [.12, .38, .55], { tr: -4, hd: -2, effort: .7, arm: { sf: 10, sa: 55, ef: 10, ea: 55, pn: { x: 0, y: -1, z: 0 }, grip: .2 }, ik: { toeR: [.12, .47, .71], poleR: [0, 0, 1] } })],
        [1.0, stand(PL, SL, [.12, .22, -.26], { tr: 8, hd: -2, effort: .7, arm: { sf: 10, sa: 55, ef: 10, ea: 55, pn: { x: 0, y: -1, z: 0 }, grip: .2 }, ik: { toeR: [.12, .13, -.12], poleR: [0, 0, 1] } })],
        [2.0, stand(PL, SL, [.12, .38, .55], { tr: -4, hd: -2, effort: .7, arm: { sf: 10, sa: 55, ef: 10, ea: 55, pn: { x: 0, y: -1, z: 0 }, grip: .2 }, ik: { toeR: [.12, .47, .71], poleR: [0, 0, 1] } })]]),
      views: {
        Lado: { az: 90, el: 6, d: 4.2, txt: 'Balancea la pierna adelante y atrás como un péndulo, con la rodilla casi estirada.' },
        '3/4': { az: 50, el: 10, d: 4.2, txt: 'Empieza con un rango corto y agrándalo poco a poco. 10 por pierna.' },
        Frente: { az: 0, el: 6, d: 4.2, txt: 'La cadera mira siempre al frente; el tronco no se balancea con la pierna.' } },
      muscles: {
        primary: [['hams', 'Isquiotibiales', 'Se estiran cuando la pierna va adelante.'], ['quads', 'Flexores de cadera', 'Llevan la pierna adelante y se estiran cuando va atrás.']],
        secondary: [['glutes', 'Glúteo', 'Lleva la pierna atrás.'], ['abs', 'Abdomen', 'Mantiene el tronco quieto.']],
        why: WARM_WHY('Abre la cadera para una zancada completa desde el primer kilómetro.', 'Cadera suelta antes de pedalear.', 'Prepara la patada desde la cadera.') },
      gear: WARM_GEAR(['Párate de lado junto a un poste o un árbol; si lo necesitas, apóyate con una mano.', 'Pie de apoyo firme y rodilla apenas doblada.'])
    },
    'WP-MOB-009': {
      title: 'Aperturas de pierna', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {},
      keys: seqKeys([
        [0, stand([-.04, .745, .03], SL, [.5, .27, .1], { tr: 2, hd: -2, effort: .7, arm: { sf: 80, sa: 10, ef: 80, ea: 10, pn: { x: 1, y: 0, z: 0 }, grip: .3 }, ik: { toeR: [.5, .22, .27], poleR: [0, 0, 1] } })],
        [1.0, stand([-.04, .745, .03], SL, [-.17, .18, .22], { tr: 2, hd: -2, effort: .7, arm: { sf: 80, sa: 10, ef: 80, ea: 10, pn: { x: 1, y: 0, z: 0 }, grip: .3 }, ik: { toeR: [-.18, .12, .39], poleR: [0, 0, 1] } })],
        [2.0, stand([-.04, .745, .03], SL, [.5, .27, .1], { tr: 2, hd: -2, effort: .7, arm: { sf: 80, sa: 10, ef: 80, ea: 10, pn: { x: 1, y: 0, z: 0 }, grip: .3 }, ik: { toeR: [.5, .22, .27], poleR: [0, 0, 1] } })]]),
      views: {
        Frente: { az: 0, el: 6, d: 4, txt: 'Mirando a un poste o un árbol, balancea la pierna hacia afuera y luego por delante de la otra.' },
        '3/4': { az: 30, el: 10, d: 4, txt: '10 por pierna, agrandando el rango poco a poco.' },
        'Atrás': { az: 180, el: 8, d: 4, txt: 'El tronco se queda derecho: no te inclines hacia el lado de la pierna.' } },
      muscles: {
        primary: [['adductors', 'Aductores', 'Se estiran cuando la pierna se abre.'], ['gmed', 'Glúteo medio', 'Lleva la pierna hacia afuera.']],
        secondary: [['obliques', 'Oblicuos', 'Mantienen el tronco quieto.']],
        why: WARM_WHY('Cadera estable de lado a lado en cada apoyo.', 'Rodillas alineadas al pedalear.', 'Cadera suelta para la patada de pecho y la rotación.') },
      gear: WARM_GEAR(['Párate de frente a un poste, un árbol o una pared y apoya las manos.', 'Pie de apoyo firme, puntas al frente.'])
    },
    'WP-MOB-010': {
      title: 'Giros de cadera', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {}, linear: true,
      keys: hipCircleKeys(),
      views: {
        Frente: { az: 0, el: 8, d: 4, txt: 'Manos en la cintura y pies un poco más abiertos que la cadera. Dibuja un círculo amplio con la cadera.' },
        '3/4': { az: 40, el: 12, d: 4, txt: '10 giros hacia un lado y 10 hacia el otro.' },
        Lado: { az: 90, el: 6, d: 4, txt: 'Las rodillas se mantienen suaves y los pies no se mueven.' } },
      muscles: {
        primary: [['glutes', 'Glúteos', 'Mueven y calientan la cadera en todo su rango.'], ['ql', 'Zona lumbar', 'Acompaña el círculo sin tensión.']],
        secondary: [['obliques', 'Oblicuos', 'Controlan el movimiento.'], ['adductors', 'Aductores', 'Se estiran en el lado contrario del círculo.']],
        why: WARM_WHY('Cadera y zona lumbar listas para la zancada.', 'Lumbar menos rígida en la posición de la bici.', 'Rotación de cadera más libre en cada brazada.') },
      gear: WARM_GEAR(['Pies un poco más abiertos que la cadera.', 'Manos en la cintura.'])
    },
    'WP-MOB-011': {
      title: 'Abrir la puerta (rodilla a 90°)', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {},
      keys: seqKeys([
        [0, W(PL, SL, SR)],
        [.9, W(PL, SL, [.12, .42, .4], { toeR: [.13, .33, .56], poleR: [0, 1, 1] }, { effort: .7 })],
        [1.3, W(PL, SL, [.12, .42, .4], { toeR: [.13, .33, .56], poleR: [0, 1, 1] }, { effort: .7 })],
        [2.3, W(PL, SL, [.45, .42, .1], { toeR: [.5, .36, .27], poleR: [1, 1, 0] }, { effort: .9 })],
        [2.7, W(PL, SL, [.45, .42, .1], { toeR: [.5, .36, .27], poleR: [1, 1, 0] }, { effort: .9 })],
        [3.5, W(PL, SL, SR)]]),
      views: {
        '3/4': { az: 60, el: 12, d: 4, txt: 'Sube la rodilla al frente hasta 90° y ábrela hacia el lado, como una puerta. Baja y repite.' },
        Frente: { az: 0, el: 8, d: 4, txt: '5 por lado. El tronco y la cadera de apoyo no giran.' },
        Arriba: { az: 10, el: 65, d: 3.6, txt: 'Desde arriba: la rodilla dibuja un cuarto de círculo de adelante hacia el lado.' } },
      muscles: {
        primary: [['glutes', 'Glúteos y rotadores de cadera', 'Abren la rodilla hacia afuera.'], ['adductors', 'Aductores', 'Se estiran al abrir la cadera.']],
        secondary: [['gmed', 'Glúteo medio de apoyo', 'Te sostiene en una pierna.'], ['abs', 'Abdomen', 'Mantiene el tronco quieto.']],
        why: WARM_WHY('Cadera móvil y estable para cambios de ritmo y terreno.', 'Rodilla alineada en el pedaleo.', 'Prepara la cadera para la patada de pecho.') },
      gear: WARM_GEAR(['Manos en la cintura o una mano en un poste para equilibrio.', 'Sube la rodilla solo hasta donde puedas sin inclinar el tronco.'])
    },
    'WP-MOB-012': {
      title: 'Giro de torso', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {},
      keys: seqKeys([0, 50, 50, -50, -50, 0].map((tw, i) => [[0, .9, 1.2, 2.6, 2.9, 3.8][i],
        stand([0, .735, .03], [-.15, .12, .03], [.15, .12, .03], { tr: 2, hd: -2, tw, effort: tw ? .8 : .4, arm: { sf: 0, sa: 88, ef: 90, ea: -40, pn: { x: 0, y: -1, z: 0 }, grip: .4 } })])),
      views: {
        Frente: { az: 0, el: 10, d: 4, txt: 'Codos a la altura de los hombros y manos frente al pecho. Gira el tronco a un lado y al otro.' },
        Arriba: { az: 0, el: 68, d: 3.6, txt: 'Gira desde la cintura: la cadera y los pies se quedan mirando al frente.' },
        '3/4': { az: 40, el: 12, d: 4, txt: '10 a cada lado, sin rebotes.' } },
      muscles: {
        primary: [['obliques', 'Oblicuos', 'Giran el tronco.']],
        secondary: [['erectors', 'Espalda media y baja', 'Mantienen la espalda derecha durante el giro.'], ['abs', 'Abdomen', 'Controla el final del giro.']],
        why: WARM_WHY('Rotación del tronco que acompaña el braceo.', 'Espalda menos rígida para mirar atrás y cambiar de posición.', 'Es la rotación de cada brazada y de la respiración.') },
      gear: WARM_GEAR(['Pies al ancho de los hombros y rodillas suaves.', 'Codos a la altura de los hombros.'])
    },
    'WP-MOB-013': {
      title: 'Abrir y cerrar brazos', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {},
      keys: seqKeys([
        [0, stand(P0, SL, SR, { tr: 2, hd: -2, effort: .4, arm: { sf: 90, sa: -25, ef: 90, ea: -25, pn: { x: 1, y: 0, z: 0 }, grip: .1 } })],
        [1.0, stand(P0, SL, SR, { tr: 0, hd: -2, effort: .8, arm: { sf: 90, sa: 100, ef: 90, ea: 100, pn: { x: 0, y: 0, z: 1 }, grip: .1 } })],
        [1.3, stand(P0, SL, SR, { tr: 0, hd: -2, effort: .8, arm: { sf: 90, sa: 100, ef: 90, ea: 100, pn: { x: 0, y: 0, z: 1 }, grip: .1 } })],
        [2.2, stand(P0, SL, SR, { tr: 2, hd: -2, effort: .4, arm: { sf: 90, sa: -25, ef: 90, ea: -25, pn: { x: 1, y: 0, z: 0 }, grip: .1 } })]]),
      views: {
        Frente: { az: 0, el: 8, d: 4, txt: 'Brazos estirados al frente a la altura del pecho. Ábrelos hacia los lados hasta sentir el pecho y ciérralos.' },
        Arriba: { az: 0, el: 70, d: 3.4, txt: 'Al abrir, junta las escápulas; al cerrar, los brazos se cruzan apenas.' },
        '3/4': { az: 40, el: 12, d: 4, txt: '10 repeticiones, sin subir los hombros hacia las orejas.' } },
      muscles: {
        primary: [['pecs', 'Pectoral', 'Se estira cuando abres los brazos.'], ['rhomb', 'Romboides', 'Juntan las escápulas al abrir.']],
        secondary: [['deltP', 'Deltoides posterior', 'Lleva el brazo hacia atrás.'], ['trap', 'Trapecio medio', 'Acompaña a las escápulas.']],
        why: WARM_WHY('Pecho abierto para respirar mejor.', 'Compensa la postura cerrada sobre la bici.', 'Hombros calientes antes de la brazada.') },
      gear: WARM_GEAR(['Pies al ancho de la cadera.', 'Brazos a la altura del pecho, palmas enfrentadas.'])
    },
    'WP-MOB-014': {
      title: 'Círculos de hombros', pin: { joint: 'ankL', at: [null, L.ank, 0] }, props: {}, linear: true,
      keys: armCircleKeys(),
      views: {
        Frente: { az: 0, el: 8, d: 4.2, txt: 'Brazos estirados a los lados a la altura de los hombros. Dibuja círculos con las manos.' },
        Lado: { az: 90, el: 8, d: 4.2, txt: '10 círculos hacia adelante y 10 hacia atrás, de pequeños a grandes.' },
        '3/4': { az: 40, el: 12, d: 4.2, txt: 'El movimiento sale del hombro; el cuello se queda relajado.' } },
      muscles: {
        primary: [['deltF', 'Deltoides', 'Sostiene y mueve los brazos.'], ['cuff', 'Manguito rotador', 'Calienta la articulación del hombro.']],
        secondary: [['trap', 'Trapecio', 'Estabiliza las escápulas.']],
        why: WARM_WHY('Braceo suelto y relajado.', 'Hombros menos tensos en el manubrio.', 'Hombros calientes para miles de brazadas.') },
      gear: WARM_GEAR(['Pies al ancho de la cadera.', 'Brazos estirados a los lados, palmas hacia el piso.'])
    },

    // ---------------------------------------------------------------- core de la sesión original de Diego
    'WP-CORE-001': {
      title: 'Canoa dinámica', pin: { joint: 'pelvis', at: [0, .14, 0], y: .11 }, props: { mat: true },
      keys: seqKeys([[0, HOL(-9)], [.9, HOL(9)], [1.8, HOL(-9)]]),
      views: {
        Lado: { az: 90, el: 8, d: 3.8, txt: 'Boca arriba: brazos estirados atrás de la cabeza y piernas estiradas, ambos despegados del piso. Mécete sin perder la forma de canoa.' },
        '3/4': { az: 40, el: 18, d: 3.8, txt: 'La espalda baja se queda pegada al piso. Más fácil: rodillas dobladas o brazos a los lados.' } },
      muscles: {
        primary: [['abs', 'Recto abdominal', 'Mantiene la forma de canoa.']],
        secondary: [['obliques', 'Oblicuos', 'Estabilizan el tronco.'], ['quads', 'Flexores de cadera', 'Sostienen las piernas en el aire.']],
        why: WARM_WHY('Tronco firme para no perder la postura al cansarte.', 'Base estable para transmitir fuerza al pedal.', 'Cuerpo alineado y sin hundir la cadera en el agua.') },
      gear: MAT_GEAR(['Acuéstate boca arriba sobre la colchoneta.', 'Antes de despegar brazos y piernas, pega la espalda baja al piso.'])
    },
    'WP-CORE-002': {
      title: 'Plancha manos/codos', pin: { joint: 'pelvis', at: [0, .3, 0] }, props: { mat: true },
      keys: seqKeys([[0, UD(0, 0)], [.9, UD(0, 1)], [1.8, UD(1, 1)], [2.4, UD(1, 1)], [3.3, UD(0, 1)], [4.2, UD(0, 0)], [4.8, UD(0, 0)],
        [5.7, UD(1, 0)], [6.6, UD(1, 1)], [7.2, UD(1, 1)], [8.1, UD(1, 0)], [9.0, UD(0, 0)]]),
      views: {
        Lado: { az: 90, el: 8, d: 3.9, txt: 'Desde la plancha en codos, sube a manos un brazo a la vez y luego baja otra vez a codos.' },
        '3/4': { az: 40, el: 16, d: 3.9, txt: 'Alterna el brazo que empieza. La cadera no se balancea de lado a lado.' },
        Frente: { az: 0, el: 12, d: 3.6, txt: 'Manos debajo de los hombros y codos debajo de los hombros.' } },
      muscles: {
        primary: [['abs', 'Abdomen', 'Mantiene el cuerpo en una sola línea.'], ['triceps', 'Tríceps', 'Estiran el codo para subir a manos.']],
        secondary: [['deltF', 'Hombros', 'Sostienen el peso del cuerpo.'], ['pecs', 'Pectoral', 'Ayuda a empujar el piso.'], ['obliques', 'Oblicuos', 'Evitan que la cadera gire.']],
        why: WARM_WHY('Tronco estable cuando los brazos se mueven.', 'Hombros y tronco firmes en posición de aero.', 'Hombros fuertes y cadera alta en el agua.') },
      gear: MAT_GEAR(['Apoya codos y antebrazos en la colchoneta y las puntas de los pies en el piso.', 'Más fácil: apoya las rodillas.'])
    },
    'WP-CORE-003': {
      title: 'Elevación de tronco boca abajo', pin: { joint: 'pelvis', at: [0, .13, 0] }, props: { mat: true },
      keys: seqKeys([[0, PRN()], [1.0, PRN(1)], [1.6, PRN(1)], [2.8, PRN()], [3.2, PRN()]]),
      views: {
        Lado: { az: 90, el: 6, d: 3.8, txt: 'Boca abajo: despega el pecho unos centímetros del piso y baja despacio.' },
        '3/4': { az: 40, el: 16, d: 3.8, txt: 'La mirada va al piso; no levantes la cabeza más que el pecho.' } },
      muscles: {
        primary: [['erectors', 'Espalda baja (erectores)', 'Levantan el pecho del piso.']],
        secondary: [['glutes', 'Glúteos', 'Fijan la cadera contra el piso.'], ['rhomb', 'Espalda alta', 'Mantiene los hombros atrás.']],
        why: WARM_WHY('Espalda que aguanta la postura en los kilómetros finales.', 'Espalda baja más resistente en rutas largas.', 'Ayuda a mantener el cuerpo horizontal.') },
      gear: MAT_GEAR(['Acuéstate boca abajo con los brazos a los lados.', 'Sube poco: lo importante es el control, no la altura.'])
    },
    'WP-CORE-004': {
      title: 'Doble crunch', pin: { joint: 'pelvis', at: [0, .14, 0], y: .1 }, props: { mat: true },
      keys: seqKeys([[0, DC()], [1.0, DC(1)], [1.4, DC(1)], [2.4, DC()], [2.8, DC()]]),
      views: {
        Lado: { az: 90, el: 8, d: 3.6, txt: 'Boca arriba con las rodillas dobladas. Lleva al mismo tiempo las rodillas al pecho y el pecho a las rodillas.' },
        '3/4': { az: 40, el: 18, d: 3.6, txt: 'Exhala al cerrar y baja en 2 tiempos sin que los pies toquen el piso.' } },
      muscles: {
        primary: [['abs', 'Recto abdominal', 'Acerca el pecho a la cadera.']],
        secondary: [['obliques', 'Oblicuos', 'Ayudan a cerrar.'], ['quads', 'Flexores de cadera', 'Llevan las rodillas al pecho.']],
        why: WARM_WHY('Abdomen fuerte para sostener la postura.', 'Tronco estable en las subidas.', 'Patada más eficiente desde el abdomen.') },
      gear: MAT_GEAR(['Acuéstate boca arriba sobre la colchoneta.', 'Si te molesta el cuello, apoya la cabeza y haz solo la parte de las piernas.'])
    }
  });

  // ================================================================ 90-90 de cadera (sentado, las rodillas cambian de lado)
  const S90 = (side, eff) => {
    const hands = { handL: [-.3, .07, -.32], handR: [.3, .07, -.32], poleArmL: [-.6, .2, -1], poleArmR: [.6, .2, -1], palmL: [0, -1, 0], palmR: [0, -1, 0] };
    let ik, tw = 0;
    if (side === 'L') { ik = { ankL: [.17, .08, .4], ankR: [.47, .08, -.28], poleL: [-.7, 0, .7], poleR: [.7, 0, .7], toeL: [.24, .05, .52], toeR: [.6, .05, -.34] }; tw = 14; }
    else if (side === 'R') { ik = { ankR: [-.17, .08, .4], ankL: [-.47, .08, -.28], poleR: [.7, 0, .7], poleL: [-.7, 0, .7], toeR: [-.24, .05, .52], toeL: [-.6, .05, -.34] }; tw = -14; }
    else ik = { ankL: [-.26, .08, .44], ankR: [.26, .08, .44], poleL: [-.2, 1, .3], poleR: [.2, 1, .3], toeL: [-.28, .03, .6], toeR: [.28, .03, .6] };
    return pz({ tr: -8, hd: 4, tw, effort: eff, arm: { sf: -30, sa: 20, ef: -30, ea: 20, pn: { x: 0, y: -1, z: 0 }, grip: .1 }, ik: Object.assign({ pel: [0, .15, -.02] }, ik, hands) });
  };
  Object.assign(EX, {
    'WP-MOB-004': {
      title: 'Movilidad 90-90 de cadera', pin: { joint: 'pelvis', at: [0, .15, 0] }, props: { mat: true },
      keys: seqKeys([[0, S90('L', .5)], [.9, S90('L', .5)], [1.7, S90('M', .3)], [2.5, S90('R', .5)], [3.4, S90('R', .5)], [4.2, S90('M', .3)], [5.0, S90('L', .5)]]),
      views: {
        Arriba: { az: 0, el: 70, d: 3.4, txt: 'Sentado, las dos rodillas dobladas a 90°: una pierna al frente y la otra al lado. Pasa las rodillas al otro lado sin mover los pies de su sitio.' },
        '3/4': { az: 40, el: 22, d: 3.6, txt: 'Espalda alta y manos atrás como apoyo. 5 cambios de lado, despacio.' },
        Frente: { az: 0, el: 14, d: 3.6, txt: 'El pecho mira hacia la rodilla de adelante en cada lado.' } },
      muscles: {
        primary: [['glutes', 'Glúteos y rotadores de cadera', 'Giran la cadera hacia adentro y hacia afuera.'], ['adductors', 'Aductores', 'Se estiran en cada cambio.']],
        secondary: [['gmed', 'Glúteo medio', 'Controla la rotación.'], ['erectors', 'Espalda baja', 'Mantiene el tronco alto.']],
        why: [['Running', 'Cadera con rango completo de rotación: menos tensión en rodillas y espalda baja.'], ['Ciclismo', 'Compensa horas de cadera flexionada sobre la bici.'], ['Natación', 'Cadera suelta para la patada y la rotación del cuerpo.']] },
      gear: MAT_GEAR(['Siéntate en la colchoneta con las rodillas dobladas.', 'Si te cuesta mantener la espalda derecha, apoya las manos atrás.'])
    }
  });


  // ================================================================ FUERZA SUAVE (glúteo y core sin compresión)
  const BRS = (up) => { const b = BR(up); if (up) { b.ik = Object.assign({}, b.ik, { pel: [0, .27, -.02] }); b.pitch = -101; b.hd = 30; } return b; };
  const CL = (open) => pz({ roll: 90, pitch: 0, tr: 4, hd: 4, lat: -13, effort: open ? 1 : .3,
    legL: { hf: 48, ha: 0, kf: -38, ka: 0 }, legR: { hf: 48, ha: open ? 30 : 3, kf: -38, ka: open ? -22 : 3 },
    armL: { sf: 168, sa: 4, ef: 168, ea: 4, pn: { x: -1, y: 0, z: 0 }, grip: 0 }, armR: { sf: 8, sa: 12, ef: 30, ea: -30, pn: { x: 1, y: 0, z: 0 }, grip: .2 } });
  const B9 = (inh) => pz({ pitch: -90, tr: inh ? 2.5 : 0, hd: 5, effort: inh ? .55 : .25, footNeutral: true,
    leg: { hf: 90, ha: 7, kf: 0, ka: 3 }, arm: { sf: 14, sa: 16, ef: 14, ea: 16, pn: { x: 0, y: -1, z: 0 }, grip: .1 } });
  const CC = (m) => Object.assign(BD(), { tr: m === 'gato' ? 16 : m === 'vaca' ? -14 : 0, hd: m === 'gato' ? 30 : m === 'vaca' ? -40 : -14, effort: m ? .7 : .3 });
  Object.assign(EX, {
    'WP-ACT-004': {
      title: 'Puente de glúteo corto', pin: { joint: 'pelvis', at: [0, .14, 0] }, props: { mat: true },
      keys: seqKeys([[0, BRS()], [1.2, BRS(1)], [3.2, BRS(1)], [4.6, BRS()], [5.0, BRS()]]),
      views: {
        Lado: { az: 90, el: 8, d: 3.6, txt: 'Boca arriba, pies apoyados. Sube la cadera solo un poco, sin arquear la espalda, y sostén 2″ apretando los glúteos.' },
        '3/4': { az: 40, el: 16, d: 3.6, txt: 'Rango corto y controlado. Si aparece hormigueo en la pierna, quédate abajo apretando los glúteos sin subir.' },
        Frente: { az: 0, el: 14, d: 3.4, txt: 'Rodillas alineadas con los pies, al ancho de la cadera.' } },
      muscles: {
        primary: [['glutes', 'Glúteo mayor', 'Sube y sostiene la cadera.']],
        secondary: [['hams', 'Isquiotibiales', 'Ayudan a extender la cadera.'], ['abs', 'Abdomen', 'Evita que la espalda se arquee.']],
        why: [['Running', 'Glúteos activos sin cargar la espalda baja.'], ['Ciclismo', 'Cadera estable en el pedaleo.'], ['Natación', 'Cadera firme para la patada.']] },
      gear: MAT_GEAR(['Acuéstate boca arriba con las rodillas dobladas y los pies apoyados.', 'Sin banda: el objetivo es control, no altura.'])
    },
    'WP-ACT-005': {
      title: 'Clamshell (almeja)', pin: { joint: 'pelvis', at: [0, .17, 0], y: .17 }, props: { mat: true }, noFitRoll: true,
      keys: seqKeys([[0, CL()], [1.1, CL(1)], [1.6, CL(1)], [2.8, CL()], [3.2, CL()]]),
      views: {
        Frente: { az: 0, el: 30, d: 3.2, txt: 'De lado, rodillas dobladas y pies juntos. Abre la rodilla de arriba como una almeja, sin girar la cadera hacia atrás.' },
        Arriba: { az: 0, el: 70, d: 3, txt: 'Los pies no se separan. Sube solo hasta donde la cadera se quede quieta.' },
        Atrás: { az: 180, el: 25, d: 3.2, txt: 'Espalda y cadera alineadas; sube en 1 tiempo y baja en 2.' } },
      muscles: {
        primary: [['gmed', 'Glúteo medio y rotadores de cadera', 'Abren la rodilla y estabilizan la cadera.']],
        secondary: [['glutes', 'Glúteo mayor', 'Acompaña la apertura.'], ['obliques', 'Oblicuos', 'Mantienen la cadera quieta.']],
        why: [['Running', 'Rodilla alineada y cadera estable en cada apoyo.'], ['Ciclismo', 'Rodillas que no se van hacia adentro.'], ['Natación', 'Cadera firme en la patada.']] },
      gear: MAT_GEAR(['Acuéstate de lado con la cabeza apoyada en el brazo de abajo.', 'Empieza sin banda; con el tiempo puedes ponerla encima de las rodillas.'])
    },
    'WP-MOB-015': {
      title: 'Respiración 90/90 con pies en la pared', pin: { joint: 'pelvis', at: [0, .14, 0], y: .1 }, props: { mat: true, wall: true },
      keys: seqKeys([[0, B9()], [2.6, B9(1)], [3.2, B9(1)], [6.2, B9()], [6.8, B9()]]),
      views: {
        Lado: { az: 90, el: 10, d: 3.6, txt: 'Boca arriba, caderas y rodillas a 90° y las plantas apoyadas en la pared. Inhala por la nariz 4″ y exhala lento 6″.' },
        '3/4': { az: 40, el: 20, d: 3.6, txt: 'Al exhalar, la espalda baja se acerca al piso sin empujar con fuerza. 5 respiraciones, 2 veces.' },
        Arriba: { az: 10, el: 65, d: 3.2, txt: 'Relaja hombros y cuello; brazos sueltos a los lados.' } },
      muscles: {
        primary: [['abs', 'Abdomen profundo y diafragma', 'Respiración lenta que acomoda la pelvis y relaja la espalda baja.']],
        secondary: [['erectors', 'Espalda baja', 'Se relaja al exhalar.']],
        why: [['Running', 'Arranca la sesión con la espalda baja relajada.'], ['Ciclismo', 'Compensa la postura sobre la bici.'], ['Natación', 'Mejor control de la respiración.']] },
      gear: MAT_GEAR(['Pon la colchoneta perpendicular a una pared.', 'Acuéstate y apoya las plantas en la pared con caderas y rodillas a 90°.'])
    },
    'WP-MOB-016': {
      title: 'Gato-camello', pin: { joint: 'pelvis', at: [0, .41, 0] }, props: { mat: true },
      keys: seqKeys([[0, CC()], [1.6, CC('gato')], [2.4, CC('gato')], [3.4, CC()], [5.0, CC('vaca')], [5.8, CC('vaca')], [6.8, CC()]]),
      views: {
        Lado: { az: 90, el: 8, d: 3.8, txt: 'En cuatro apoyos: redondea la espalda llevando la mirada al ombligo y luego húndela suave mirando al frente.' },
        '3/4': { az: 40, el: 18, d: 3.8, txt: 'Movimiento lento y sin dolor, acompañado de la respiración. 8 a 10 repeticiones.' } },
      muscles: {
        primary: [['erectors', 'Espalda baja y media', 'Se mueven vértebra a vértebra.']],
        secondary: [['abs', 'Abdomen', 'Redondea la espalda.']],
        why: [['Running', 'Espalda móvil antes y después de correr.'], ['Ciclismo', 'Alivia la rigidez de la postura en la bici.'], ['Natación', 'Columna suelta para la rotación.']] },
      gear: MAT_GEAR(['Manos debajo de los hombros y rodillas debajo de la cadera.', 'Si algo molesta, reduce el rango.'])
    }
  });

  // Movilidad y cierre del Mes 2. Los pies conservan los apoyos durante cada toma.
  const standingPin = { joint: 'ankL', at: [null, L.ank, 0] };
  const ankleRock = (right, progress) => {
    const side = right ? 1 : -1;
    const front = ft(side * .13, .21);
    const rear = ft(-side * .13, -.21);
    return W([side * .045, .72 - .035 * progress, .02 + .13 * progress],
      right ? rear : front, right ? front : rear);
  };
  const calfHold = (right, progress) => {
    const side = right ? 1 : -1;
    const front = ft(-side * .13, .29);
    const rear = ft(side * .13, -.25);
    return W([-side * .015, .68 - .018 * progress, .015 + .055 * progress],
      right ? front : rear, right ? rear : front, {}, { tr: 5 + 4 * progress, feetPlanted: 1 });
  };
  const armMobility = (sf, sa, ef, ea) => stand(P0, SL, SR, {
    tr: 0, hd: 0, arm: { sf, sa, ef, ea, pn: { x: 0, y: 0, z: 1 }, grip: .05 }
  });
  const armsW = armMobility(72, 75, 163, 14);
  const armsY = armMobility(150, 38, 149, 33);
  const armsRest = armMobility(7, 14, 14, 12);
  const chestOpen = armMobility(64, 108, 72, 103);
  const mobilityViews = (front, side, back) => ({
    '3/4': { az: 38, el: 10, d: 4, txt: front },
    Frente: { az: 0, el: 8, d: 4, txt: front },
    Lado: { az: 90, el: 8, d: 4, txt: side },
    Atrás: { az: 180, el: 10, d: 4, txt: back }
  });
  Object.assign(EX, {
    'WP-MOB-017': {
      title: 'Rodilla hacia delante con talón apoyado', pin: standingPin, props: {},
      keys: seqKeys([[0, ankleRock(false, 0)], [1.3, ankleRock(false, 1)], [2, ankleRock(false, 1)], [3.2, ankleRock(false, 0)]]),
      views: mobilityViews('En paso corto, adelanta la rodilla en la dirección de los dedos del pie.', 'Mantén el talón delantero apoyado al avanzar y volver.', 'Haz las repeticiones y después cambia de lado.'),
      muscles: { primary: [['calves', 'Sóleo', 'Se alarga cuando la rodilla avanza con el talón apoyado.']], secondary: [], why: [] },
      gear: NO_GEAR(['Usa un apoyo estable si necesitas equilibrio.'])
    },
    'WP-MOB-018': {
      title: 'Deslizamiento de brazos arriba', pin: standingPin, props: {},
      keys: seqKeys([[0, armsW], [1.4, armsY], [2.1, armsY], [3.5, armsW]]),
      views: mobilityViews('Desde una W con los brazos, dibuja una Y por encima de los hombros.', 'Sube dentro de un rango cómodo y mantén las costillas sobre la pelvis.', 'Baja con control y evita encoger los hombros.'),
      muscles: { primary: [['deltF', 'Deltoides anterior', 'Ayuda a elevar los brazos.']], secondary: [['trap', 'Trapecio', 'Acompaña el giro de las escápulas junto con el serrato anterior.']], why: [] },
      gear: NO_GEAR(['Pies al ancho de la cadera y manos relajadas.'])
    },
    'WP-MOB-019': {
      title: 'Estiramiento de pantorrilla de pie', pin: standingPin, props: {},
      keys: seqKeys([[0, calfHold(true, 0)], [1.7, calfHold(true, 1)], [5.7, calfHold(true, 1)], [7, calfHold(true, 0)]]),
      views: mobilityViews('Da un paso atrás y flexiona suavemente la rodilla delantera.', 'Deja el talón de atrás apoyado y la rodilla trasera casi extendida.', 'Sostén 30 segundos por lado sin rebotar.'),
      muscles: { primary: [['calves', 'Gastrocnemio', 'Se estira en la pierna de atrás.']], secondary: [], why: [] },
      gear: NO_GEAR(['Separa los pies también a lo ancho. Usa un apoyo estable si lo necesitas.'])
    },
    'WP-MOB-020': {
      title: 'Apertura de pecho de pie', pin: standingPin, props: {},
      keys: seqKeys([[0, armsRest], [1.6, chestOpen], [5.6, chestOpen], [7, armsRest]]),
      views: mobilityViews('Abre los brazos por debajo de los hombros, con los codos ligeramente flexionados.', 'Mantén las costillas relajadas y abre hasta sentir tensión suave.', 'Respira tranquilo y vuelve lentamente.'),
      muscles: { primary: [['pecs', 'Pectoral mayor', 'Se estira cuando abres los brazos.']], secondary: [], why: [] },
      gear: NO_GEAR(['Mantén los pies apoyados y evita empujar las manos hacia atrás.'])
    }
  });

  // ---------------------------------------------------------------- render
  function viewer(host) {
    if (!window.THREE) return null;
    const T = window.THREE;
    let renderer;
    try { renderer = new T.WebGLRenderer({ antialias: true }); } catch (e) { return null; }
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer.outputEncoding = T.sRGBEncoding;
    renderer.toneMapping = T.ACESFilmicToneMapping;
    renderer.toneMappingExposure = .82;
    renderer.shadowMap.enabled = true; renderer.shadowMap.type = T.PCFSoftShadowMap;
    host.appendChild(renderer.domElement);
    const scene = new T.Scene();
    const cam = new T.PerspectiveCamera(34, 1, .05, 260);
    const V3 = (a) => a.isVector3 ? a.clone() : new T.Vector3(a[0], a[1], a[2]);
    const rnd = (() => { let s = 7; return () => (s = s * 16807 % 2147483647) / 2147483647; })();
    const canvasTex = (w, h, draw) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h); const t = new T.CanvasTexture(c); t.encoding = T.sRGBEncoding; t.anisotropy = 4; return t; };
    const M = (c, r = .6, extra = {}) => new T.MeshStandardMaterial(Object.assign({ color: c, roughness: r, metalness: .02 }, extra));

    // ---- Parque (recreación estilizada de la zona del Humedal Córdoba, Suba): mañana, lago, juncos, árboles y cerros
    scene.background = canvasTex(4, 256, (g, w, h) => { const gr = g.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, '#5f9ccc'); gr.addColorStop(.55, '#bcd8e6'); gr.addColorStop(.78, '#f3e2c4'); gr.addColorStop(1, '#f6d7a8'); g.fillStyle = gr; g.fillRect(0, 0, w, h); });
    scene.fog = new T.Fog(0xcfe0e6, 30, 170);
    scene.add(new T.HemisphereLight(0xcfe6ff, 0x3d5a2a, .45));
    const sun = new T.DirectionalLight(0xfff0d2, 1.25); sun.position.set(4, 6.5, 3.5); sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4, near: .5, far: 25 }); sun.shadow.bias = -.0004; sun.shadow.radius = 3;
    scene.add(sun);
    const rimL = new T.DirectionalLight(0x9fe9e3, .45); rimL.position.set(-4, 3, -4); scene.add(rimL);

    const grassTex = canvasTex(256, 256, (g, w, h) => { g.fillStyle = '#4f7a35'; g.fillRect(0, 0, w, h); for (let i = 0; i < 2600; i++) { const v = rnd(); g.fillStyle = `rgba(${40 + v * 60 | 0},${90 + v * 70 | 0},${30 + v * 30 | 0},.55)`; g.fillRect(rnd() * w, rnd() * h, 1.5, 3 + rnd() * 4); } });
    grassTex.wrapS = grassTex.wrapT = T.RepeatWrapping; grassTex.repeat.set(40, 40);
    const ground = new T.Mesh(new T.PlaneGeometry(220, 220), M(0xffffff, 1, { map: grassTex })); ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; scene.add(ground);
    const pathTex = canvasTex(256, 64, (g, w, h) => { g.fillStyle = '#b8a27f'; g.fillRect(0, 0, w, h); for (let i = 0; i < 900; i++) { g.fillStyle = rnd() > .5 ? 'rgba(120,100,75,.35)' : 'rgba(230,215,185,.35)'; g.fillRect(rnd() * w, rnd() * h, 2, 2); } });
    pathTex.wrapS = pathTex.wrapT = T.RepeatWrapping; pathTex.repeat.set(30, 1);
    const path = new T.Mesh(new T.PlaneGeometry(60, 2.6), M(0xffffff, .95, { map: pathTex })); path.rotation.x = -Math.PI / 2; path.position.set(0, .006, .2); path.receiveShadow = true; scene.add(path);
    const lake = new T.Mesh(new T.CircleGeometry(1, 64), M(0x557f8c, .12, { metalness: .35 })); lake.rotation.x = -Math.PI / 2; lake.scale.set(16, 7, 1); lake.position.set(-2, .012, -13); scene.add(lake);
    const reedG = new T.ConeGeometry(.05, .7, 5), reedM = M(0x4f6b2c, .9);
    const reeds = new T.InstancedMesh(reedG, reedM, 260), dm = new T.Object3D();
    for (let i = 0; i < 260; i++) { const a = rnd() * Math.PI * 2, r = .92 + rnd() * .14; dm.position.set(-2 + Math.cos(a) * 16 * r, .3, -13 + Math.sin(a) * 7 * r); dm.scale.set(1, .6 + rnd() * .6, 1); dm.rotation.set((rnd() - .5) * .3, 0, (rnd() - .5) * .3); dm.updateMatrix(); reeds.setMatrixAt(i, dm.matrix); }
    scene.add(reeds);
    const trunkM = M(0x5a4634, .9), leafA = M(0x2f5a2a, .85), leafB = M(0x3f7134, .85), leafC = M(0x55803d, .85);
    const blob = new T.IcosahedronGeometry(1, 1);
    function tree(x, z, s) {
      const g = new T.Group(); g.position.set(x, 0, z); g.scale.setScalar(s);
      const tr = new T.Mesh(new T.CylinderGeometry(.12, .2, 2.4, 8), trunkM); tr.position.y = 1.2; tr.castShadow = true; g.add(tr);
      const n = 3 + (rnd() * 3 | 0);
      for (let i = 0; i < n; i++) { const b = new T.Mesh(blob, [leafA, leafB, leafC][i % 3]); b.position.set((rnd() - .5) * 1.4, 2.6 + rnd() * 1.4, (rnd() - .5) * 1.4); b.scale.setScalar(.8 + rnd() * .7); b.castShadow = true; g.add(b); }
      scene.add(g);
    }
    for (let i = 0; i < 46; i++) { const a = rnd() * Math.PI * 2, r = 7 + rnd() * 26, x = Math.cos(a) * r, z = Math.sin(a) * r; if (Math.abs(z - .2) < 2.2) continue; if (((x + 2) / 16) ** 2 + ((z + 13) / 7) ** 2 < 1.25) continue; tree(x, z, .8 + rnd() * .7); }
    const hillM = M(0x5d7f62, .95);
    for (let i = 0; i < 9; i++) { const h = new T.Mesh(new T.SphereGeometry(1, 24, 12), hillM); const a = -Math.PI * .85 + i * .2 + rnd() * .1; h.position.set(Math.cos(a) * 110, -6, Math.sin(a) * 110 - 10); h.scale.set(26 + rnd() * 18, 22 + rnd() * 14, 16); scene.add(h); }
    const bench = new T.Group(); bench.position.set(3.4, 0, -1.4); bench.rotation.y = -.5;
    const wood = M(0x7b5b3d, .8), iron = M(0x22282a, .5, { metalness: .6 });
    for (const [w, h, d, x, y, z, m] of [[1.6, .06, .42, 0, .45, 0, wood], [1.6, .4, .05, 0, .72, -.2, wood], [.06, .45, .4, -.7, .225, 0, iron], [.06, .45, .4, .7, .225, 0, iron]]) { const b = new T.Mesh(new T.BoxGeometry(w, h, d), m); b.position.set(x, y, z); b.castShadow = true; bench.add(b); }
    scene.add(bench);

    // ---- Wolfie (según referencias del banco: pelaje gris azulado, pecho y hocico blancos, cresta teal y negra, visera blanca, camiseta WOLFPACK)
    const fur = M(0x67768c, .88), furLt = M(0xdfe6ec, .88), furDk = M(0x48525f, .85), top = M(0x0b0d0e, .55), shorts = M(0x111416, .6);
    const black = M(0x0b0d0e, .3), white = M(0xf3f5f6, .45), teal = M(0x13BFB8, .45, { emissive: 0x087E81, emissiveIntensity: .25 });
    const amber = M(0xf3b21b, .2, { emissive: 0xd98a00, emissiveIntensity: .6 }), silver = M(0xd6dde1, .2, { metalness: .9 }), claw = M(0x2a2f33, .4);
    const bandM = M(0x13BFB8, .55, { emissive: 0x087E81, emissiveIntensity: .2 }), handleM = M(0x16191b, .6), propM = M(0x3d4a4c, .6, { metalness: .4 }), matM = M(0x0f3b3a, .95);
    const fig = new T.Group(); scene.add(fig);
    const Y = new T.Vector3(0, 1, 0);
    function seg(r1, r2, m, parent = fig) {
      const own = m.clone();
      const cyl = new T.Mesh(new T.CylinderGeometry(r2, r1, 1, 28, 1, true), own);
      const c1 = new T.Mesh(new T.SphereGeometry(r1, 24, 16), own), c2 = new T.Mesh(new T.SphereGeometry(r2, 24, 16), own);
      for (const o of [cyl, c1, c2]) { o.castShadow = true; parent.add(o); }
      return { set(a, b, sx = 1, sz = 1) {
        const A = V3(a), B = V3(b), d = B.clone().sub(A), len = Math.max(1e-4, d.length());
        cyl.position.copy(A).addScaledVector(d, .5); cyl.quaternion.setFromUnitVectors(Y, d.clone().normalize()); cyl.scale.set(sx, len, sz);
        c1.position.copy(A); c2.position.copy(B); c1.scale.set(sx, sx, sz); c2.scale.set(sx, sx, sz);
        c1.quaternion.copy(cyl.quaternion); c2.quaternion.copy(cyl.quaternion);
      }, mat: own };
    }
    const P = {
      torso: seg(.14, .17, top), pelvis: seg(.13, .13, shorts), shoulders: seg(.072, .072, fur), neck: seg(.068, .062, fur),
      thighL: seg(.09, .07, shorts), thighR: seg(.09, .07, shorts), shinL: seg(.07, .046, fur), shinR: seg(.07, .046, fur),
      uarmL: seg(.07, .055, fur), uarmR: seg(.07, .055, fur), farmL: seg(.058, .042, fur), farmR: seg(.058, .042, fur),
      tail1: seg(.05, .085, fur), tail2: seg(.085, .08, fur), tail3: seg(.08, .03, furLt)
    };
    const basis = (y, zHint) => { const yy = y.clone().normalize(); const xx = new T.Vector3().crossVectors(yy, zHint).normalize(); const zz = new T.Vector3().crossVectors(xx, yy).normalize(); return new T.Quaternion().setFromRotationMatrix(new T.Matrix4().makeBasis(xx, yy, zz)); };
    const mesh = (geo, mat, parent, pos, scl, rot) => { const m = new T.Mesh(geo, mat); m.position.set(...pos); if (scl) m.scale.set(...scl); if (rot) m.rotation.set(...rot); m.castShadow = true; parent.add(m); return m; };

    // Cabeza (+Y arriba, +Z al frente)
    const head = new T.Group(); head.scale.setScalar(1.3); fig.add(head);
    const S = (r, a = 24, b = 16) => new T.SphereGeometry(r, a, b);
    mesh(S(.13, 32, 24), fur, head, [0, 0, 0], [1, .95, 1.02]);
    mesh(S(.1), furLt, head, [0, -.065, .05], [1.2, .78, 1]);
    mesh(S(.07), furLt, head, [0, -.045, .135], [.82, .66, 1.45]);
    mesh(S(.026, 16, 12), black, head, [0, -.02, .232], [1.25, .9, 1]);
    mesh(S(.06), fur, head, [0, .005, .12], [.9, .55, 1.1]);
    for (const s of [-1, 1]) {
      mesh(S(.021, 16, 12), amber, head, [s * .054, .03, .11], [1.25, .85, .55]);
      mesh(S(.006, 8, 6), black, head, [s * .054, .03, .121]);
      mesh(S(.03, 12, 8), furDk, head, [s * .058, .058, .1], [1.5, .3, .6], [0, 0, -s * .3]);
      mesh(new T.ConeGeometry(.066, .2, 4), fur, head, [s * .085, .16, -.03], [1, 1, .55], [0, 0, -s * .32]);
      mesh(new T.ConeGeometry(.036, .13, 4), furLt, head, [s * .08, .15, -.004], [1, 1, .35], [0, 0, -s * .32]);
      for (let i = 0; i < 2; i++) mesh(new T.TorusGeometry(.014, .0035, 8, 16), silver, head, [s * .118, .13 + i * .035, -.03], null, [0, Math.PI / 2, 0]);
      for (let i = 0; i < 3; i++) mesh(new T.ConeGeometry(.03, .09, 5), furLt, head, [s * (.1 + i * .012), -.07 - i * .018, .02], null, [0, 0, s * (1.9 + i * .2)]);
    }
    // Visera blanca
    mesh(new T.TorusGeometry(.129, .011, 10, 48), white, head, [0, .065, 0], [1, 1, .9], [Math.PI / 2 - .12, 0, 0]);
    mesh(new T.CylinderGeometry(.12, .12, .01, 32, 1, false, -.95, 1.9), white, head, [0, .082, .055], [1, 1, 1.15], [-.18, 0, 0]);
    // Cresta teal y negra
    for (let i = 0; i < 9; i++) {
      const z = .1 - i * .028, y = .13 + Math.sin(i / 8 * Math.PI) * .035;
      mesh(new T.ConeGeometry(.026, .17 - Math.abs(i - 3) * .013, 6), i % 3 === 2 ? black : teal, head, [0, y + .05, z], [.5, 1, 1], [-.25 - i * .14, 0, 0]);
    }
    const ruff = new T.Group(); fig.add(ruff);
        mesh(S(.08), furLt, ruff, [0, .0, -.01], [1.2, 1, .62]); mesh(S(.05), furLt, ruff, [0, -.07, -.015], [1, 1, .5]);

    // Camiseta: estampado frontal y panel lateral de leopardo teal
    const shirtTex = canvasTex(512, 512, (g, w, h) => {
      g.clearRect(0, 0, w, h); g.textAlign = 'center';
      g.fillStyle = '#13BFB8'; g.font = '700 96px Oswald, Impact, sans-serif'; g.fillText('WOLFPACK', w / 2, 150);
      g.fillStyle = '#e7f1f0'; g.font = '600 40px "Barlow Condensed", sans-serif'; g.fillText('RUNNING SOCIAL CLUB', w / 2, 205);
      g.fillStyle = '#13BFB8'; g.font = '700 70px Oswald, Impact, sans-serif'; g.fillText('SOLO', w / 2, 300); g.font = '700 110px Oswald, Impact, sans-serif'; g.fillText('X', w / 2, 400); g.font = '700 70px Oswald, Impact, sans-serif'; g.fillText('HOY', w / 2, 470);
    });
    const leoTex = canvasTex(128, 256, (g, w, h) => { g.fillStyle = '#0d8f8a'; g.fillRect(0, 0, w, h); for (let i = 0; i < 46; i++) { const x = rnd() * w, y = rnd() * h, r = 5 + rnd() * 7; g.strokeStyle = '#06100f'; g.lineWidth = 3.5; g.beginPath(); g.arc(x, y, r, rnd() * 3, rnd() * 3 + 4); g.stroke(); g.fillStyle = '#16c7bf'; g.beginPath(); g.arc(x, y, r * .45, 0, 7); g.fill(); } });
    const print = new T.Mesh(new T.PlaneGeometry(.27, .27), M(0xffffff, .6, { map: shirtTex, transparent: true, polygonOffset: true, polygonOffsetFactor: -2 })); fig.add(print);
    const leo = [-1, 1].map(() => { const m = new T.Mesh(new T.PlaneGeometry(.13, .34), M(0xffffff, .7, { map: leoTex, polygonOffset: true, polygonOffsetFactor: -2 })); fig.add(m); return m; });

    // Manos con dedos (marco: +Y dedos, +Z palma, +X a lo ancho)
    function makeHand() {
      const g = new T.Group(); fig.add(g);
      mesh(S(.05), fur, g, [0, .04, 0], [.92, 1, .55]);
      mesh(S(.03, 12, 8), furLt, g, [0, .045, .02], [1.1, 1, .35]);
      const fingers = [];
      for (let i = 0; i < 4; i++) {
        const x = (i - 1.5) * .019, len = i === 1 || i === 2 ? 1 : .85;
        const b1 = new T.Group(); b1.position.set(x, .082, 0); g.add(b1);
        mesh(new T.CylinderGeometry(.0105, .0115, .036 * len, 10), fur, b1, [0, .018 * len, 0]);
        const b2 = new T.Group(); b2.position.set(0, .036 * len, 0); b1.add(b2);
        mesh(new T.CylinderGeometry(.009, .0105, .03 * len, 10), fur, b2, [0, .015 * len, 0]);
        mesh(S(.0095, 10, 8), fur, b2, [0, .03 * len, 0]);
        mesh(new T.ConeGeometry(.006, .018, 6), claw, b2, [0, .036 * len, .004], null, [.5, 0, 0]);
        fingers.push([b1, b2]);
      }
      const th = new T.Group(); g.add(th); const th2 = new T.Group(); th.add(th2);
      mesh(new T.CylinderGeometry(.012, .014, .04, 10), fur, th, [0, .02, 0]);
      th2.position.set(0, .04, 0); mesh(new T.CylinderGeometry(.01, .012, .032, 10), fur, th2, [0, .016, 0]); mesh(new T.ConeGeometry(.006, .016, 6), claw, th2, [0, .036, .004], null, [.5, 0, 0]);
      return { g, fingers, th, th2 };
    }
    const hands = { L: makeHand(), R: makeHand() };
    const watch = new T.Group(); fig.add(watch);
    mesh(new T.TorusGeometry(.047, .011, 8, 24), black, watch, [0, 0, 0], null, [Math.PI / 2, 0, 0]);
    mesh(new T.BoxGeometry(.04, .012, .045), black, watch, [0, 0, .05]);
    mesh(new T.BoxGeometry(.032, .004, .036), teal, watch, [0, .007, .05]);

    // Tenis de running blancos (marco: +Z punta, +Y arriba, origen en el tobillo)
    function makeShoe() {
      const g = new T.Group(); fig.add(g);
      mesh(new T.BoxGeometry(.11, .045, .3), white, g, [0, -.062, .055]);
      mesh(S(.056), white, g, [0, -.062, .2], [1, .42, .7]);
      mesh(S(.056), white, g, [0, -.062, -.09], [1, .45, .55]);
      mesh(new T.BoxGeometry(.112, .012, .31), M(0x23282b, .7), g, [0, -.088, .055]);
      mesh(new T.BoxGeometry(.113, .007, .22), teal, g, [0, -.047, .06]);
      mesh(S(.055), M(0xeef1f3, .55), g, [0, -.025, .07], [1, 1, 2.35]);
      mesh(S(.054), M(0xeef1f3, .55), g, [0, -.012, -.05], [1, 1.05, .9]);
      for (let i = 0; i < 4; i++) mesh(new T.BoxGeometry(.06, .006, .01), M(0xc9d1d6, .6), g, [0, .028 - i * .012, .06 + i * .03], null, [-.5, 0, 0]);
      mesh(new T.BoxGeometry(.012, .03, .07), black, g, [.057, -.03, .02]); mesh(new T.BoxGeometry(.012, .03, .07), black, g, [-.057, -.03, .02]);
      return g;
    }
    const shoes = { L: makeShoe(), R: makeShoe() };

    const extra = new T.Group(); scene.add(extra);
    let band = null, cords = [], handles = [], ex = null, glowSet = [], wallObj = null;
    // ---- Wolfie esculpido (modelo 3D generado en Artlist a partir de la hoja de personaje) con esqueleto hecho por código
    let rig = null, rigState = 'cargando';
    const setRigState = (st, msg) => { rigState = st; const el = document.getElementById('rigmsg'); if (el) { el.textContent = msg || ''; el.style.display = msg ? 'grid' : 'none'; } };
    const RJ = {"ankL": [-0.157, 0.12, 0.033], "kneeL": [-0.123, 0.42, 0.006], "hipL": [-0.095, 0.76, 0.034], "shL": [-0.244, 1.32, 0.004], "elbL": [-0.267, 1.04, -0.017], "handL": [-0.265, 0.82, 0.074], "toeL": [-0.157, 0.04, 0.2], "ankR": [0.156, 0.12, 0.033], "kneeR": [0.116, 0.42, 0.006], "hipR": [0.101, 0.76, 0.033], "shR": [0.248, 1.32, 0.005], "elbR": [0.269, 1.04, -0.017], "handR": [0.273, 0.82, 0.074], "toeR": [0.156, 0.04, 0.2], "pelvis": [0, 0.76, 0.034], "neck": [0.003, 1.45, 0.036], "head": [0.003, 1.66, 0.068], "tail": [0, 0.42, -0.42]};
    RJ.handEndL = [RJ.handL[0], RJ.handL[1] - .12, RJ.handL[2] + .02]; RJ.handEndR = [RJ.handR[0], RJ.handR[1] - .12, RJ.handR[2] + .02];
    RJ.headTop = [RJ.head[0], RJ.head[1] + .28, RJ.head[2]]; RJ.hipsLow = [0, RJ.pelvis[1] - .16, RJ.pelvis[2]];
    RJ.tailBase = [0, RJ.pelvis[1] - .12, RJ.pelvis[2] - .12];
    const BONES = [
      ['spine', 'pelvis', 'neck'], ['neck', 'neck', 'head'], ['head', 'head', 'headTop'], ['hips', 'pelvis', 'hipsLow'], ['tail', 'tailBase', 'tail'],
      ['thighL', 'hipL', 'kneeL'], ['shinL', 'kneeL', 'ankL'], ['footL', 'ankL', 'toeL'],
      ['thighR', 'hipR', 'kneeR'], ['shinR', 'kneeR', 'ankR'], ['footR', 'ankR', 'toeR'],
      ['uarmL', 'shL', 'elbL'], ['farmL', 'elbL', 'handL'], ['handL', 'handL', 'handEndL'],
      ['uarmR', 'shR', 'elbR'], ['farmR', 'elbR', 'handR'], ['handR', 'handR', 'handEndR']
    ];
    const GLOW_MAP = { thighL: ['thighL', 'shinL'], thighR: ['thighR', 'shinR'], pelvis: [], torso: [], uarmL: ['uarmL', 'farmL'], uarmR: ['uarmR', 'farmR'] };
    function segDist(p, a, b) {
      const ab = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], ap = [p[0] - a[0], p[1] - a[1], p[2] - a[2]];
      const t = Math.max(0, Math.min(1, (ap[0] * ab[0] + ap[1] * ab[1] + ap[2] * ab[2]) / (ab[0] ** 2 + ab[1] ** 2 + ab[2] ** 2)));
      return Math.hypot(ap[0] - ab[0] * t, ap[1] - ab[1] * t, ap[2] - ab[2] * t);
    }
    // ---- Wolfie con esqueleto profesional (Mixamo). Mixamo "Left" = lado +X = lado 'R' de este motor.
    const MX = { L: 'Right', R: 'Left' };
    function smoothNormals(geo) {
      const pos = geo.attributes.position, n = pos.count, acc = new Map(), keyOf = i => Math.round(pos.getX(i) * 2e4) + '_' + Math.round(pos.getY(i) * 2e4) + '_' + Math.round(pos.getZ(i) * 2e4);
      const a = new T.Vector3(), b = new T.Vector3(), c = new T.Vector3(), fn = new T.Vector3(), keys = new Array(n);
      for (let i = 0; i < n; i++) keys[i] = keyOf(i);
      for (let i = 0; i + 2 < n; i += 3) {
        a.fromBufferAttribute(pos, i); b.fromBufferAttribute(pos, i + 1); c.fromBufferAttribute(pos, i + 2);
        fn.subVectors(c, b).cross(a.clone().sub(b));
        for (let k = 0; k < 3; k++) { const key = keys[i + k]; const v = acc.get(key) || new T.Vector3(); v.add(fn); acc.set(key, v); }
      }
      const nrm = new Float32Array(n * 3);
      for (let i = 0; i < n; i++) { const v = acc.get(keys[i]).clone().normalize(); nrm[i * 3] = v.x; nrm[i * 3 + 1] = v.y; nrm[i * 3 + 2] = v.z; }
      geo.setAttribute('normal', new T.BufferAttribute(nrm, 3));
    }
    function buildRig(root, tex, nrm) {
      let mesh = null; root.updateMatrixWorld(true); root.traverse(o => { if (o.isSkinnedMesh && !mesh) mesh = o; });
      if (!mesh) return null;
      const B = {}; mesh.skeleton.bones.forEach(b => B[b.name.replace(/^mixamorig:?/, '')] = b);
      for (const k of ['Hips', 'Spine', 'Spine1', 'Spine2', 'Neck', 'Head', 'LeftArm', 'LeftForeArm', 'LeftHand', 'RightArm', 'RightForeArm', 'RightHand', 'LeftUpLeg', 'LeftLeg', 'LeftFoot', 'LeftToeBase', 'RightUpLeg', 'RightLeg', 'RightFoot', 'RightToeBase']) if (!B[k]) return null;
      mesh.skeleton.pose(); root.updateMatrixWorld(true);
      const W = k => B[k].getWorldPosition(new T.Vector3()).toArray(), restQ = {};
      const restL = {}; for (const k in B) { restQ[k] = B[k].getWorldQuaternion(new T.Quaternion()); restL[k] = B[k].quaternion.clone(); }
      // Puntos de reposo del motor, tomados del esqueleto real
      Object.assign(RJ, { pelvis: W('Hips'), neck: W('Neck'), head: W('Head') });
      RJ.headTop = [RJ.head[0], RJ.head[1] + .26, RJ.head[2]];
      for (const s of ['L', 'R']) {
        const m = MX[s];
        Object.assign(RJ, { ['hip' + s]: W(m + 'UpLeg'), ['knee' + s]: W(m + 'Leg'), ['ank' + s]: W(m + 'Foot'), ['toe' + s]: W(m + 'ToeBase'),
          ['sh' + s]: W(m + 'Arm'), ['elb' + s]: W(m + 'ForeArm'), ['hand' + s]: W(m + 'Hand') });
        const hd = V3(RJ['hand' + s]).sub(V3(RJ['elb' + s])).normalize();
        RJ['handEnd' + s] = V3(RJ['hand' + s]).addScaledVector(hd, .1).toArray();
      }
      RJ.hipsLow = [0, RJ.pelvis[1] - .16, RJ.pelvis[2]]; RJ.tailBase = [0, RJ.pelvis[1] - .12, RJ.pelvis[2] - .12]; RJ.tail = [0, RJ.pelvis[1] - .4, RJ.pelvis[2] - .45];
      computeBLEN();
      // Superficie lisa, textura y relieve
      const geo = mesh.geometry; smoothNormals(geo);
      const n = geo.attributes.position.count;
      const glowAttr = new T.Float32BufferAttribute(new Float32Array(n), 1); geo.setAttribute('glow', glowAttr);
      // Coordenadas "de referencia" para las regiones musculares (brazos abajo, como el mapa original)
      const pos = geo.attributes.position, armV = new Uint8Array(n), mpos = new Float32Array(n * 3), samp = [];
      const sIdx = geo.attributes.skinIndex, sWt = geo.attributes.skinWeight, boneNames = mesh.skeleton.bones.map(bn => bn.name);
      const fingerV = i => { let bi = 0, bw = -1; for (let k = 0; k < 4; k++) if (sWt.array[i * 4 + k] > bw) { bw = sWt.array[i * 4 + k]; bi = sIdx.array[i * 4 + k]; } return /Hand(Thumb|Index)/.test(boneNames[bi]); };
      const shX = Math.abs(RJ.shR[0]), armLen = Math.abs(RJ.handR[0]) - shX, shY = RJ.shR[1];
      const ymap = y => { const P = [[0, 0], [RJ.ankR[1], .12], [RJ.kneeR[1], .42], [RJ.hipR[1], .76], [shY, 1.32], [RJ.head[1], 1.66], [3, 3.2]]; for (let i = 1; i < P.length; i++) if (y <= P[i][0]) { const [a, b] = [P[i - 1], P[i]]; return b[1] + 0 * a[1] + (y - b[0]) * (b[1] - a[1]) / (b[0] - a[0]); } return y; };
      for (let i = 0; i < n; i++) {
        const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i), ax = Math.abs(x);
        const isArm = ax > shX + .03 && y > shY - .2 && y < shY + .18, isTail = z < RJ.pelvis[2] - .13 && ax < .13 && y < RJ.pelvis[1] + .02;
        armV[i] = isArm ? 1 : 0;
        if (!isTail && i % 23 === 0 && !fingerV(i)) samp.push(i);   // los dedos no levantan el cuerpo
        if (isTail) { mpos[i * 3] = 9; mpos[i * 3 + 1] = -9; mpos[i * 3 + 2] = 0; continue; }
        if (isArm) { const d = Math.min(armLen + .15, ax - shX); mpos[i * 3] = .25 - (y - (shY - .01)) * .9; mpos[i * 3 + 1] = 1.32 - d; mpos[i * 3 + 2] = z; }
        else { mpos[i * 3] = ax; mpos[i * 3 + 1] = ymap(y); mpos[i * 3 + 2] = z - (RJ.pelvis[2] - .034); }
      }
      const baseMat = new T.MeshStandardMaterial({ map: tex, normalMap: nrm || null, roughness: .88, metalness: .02, side: T.DoubleSide });
      for (const mp of [tex, nrm]) if (mp) { mp.anisotropy = renderer.capabilities.getMaxAnisotropy(); mp.needsUpdate = true; }
      if (nrm) baseMat.normalScale.set(1, 1);
      const mat = baseMat.clone(); mat.skinning = true;
      const glowU = { value: 0 };
      mat.onBeforeCompile = sh => {
        sh.uniforms.uGlow = glowU;
        sh.vertexShader = 'attribute float glow;\nvarying float vGlow;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvGlow = glow;');
        sh.fragmentShader = 'uniform float uGlow;\nvarying float vGlow;\n' + sh.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance += vec3(0.04, 0.62, 0.58) * vGlow * uGlow;');
      };
      root.traverse(o => { if (o.isMesh) { o.material = o === mesh ? mat : baseMat; o.castShadow = true; o.receiveShadow = true; o.frustumCulled = false; } });
      scene.add(root);
      return { samp, root, mesh, B, restQ, restL, glowAttr, glowU, n, armV, mpos, baseMat, mat };
    }
    function rigGlow(e) { muscleGlow(e); }
    // ---- Músculos sobre el propio modelo (posición en reposo: mira a +Z, |x| = distancia al centro)
    // Cada región: [|x| min, |x| max], [y min, y max], cara ('f' frente, 'b' espalda, '' ambas), brazo (true/false/null)
    const MUSCLE = {
      quads: [[.03, .21], [.47, .74], 'f', false], hams: [[.03, .21], [.47, .72], 'b', false], glutes: [[0, .2], [.66, .88], 'b', false],
      adductors: [[0, .075], [.5, .7], '', false], calves: [[.06, .23], [.16, .42], 'b', false],
      lats: [[.08, .22], [.98, 1.3], 'b', false], rhomb: [[0, .11], [1.14, 1.36], 'b', false], trap: [[0, .15], [1.3, 1.46], 'b', false],
      deltP: [[.17, .34], [1.2, 1.42], 'b', null], deltF: [[.17, .34], [1.2, 1.42], 'f', null], cuff: [[.08, .19], [1.18, 1.34], 'b', false],
      biceps: [[.15, .4], [1.04, 1.3], 'f', true], triceps: [[.15, .4], [1.04, 1.3], 'b', true], forearm: [[.15, .4], [.72, 1.05], '', true],
      erectors: [[0, .075], [.84, 1.16], 'b', false], ql: [[.04, .12], [.8, .96], 'b', false], abs: [[0, .09], [.82, 1.22], 'f', false],
      obliques: [[.09, .2], [.82, 1.14], '', false], gmed: [[.13, .23], [.74, .9], '', false], pecs: [[.02, .18], [1.18, 1.34], 'f', false]
    };
    const soft = (v, a, b, f) => Math.min(1, Math.max(0, (v - a) / f + 1)) * Math.min(1, Math.max(0, (b - v) / f + 1));
    function muscleGlow(e) {
      if (!rig || !e.muscles) return;
      const lv = {}; e.muscles.primary.forEach(m => lv[m[0]] = 1); e.muscles.secondary.forEach(m => lv[m[0]] = Math.max(lv[m[0]] || 0, .42));
      const pos = rig.mesh.geometry.attributes.position, a = rig.glowAttr.array;
      for (let i = 0; i < rig.n; i++) {
        const x = rig.mpos[i * 3], y = rig.mpos[i * 3 + 1], z = rig.mpos[i * 3 + 2], arm = rig.armV[i] === 1;
        let g = 0;
        for (const k in lv) {
          const r = MUSCLE[k]; if (!r) continue;
          if (r[3] === true && !arm) continue; if (r[3] === false && arm) continue;
          const zc = arm ? -.005 : .03;
          if (r[2] === 'f' && z < zc - .015) continue; if (r[2] === 'b' && z > zc + .015) continue;
          g = Math.max(g, lv[k] * soft(x, r[0][0], r[0][1], .025) * soft(y, r[1][0], r[1][1], .03));
        }
        a[i] = g;
      }
      rig.glowAttr.needsUpdate = true;
    }

    // ---- Cinta plana (banda elástica real, no un tubo)
    function ribbon(points, width, closed) {
      const curve = new T.CatmullRomCurve3(points.map(V3), closed, 'centripetal');
      const N = 220, P = curve.getSpacedPoints(N), pos = [], idx = [];
      const cx = points.reduce((s, p) => s + p[0], 0) / points.length, cz = points.reduce((s, p) => s + p[2], 0) / points.length;
      for (let i = 0; i <= N; i++) {
        const p = P[i % P.length], t = curve.getTangentAt(Math.min(1, i / N)).normalize();
        let n = p.y < .05 ? new T.Vector3(0, 1, 0) : new T.Vector3(p.x - cx, 0, p.z - cz).normalize();
        let s = new T.Vector3().crossVectors(t, n); if (s.lengthSq() < 1e-6) s.set(1, 0, 0); s.normalize().multiplyScalar(width / 2);
        pos.push(p.x + s.x, p.y + s.y, p.z + s.z, p.x - s.x, p.y - s.y, p.z - s.z);
        if (i < N) { const k = i * 2; idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2); }
      }
      const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
      return g;
    }
    function ribbonUp(points, width, up) {   // cinta plana con el ancho orientado hacia 'up'
      const curve = new T.CatmullRomCurve3(points.map(V3), false, 'centripetal'), N = 60, P = curve.getSpacedPoints(N), pos = [], idx = [];
      for (let i = 0; i <= N; i++) { const t = curve.getTangentAt(i / N), sv = up.clone().sub(t.clone().multiplyScalar(up.dot(t))).normalize().multiplyScalar(width / 2), p = P[i];
        pos.push(p.x + sv.x, p.y + sv.y, p.z + sv.z, p.x - sv.x, p.y - sv.y, p.z - sv.z); if (i < N) { const k = i * 2; idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2); } }
      const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
    }
    function ringGeo(c, a1, a2, nrm, r1, r2, width) {   // anillo elástico alrededor de un par de piernas
      const N = 64, pos = [], idx = [];
      for (let i = 0; i <= N; i++) { const a = i / N * Math.PI * 2, p = c.clone().addScaledVector(a1, Math.cos(a) * r1).addScaledVector(a2, Math.sin(a) * r2);
        pos.push(...p.clone().addScaledVector(nrm, width / 2).toArray(), ...p.clone().addScaledVector(nrm, -width / 2).toArray()); if (i < N) { const k = i * 2; idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2); } }
      const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
    }
    const bandFlat = new T.MeshStandardMaterial({ color: 0x13BFB8, roughness: .55, side: T.DoubleSide, emissive: 0x087E81, emissiveIntensity: .15 });

    // ---- Renders fijos: mapa muscular sobre Wolfie y fotos de producto
    let mini = null;
    function miniRenderer() {
      if (mini) return mini;
      const r = new T.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true, alpha: true });
      r.outputEncoding = T.sRGBEncoding; r.toneMapping = T.ACESFilmicToneMapping; r.toneMappingExposure = .8;
      const sc = new T.Scene(); sc.add(new T.HemisphereLight(0xe8f4ff, 0x1a2224, .45));
      const k = new T.DirectionalLight(0xffffff, .95); k.position.set(1.5, 3, 4); sc.add(k);
      const k2 = new T.DirectionalLight(0xffffff, .7); k2.position.set(-1.5, 2.5, -4); sc.add(k2);
      const rim = new T.DirectionalLight(0x13BFB8, .6); rim.position.set(0, 2, -3); sc.add(rim);
      mini = { r, sc, cam: new T.PerspectiveCamera(26, 1, .05, 50) };
      return mini;
    }
    function shot(objs, w, h, camPos, look) {
      const m = miniRenderer(); m.r.setSize(w, h, false); m.r.setPixelRatio(2);
      objs.forEach(o => m.sc.add(o)); m.cam.aspect = w / h; m.cam.updateProjectionMatrix(); m.cam.position.set(...camPos); m.cam.lookAt(...look);
      m.r.setClearColor(0x0b1213, 1); m.r.render(m.sc, m.cam);
      const url = m.r.domElement.toDataURL('image/png'); objs.forEach(o => m.sc.remove(o)); return url;
    }
    function mapShots(e) {
      if (!rig) return null;
      muscleGlow(e);
      const NEU = { tr: 0, hd: 0, effort: .2, leg: { hf: 0, ha: 4, kf: 0, ka: 4 }, arm: { sf: 4, sa: 16, ef: 6, ea: 12, pn: { x: 1, y: 0, z: 0 }, grip: .3 } };
      const pin = { joint: 'ankL', at: [0, L.ank, 0] };
      rigSolve(place(NEU, pin), pin, NEU);
      const pr = rig.root.parent, gv = rig.glowU.value, col = rig.mat.color.getHex(), rp = rig.root.position.clone();
      rig.glowU.value = 1.15; rig.mat.color.setScalar(.62); rig.root.position.x -= rig.B.Hips.getWorldPosition(new T.Vector3()).x;
      const f = shot([rig.root], 280, 470, [0, 1.0, 4.4], [0, .92, 0]), b = shot([rig.root], 280, 470, [0, 1.0, -4.4], [0, .92, 0]);
      pr.add(rig.root); rig.root.position.copy(rp); rig.glowU.value = gv; rig.mat.color.setHex(col);
      return { front: f, back: b };
    }
    function gearShot(g) {
      const objs = [];
      if (g.svg === 'loop') {
        g.sizes.forEach((s, i) => {
          const L = .62, H = .22, pts = []; for (let k = 0; k < 28; k++) { const t = k / 28 * Math.PI * 2; pts.push([Math.cos(t) * L / 2, .02, Math.sin(t) * H / 2]); }
          const mesh = new T.Mesh(ribbon(pts, [.013, .021, .032][i] * 1.6, true), new T.MeshStandardMaterial({ color: new T.Color(s[3]).convertSRGBToLinear(), roughness: .6, side: T.DoubleSide }));
          mesh.position.set((i - 1) * .12, i * .012, (i - 1) * .27); mesh.rotation.y = -.12; objs.push(mesh);
        });
        const floor = new T.Mesh(new T.PlaneGeometry(4, 4), new T.MeshStandardMaterial({ color: 0x050909, roughness: 1 })); floor.rotation.x = -Math.PI / 2; objs.push(floor);
        return shot(objs, 420, 300, [0, 1.3, 1.2], [0, 0, .02]);
      }
      if (g.svg === 'none') return null;
      if (g.svg === 'mini') {
        g.sizes.forEach((s, i) => {
          const pts = []; for (let k = 0; k < 24; k++) { const t = k / 24 * Math.PI * 2; pts.push([Math.cos(t) * .16, .02, Math.sin(t) * .1]); }
          const mesh = new T.Mesh(ribbon(pts, .05, true), new T.MeshStandardMaterial({ color: new T.Color(s[3]).convertSRGBToLinear(), roughness: .6, side: T.DoubleSide }));
          mesh.position.set((i - 1) * .38, i * .005, 0); objs.push(mesh);
        });
        const floor = new T.Mesh(new T.PlaneGeometry(4, 4), new T.MeshStandardMaterial({ color: 0x050909, roughness: 1 })); floor.rotation.x = -Math.PI / 2; objs.push(floor);
        return shot(objs, 420, 240, [0, 1.0, .9], [0, 0, 0]);
      }
      if (g.svg === 'cords') {
        const hm = new T.MeshStandardMaterial({ color: 0x151819, roughness: .7 });
        const ring = new T.Mesh(new T.TorusGeometry(.06, .016, 12, 32), new T.MeshStandardMaterial({ color: 0x3c4c4c, roughness: .6 })); ring.position.set(-.55, .1, 0); objs.push(ring);
        g.sizes.forEach((s, i) => {
          const y = .28 - i * .17, col = new T.MeshStandardMaterial({ color: new T.Color(s[3]).convertSRGBToLinear(), roughness: .5 });
          const curve = new T.CatmullRomCurve3([V3([-.5, .1, 0]), V3([-.1, y + .02, .02]), V3([.42, y, 0])]);
          objs.push(new T.Mesh(new T.TubeGeometry(curve, 60, .016, 12), col));
          const h = new T.Mesh(new T.CylinderGeometry(.03, .03, .13, 20), hm); h.position.set(.48, y, 0); h.rotation.z = Math.PI / 2; objs.push(h);
        });
        return shot(objs, 420, 300, [-.02, .14, 1.95], [-.02, .12, 0]);
      }
      const mat = new T.Mesh(new T.BoxGeometry(1.2, .03, .45), new T.MeshStandardMaterial({ color: 0x0f3b3a, roughness: .9 }));
      mat.rotation.y = .4; objs.push(mat);
      return shot(objs, 420, 240, [0, .7, 1.4], [0, 0, 0]);
    }
    const shotCache = {};
    function extrasFor(e) {
      const key = e.title;
      if (!shotCache[key]) shotCache[key] = { gear: gearShot(e.gear) };
      if (!shotCache[key].map && rig && rig.texReady) shotCache[key].map = mapShots(e);
      if (rig) muscleGlow(e);
      return shotCache[key];
    }
    // Ubica el modelo: direcciones del motor de poses, largos del modelo, y apoyo en el piso.
    const BLEN = {}; function computeBLEN() { BONES.forEach(b => BLEN[b[0]] = Math.hypot(...[0, 1, 2].map(i => RJ[b[2]][i] - RJ[b[1]][i]))); }
    computeBLEN();
    const arr = o => [o[0], o[1], o[2]];
    function ik2(root, target, a, b, pole) {
      const R0 = root.clone(), d = V3(target).sub(R0), dn = d.clone().normalize(), Lt = Math.min(d.length(), a + b - 1e-4);
      const cosA = Math.max(-1, Math.min(1, (a * a + Lt * Lt - b * b) / (2 * a * Lt))), sinA = Math.sqrt(1 - cosA * cosA);
      const P = V3(pole), perp = P.clone().sub(dn.clone().multiplyScalar(P.dot(dn))).normalize();
      return R0.addScaledVector(dn, a * cosA).addScaledVector(perp, a * sinA);
    }
    // Orienta los huesos de Mixamo: tronco con las rotaciones del motor; brazos y piernas con plano de flexión y palma.
    const _qa = new T.Quaternion();
    function frameQ(d0, s0, d1, s1) {
      const vv = a => a.isVector3 ? a.clone() : V3(a);
      const m = (d, s) => { const x = vv(d).normalize(), z = new T.Vector3().crossVectors(x, vv(s)).normalize(), y = new T.Vector3().crossVectors(z, x); return new T.Matrix4().makeBasis(x, y, z); };
      const A = m(d0, s0), Bm = m(d1, s1); return new T.Quaternion().setFromRotationMatrix(Bm.multiply(A.clone().transpose()));
    }
    function setWorldQ(b, qw) { b.parent.getWorldQuaternion(_qa); b.quaternion.copy(_qa.invert().multiply(qw)); b.updateMatrixWorld(true); }
    const restDir = (a, b) => V3(RJ[b]).sub(V3(RJ[a])).normalize();
    function applyMix(J, q, p, pose) {
      const { B, restQ } = rig, wq = (dq, k) => dq.clone().multiply(restQ[k]);
      for (const k in B) B[k].quaternion.copy(rig.restL[k]);
      B.Hips.position.copy(B.Hips.parent.worldToLocal(J.pelvis.clone()));
      setWorldQ(B.Hips, wq(q.hips, 'Hips'));
      setWorldQ(B.Spine, wq(q.hips.clone().slerp(q.spine, .45), 'Spine'));
      setWorldQ(B.Spine1, wq(q.hips.clone().slerp(q.spine, .8), 'Spine1'));
      setWorldQ(B.Spine2, wq(q.spine, 'Spine2'));
      for (const k of ['LeftShoulder', 'RightShoulder']) if (B[k]) setWorldQ(B[k], wq(q.spine, k));
      setWorldQ(B.Neck, wq(q.spine.clone().slerp(q.neck, .6), 'Neck'));
      setWorldQ(B.Head, wq(q.head, 'Head'));
      for (const s of ['L', 'R']) {
        const m = MX[s], sg = s === 'R' ? 1 : -1;
        // Pierna
        const hip = B[m + 'UpLeg'].getWorldPosition(new T.Vector3()), ank = J['ank' + s].clone();
        const knee = ik2(hip, ank.toArray(), BLEN['thigh' + s], BLEN['shin' + s], J['knee' + s].clone().sub(hip.clone().add(ank).multiplyScalar(.5)).toArray());
        const dT = knee.clone().sub(hip).normalize(), dS = ank.clone().sub(knee).normalize();
        const toe = J['toe' + s].clone(), fwd = toe.clone().sub(ank); fwd.sub(dT.clone().multiplyScalar(fwd.dot(dT)));
        const nFall = new T.Vector3().crossVectors(dT, fwd.clone().negate()).normalize(), nBend = new T.Vector3().crossVectors(dT, dS);
        const wB = Math.min(1, Math.max(0, (nBend.length() - .06) / .25)), nL = nFall.clone().lerp(nBend.normalize(), wB).normalize();
        const nR = new T.Vector3().crossVectors(restDir('hip' + s, 'knee' + s), new T.Vector3(0, 0, -1)).normalize();
        setWorldQ(B[m + 'UpLeg'], wq(frameQ(restDir('hip' + s, 'knee' + s), nR, dT, nL), m + 'UpLeg'));
        setWorldQ(B[m + 'Leg'], wq(frameQ(restDir('knee' + s, 'ank' + s), nR, dS, nL), m + 'Leg'));
        // Pie: siempre dentro del rango real del tobillo; plano si está apoyado, relajado si está en el aire
        const ankA = B[m + 'Foot'].getWorldPosition(new T.Vector3()), IKs = pose && pose.ik, explicit = !!(IKs && IKs['toe' + s]);
        const fwdK = new T.Vector3().crossVectors(dS, nL).normalize(), r0 = Math.atan2(restDir('ank' + s, 'toe' + s).dot(new T.Vector3(0, 0, 1)), restDir('ank' + s, 'toe' + s).dot(restDir('knee' + s, 'ank' + s)));
        let dF = toe.clone().sub(ankA).normalize();
        const onGround = ankA.y < RJ.ankL[1] + .06, upright = dS.y < -.75;
        if (!explicit && onGround && upright) { const h = Math.max(-.95, Math.min(.95, (RJ.toeL[1] - ankA.y) / BLEN['foot' + s])); const hz = new T.Vector3(fwdK.x, 0, fwdK.z).normalize(); dF = hz.multiplyScalar(Math.sqrt(1 - h * h)).add(new T.Vector3(0, h, 0)); }
        let th = Math.atan2(dF.dot(fwdK), dF.dot(dS));
        if (pose && pose.footNeutral) th = r0 + .15;   // planta apoyada en una pared
        else if (!explicit && !(onGround && upright)) th = Math.abs(dS.y) < .6 ? r0 - .75 : r0 - .3;
        th = Math.min(r0 + .5, Math.max(Math.max(.05, r0 - .85), th));
        dF = dS.clone().multiplyScalar(Math.cos(th)).addScaledVector(fwdK, Math.sin(th)).normalize();
        setWorldQ(B[m + 'Foot'], wq(frameQ(restDir('ank' + s, 'toe' + s), nR, dF, nL), m + 'Foot'));
        const tb = B[m + 'ToeBase'];
        if (pose && pose.feetPlanted) {
          // En reposo la suela del modelo está plana y los dedos no están flexionados.
          setWorldQ(B[m + 'Foot'], restQ[m + 'Foot'].clone());
          if (tb) setWorldQ(tb, restQ[m + 'ToeBase'].clone());
        } else if (tb && dF.y < -.25 && tb.getWorldPosition(new T.Vector3()).y < .1) {   // talón arriba: los dedos se doblan y quedan planos en el piso
          const dors = new T.Vector3(0, 1, 0).applyQuaternion(frameQ(restDir('ank' + s, 'toe' + s), nR, dF, nL));   // empeine del pie
          const hz = new T.Vector3(dors.x, 0, dors.z), rT = restDir('ank' + s, 'toe' + s); rT.y = 0;   // los dedos se doblan hacia el empeine
          if (hz.lengthSq() > 1e-4 && rT.lengthSq() > 1e-4) setWorldQ(tb, wq(frameQ(rT.normalize(), nR, hz.normalize(), nL), m + 'ToeBase'));
        }
        // Brazo
        const sh = B[m + 'Arm'].getWorldPosition(new T.Vector3()), hand = J['hand' + s].clone();
        const elb = ik2(sh, hand.toArray(), BLEN['uarm' + s], BLEN['farm' + s], J['elb' + s].clone().sub(sh.clone().add(hand).multiplyScalar(.5)).toArray());
        const dU = elb.clone().sub(sh).normalize(), dA = hand.clone().sub(elb).normalize();
        const onFloor = hand.y < .17 && !!(pose && pose.ik && pose.ik['hand' + s]);
        const ikPalm = pose && pose.ik && pose.ik['palm' + s];
        const palm = onFloor ? new T.Vector3(0, -1, 0) : ikPalm ? V3(arr(ikPalm)).normalize() : V3(p['palm' + s]).sub(V3(p['hand' + s])), pal = d => { const v = palm.clone().sub(d.clone().multiplyScalar(palm.dot(d))); return v.lengthSq() < 1e-6 ? new T.Vector3(0, -1, 0) : v.normalize(); };
        const rU = restDir('sh' + s, 'elb' + s), rA = restDir('elb' + s, 'hand' + s), palmR = new T.Vector3(0, -1, 0), flexR = new T.Vector3(0, 0, 1);
        const nArmR = new T.Vector3().crossVectors(rU, flexR).normalize(), nB = new T.Vector3().crossVectors(dU, dA), wA = Math.min(1, Math.max(0, (nB.length() - .08) / .3));
        const qStraightU = frameQ(rU, palmR, dU, pal(dU)), qBentU = frameQ(rU, nArmR, dU, nB.lengthSq() > 1e-8 ? nB.normalize() : nArmR);
        setWorldQ(B[m + 'Arm'], wq(qStraightU.clone().slerp(qBentU, wA), m + 'Arm'));
        const qStraightA = frameQ(rA, palmR, dA, pal(dA)), qBentA = frameQ(rA, nArmR, dA, nB.lengthSq() > 1e-8 ? nB : nArmR);
        setWorldQ(B[m + 'ForeArm'], wq(qStraightA.clone().slerp(qBentA, wA * .6), m + 'ForeArm'));
        if (onFloor) {   // mano apoyada: palma plana en el piso y dedos hacia adelante (muñeca extendida, como en la realidad)
          let hd = new T.Vector3(dA.x, 0, dA.z); const bf = V3(J.neck).sub(V3(J.pelvis)); bf.y = 0;
          if (hd.length() < .45) hd = bf.lengthSq() > 1e-6 ? bf : new T.Vector3(0, 0, 1);
          setWorldQ(B[m + 'Hand'], wq(frameQ(rA, palmR, hd.normalize(), new T.Vector3(0, -1, 0)), m + 'Hand'));
        } else {         // mano libre: sigue al antebrazo con un giro limitado
          const qh = frameQ(rA, palmR, dA, pal(dA)), qa = B[m + 'ForeArm'].getWorldQuaternion(new T.Quaternion()).multiply(restQ[m + 'ForeArm'].clone().invert());
          const rel = qa.clone().invert().multiply(qh), ang = 2 * Math.acos(Math.min(1, Math.abs(rel.w)));
          setWorldQ(B[m + 'Hand'], wq(ang > 1.2 ? qa.clone().slerp(qh, 1.2 / ang) : qh, m + 'Hand'));
        }
        // Dedos: cierre según el agarre
        const am = (pose && (pose['arm' + s] || pose.arm)) || {}, g = am.grip ?? .4;
        const ax = new T.Vector3(0, 0, 1).applyQuaternion(B[m + 'Hand'].getWorldQuaternion(new T.Quaternion()).multiply(restQ[m + 'Hand'].clone().invert()));
        for (const [f, k] of [['Index', 1.2], ['Thumb', .35]]) for (let j = 1; j <= 3; j++) {
          const bn = B[m + 'Hand' + f + j]; if (!bn) continue;
          const axL = ax.clone().applyQuaternion(bn.parent.getWorldQuaternion(new T.Quaternion()).invert());
          bn.quaternion.copy(new T.Quaternion().setFromAxisAngle(axL.normalize(), -sg * g * k)).multiply(rig.restL[m + 'Hand' + f + j]); bn.updateMatrixWorld(true);
        }
      }
      // La cara nunca entra en el piso: si el hocico baja demasiado, se extiende el cuello
      for (let it = 0; it < 10; it++) {
        const hq = B.Head.getWorldQuaternion(new T.Quaternion()).multiply(restQ.Head.clone().invert());
        const f = new T.Vector3(0, 0, 1).applyQuaternion(hq), u = new T.Vector3(0, 1, 0).applyQuaternion(hq);
        const snout = B.Head.getWorldPosition(new T.Vector3()).addScaledVector(f, .2).addScaledVector(u, -.03), chin = B.Head.getWorldPosition(new T.Vector3()).addScaledVector(f, .08).addScaledVector(u, -.09);
        if (Math.min(snout.y, chin.y) > .07) break;
        const ax = new T.Vector3().crossVectors(f, new T.Vector3(0, 1, 0)); if (ax.lengthSq() < 1e-6) break; ax.normalize();
        for (const k of ['Neck', 'Head']) setWorldQ(B[k], new T.Quaternion().setFromAxisAngle(ax, .05).multiply(B[k].getWorldQuaternion(new T.Quaternion())));
      }
      floorLift();
      // Posiciones reales de las articulaciones (para cámara, bandas y agarres)
      const P = k => B[k].getWorldPosition(new T.Vector3());
      J.pelvis = P('Hips'); J.neck = P('Neck'); J.head = P('Head');
      for (const s of ['L', 'R']) {
        const m = MX[s];
        J['hip' + s] = P(m + 'UpLeg'); J['knee' + s] = P(m + 'Leg'); J['ank' + s] = P(m + 'Foot'); J['toe' + s] = P(m + 'ToeBase');
        J['sh' + s] = P(m + 'Arm'); J['elb' + s] = P(m + 'ForeArm'); J['hand' + s] = P(m + 'Hand');
        J['handEnd' + s] = J['hand' + s].clone().addScaledVector(J['hand' + s].clone().sub(J['elb' + s]).normalize(), .1);
        J['palm' + s] = J['hand' + s].clone().add(new T.Vector3(0, -.1, 0).applyQuaternion(B[m + 'Hand'].getWorldQuaternion(new T.Quaternion()).multiply(restQ[m + 'Hand'].clone().invert())));
      }
    }
    // Ninguna parte del cuerpo queda por debajo del piso: se mide la piel real y, si algo se hunde, sube todo el cuerpo
    const _fv = new T.Vector3();
    function floorLift() {
      const { B, mesh, samp } = rig, pos = mesh.geometry.attributes.position; let mn = 1e9;
      rig.root.updateMatrixWorld(true);
      let mi = -1; for (const i of samp) { _fv.fromBufferAttribute(pos, i); mesh.boneTransform(i, _fv); _fv.applyMatrix4(mesh.matrixWorld); if (_fv.y < mn) { mn = _fv.y; mi = i; } }
      { const si = mesh.geometry.attributes.skinIndex, sw = mesh.geometry.attributes.skinWeight; let bi = 0, bw = -1; for (let k = 0; k < 4; k++) if (sw.array[mi * 4 + k] > bw) { bw = sw.array[mi * 4 + k]; bi = si.array[mi * 4 + k]; } rig.lowBone = mesh.skeleton.bones[bi].name.replace(/^mixamorig:?/, ''); window.__lowBone = rig.lowBone; }
      rig.lastLift = Math.max(0, -mn); window.__lift = rig.lastLift;
      if (mn < -.002) { const hp = B.Hips.getWorldPosition(new T.Vector3()); hp.y -= mn; B.Hips.position.copy(B.Hips.parent.worldToLocal(hp)); rig.root.updateMatrixWorld(true); }
    }
    function mocapPose(clip, tt) {
      if (!rig.act || rig.act.getClip() !== clip) { rig.mixer.stopAllAction(); rig.act = rig.mixer.clipAction(clip); rig.act.play(); }
      rig.act.time = ((tt % clip.duration) + clip.duration) % clip.duration; rig.mixer.update(0); rig.root.updateMatrixWorld(true); floorLift();
      const { B, restQ } = rig, P = k => B[k].getWorldPosition(new T.Vector3()).toArray(), J = { pelvis: P('Hips'), neck: P('Neck'), head: P('Head') };
      J.headTop = [J.head[0], J.head[1] + .25, J.head[2]]; J.face = J.head;
      for (const s of ['L', 'R']) {
        const m = MX[s];
        Object.assign(J, { ['hip' + s]: P(m + 'UpLeg'), ['knee' + s]: P(m + 'Leg'), ['ank' + s]: P(m + 'Foot'), ['toe' + s]: P(m + 'ToeBase'), ['sh' + s]: P(m + 'Arm'), ['elb' + s]: P(m + 'ForeArm'), ['hand' + s]: P(m + 'Hand') });
        const dq = B[m + 'Hand'].getWorldQuaternion(new T.Quaternion()).multiply(restQ[m + 'Hand'].clone().invert());
        J['palm' + s] = V3(J['hand' + s]).add(new T.Vector3(0, -.1, 0).applyQuaternion(dq)).toArray();
        J['handEnd' + s] = V3(J['hand' + s]).add(V3(J['hand' + s]).sub(V3(J['elb' + s])).normalize().multiplyScalar(.1)).toArray();
      }
      return J;
    }
    function rigSolve(p, pin, pose) {
      let r = rigSolve1(p, pin, pose), IK = pose && pose.ik;
      for (let it = 0; it < 3 && IK && IK.pel && rig.lastLift > .004 && ['ankL', 'ankR', 'handL', 'handR'].some(k => IK[k] && IK[k][1] < .22); it++) {
        const ik = Object.assign({}, IK), lb = rig.lowBone || '', d = rig.lastLift * 1.05;
        const side = /^(Left|Right)(Foot|ToeBase|Leg)/.test(lb) ? (lb.startsWith('Left') ? 'R' : 'L') : null;
        if (side && ik['ank' + side] && /Foot|ToeBase/.test(lb)) {   // un pie atraviesa el piso: se sube solo ese pie hasta que apoye
          const a = arr(ik['ank' + side]); a[1] += d; ik['ank' + side] = a;
          if (ik['toe' + side]) { const tt = arr(ik['toe' + side]); tt[1] += d * .4; ik['toe' + side] = tt; }
        } else { const pel = arr(ik.pel); pel[1] += d; ik.pel = pel; }   // otra parte: sube la cadera y deja los apoyos donde están
        IK = ik; r = rigSolve1(p, pin, Object.assign({}, pose, { ik }));
      }
      return r;
    }
    function rigSolve1(p, pin, pose) {
      const IK = pose && pose.ik;
      const dir = (a, b) => V3(p[b]).sub(V3(p[a])).normalize();
      const pelE = V3(mid(p.hipL, p.hipR));
      const q = {}, J = {};
      const arc = (name, d) => { q[name] = new T.Quaternion().setFromUnitVectors(V3(RJ[BONES.find(b => b[0] === name)[2]]).sub(V3(RJ[BONES.find(b => b[0] === name)[1]])).normalize(), d); return q[name]; };
      const spineD = V3(p.neck).sub(pelE).normalize();
      arc('spine', spineD); arc('neck', dir('neck', 'head'));
      if (pose && pose.tw) { q.spine = new T.Quaternion().setFromAxisAngle(spineD, pose.tw * R).multiply(q.spine); q.neck = new T.Quaternion().setFromAxisAngle(dir('neck', 'head'), pose.tw * R).multiply(q.neck); }
      q.head = q.neck.clone();
      const qTh = new T.Quaternion().setFromUnitVectors(new T.Vector3(0, -1, 0), dir('hipL', 'kneeL').add(dir('hipR', 'kneeR')).normalize());
      const G = new T.Quaternion().setFromAxisAngle(new T.Vector3(0, 0, 1), ((pose && pose.roll) || 0) * R).multiply(new T.Quaternion().setFromAxisAngle(new T.Vector3(1, 0, 0), ((pose && pose.pitch) || 0) * R));
      const loc = G.clone().invert().multiply(q.spine), half = G.clone().multiply(new T.Quaternion().slerp(loc, .5));
      q.hips = IK || (pose && (pose.pitch || pose.roll)) ? half : half.clone().slerp(qTh, .3); q.tail = q.hips.clone();
      J.pelvis = IK ? V3(arr(IK.pel)).add(V3(RJ.pelvis).sub(V3(mid(RJ.hipL, RJ.hipR))).applyQuaternion(q.hips)) : new T.Vector3(...RJ.pelvis);   // IK.pel = centro de las caderas
      J.neck = J.pelvis.clone().add(V3(RJ.neck).sub(V3(RJ.pelvis)).applyQuaternion(q.spine));
      J.head = J.neck.clone().addScaledVector(dir('neck', 'head'), BLEN.neck);
      J.headTop = J.head.clone().add(V3(RJ.headTop).sub(V3(RJ.head)).applyQuaternion(q.head));
      J.hipsLow = J.pelvis.clone().add(V3(RJ.hipsLow).sub(V3(RJ.pelvis)).applyQuaternion(q.hips));
      J.tailBase = J.pelvis.clone().add(V3(RJ.tailBase).sub(V3(RJ.pelvis)).applyQuaternion(q.hips));
      J.tail = J.tailBase.clone().add(V3(RJ.tail).sub(V3(RJ.tailBase)).applyQuaternion(q.tail));
      for (const s of ['L', 'R']) {
        J['hip' + s] = J.pelvis.clone().add(V3(RJ['hip' + s]).sub(V3(RJ.pelvis)).applyQuaternion(q.hips));
        if (IK && IK['ank' + s]) {
          const tg = arr(IK['ank' + s]), sd = s === 'L' ? -1 : 1;
          J['knee' + s] = ik2(J['hip' + s], tg, BLEN['thigh' + s], BLEN['shin' + s], IK['pole' + s] ? arr(IK['pole' + s]) : [sd * .15, 0, 1]);
          const sh = V3(tg).sub(J['knee' + s]).normalize(); arc('thigh' + s, J['knee' + s].clone().sub(J['hip' + s]).normalize()); arc('shin' + s, sh);
          J['ank' + s] = J['knee' + s].clone().addScaledVector(sh, BLEN['shin' + s]);
          const ft = IK['toe' + s] ? V3(arr(IK['toe' + s])).sub(J['ank' + s]).normalize() : new T.Vector3(sd * Math.sin(.14), -.08 / .185, Math.cos(.14) * .167 / .185).normalize();
          arc('foot' + s, ft); J['toe' + s] = J['ank' + s].clone().addScaledVector(ft, BLEN['foot' + s]);
        } else {
        J['knee' + s] = J['hip' + s].clone().addScaledVector(dir('hip' + s, 'knee' + s), BLEN['thigh' + s]); arc('thigh' + s, dir('hip' + s, 'knee' + s));
        J['ank' + s] = J['knee' + s].clone().addScaledVector(dir('knee' + s, 'ank' + s), BLEN['shin' + s]); arc('shin' + s, dir('knee' + s, 'ank' + s));
        const fd = dir('ank' + s, 'toe' + s); arc('foot' + s, fd); J['toe' + s] = J['ank' + s].clone().addScaledVector(fd, BLEN['foot' + s]);
        }
        J['sh' + s] = J.neck.clone().add(V3(RJ['sh' + s]).sub(V3(RJ.neck)).applyQuaternion(q.spine));
        let fdir;
        if (IK && IK['hand' + s]) {
          const tg = arr(IK['hand' + s]);
          J['elb' + s] = ik2(J['sh' + s], tg, BLEN['uarm' + s], BLEN['farm' + s], IK['poleArm' + s] ? arr(IK['poleArm' + s]) : [(s === 'L' ? -1 : 1) * .6, 0, -.4]);
          arc('uarm' + s, J['elb' + s].clone().sub(J['sh' + s]).normalize());
          fdir = V3(tg).sub(J['elb' + s]).normalize(); arc('farm' + s, fdir); J['hand' + s] = J['elb' + s].clone().addScaledVector(fdir, BLEN['farm' + s]);
        } else {
          J['elb' + s] = J['sh' + s].clone().addScaledVector(dir('sh' + s, 'elb' + s), BLEN['uarm' + s]); arc('uarm' + s, dir('sh' + s, 'elb' + s));
          fdir = dir('elb' + s, 'hand' + s); arc('farm' + s, fdir); J['hand' + s] = J['elb' + s].clone().addScaledVector(fdir, BLEN['farm' + s]);
        }
        arc('hand' + s, fdir); J['handEnd' + s] = J['hand' + s].clone().addScaledVector(fdir, BLEN['hand' + s]);
        J['palm' + s] = J['hand' + s].clone().add(V3(p['palm' + s]).sub(V3(p['hand' + s])));
      }
      if (!IK) {
        const pinJ = pin.joint, ground = pin.y ?? (pinJ.startsWith('ank') ? RJ.ankL[1] : .09);
        const off = new T.Vector3((pin.at[0] ?? p[pinJ][0]) - J[pinJ].x, ground - J[pinJ].y, (pin.at[2] ?? p[pinJ][2]) - J[pinJ].z);
        for (const k in J) J[k].add(off);
      }
      applyMix(J, q, p, pose);
      const out = {}; for (const k in J) out[k] = J[k].toArray(); out.face = p.face; return out;
    }
    if (!(window.THREE && T.FBXLoader)) setTimeout(() => setRigState('error', 'No cargó el lector de modelos 3D. Se muestra la versión simple.'), 0);
    if (window.THREE && T.FBXLoader) {
      const fail = why => { rig = null; fig.visible = true; setRigState('error', 'No se pudo cargar el modelo 3D de Wolfie (' + why + '). Se muestra la versión simple.'); };
      const buf64 = str => { const bin = atob(str), buf = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) buf[i] = bin.charCodeAt(i); return buf.buffer; };
      const parse = () => {
        try {
          const root = new T.FBXLoader().parse(buf64(window.WOLFIE_FBX_B64), '');
          let pend = window.WOLFIE_NRM ? 2 : 1; const texDone = () => { if (--pend) return; if (rig) rig.texReady = true; for (const k in shotCache) delete shotCache[k].map; if (rig && typeof onRig === 'function') onRig(); };
          const tl = new T.TextureLoader(), tex = tl.load(window.WOLFIE_TEX, texDone); tex.encoding = T.sRGBEncoding;
          const nrm = window.WOLFIE_NRM ? tl.load(window.WOLFIE_NRM, texDone) : null;
          rig = buildRig(root, tex, nrm);
          if (rig) { rig.mixer = new T.AnimationMixer(rig.root); rig.clips = {}; for (const k in (window.WOLFIE_CLIPS || {})) { try { const c = new T.FBXLoader().parse(buf64(window.WOLFIE_CLIPS[k]), '').animations[0]; if (c) rig.clips[k] = c; } catch (e) {} } }
          if (!rig) { setRigState('error', 'No se pudo armar el modelo 3D de Wolfie. Se muestra la versión simple.'); fig.visible = true; return; }
          setRigState('ok', ''); fig.visible = false;
          if (ex) { rigGlow(ex); fitRoll(ex); } if (typeof onRig === 'function') onRig();
        } catch (e) { fail(e.message || 'error'); }
      };
      fig.visible = false; setRigState('cargando', 'Cargando a Wolfie 3D…');
      if (window.WOLFIE_FBX_B64) setTimeout(parse, 30); else fail('falta el archivo del modelo');
    }
    let onRig = null;
    // En la plancha, ajusta la inclinación para que codo y pies apoyen con las proporciones del modelo.
    function fitRoll(e) {
      if (!rig || !e.keys[0].p.roll || e.noFitRoll) return;
      for (const k of e.keys) {
        if (k.p._roll0 === undefined) k.p._roll0 = k.p.roll;
        let best = null;
        for (let r = 55; r <= 95; r += .2) { const pp = place({ ...k.p, roll: r }, e.pin); const J = rigSolve(pp, e.pin, { ...k.p, roll: r }); const err = Math.abs(Math.min(J.ankL[1], J.ankR[1]) - .07); if (!best || err < best[1]) best = [r, err]; }
        k.p.roll = best[0];
      }
    }

    function setup(e) {
      ex = e; extra.clear(); band = null; cords = []; handles = [];
      for (const k in P) { P[k].mat.emissive.setHex(0x000000); P[k].mat.emissiveIntensity = 0; }
      glowSet = (e.glow || []).filter(k => P[k]).map(k => P[k].mat); for (const m of glowSet) m.emissive.setHex(0x13BFB8);
      rigGlow(e); fitRoll(e);
      if (e.props.wall) { wallObj = new T.Mesh(new T.BoxGeometry(1.6, 1.3, .08), new T.MeshStandardMaterial({ color: 0xd9d2c3, roughness: .95 })); wallObj.receiveShadow = true; extra.add(wallObj); } else wallObj = null;
      if (e.props.mat) { const m = new T.Mesh(new T.BoxGeometry(2.1, .02, .75), matM); m.position.set(.35, .01, 0); m.receiveShadow = true; m.castShadow = true; extra.add(m); }
      if (e.props.pallof) {
        const A = e.props.pallof, post = new T.Mesh(new T.CylinderGeometry(.07, .09, 2.2, 24), propM); post.position.set(A[0] + .08, 1.1, A[2]); post.castShadow = true; extra.add(post);
        const strap = new T.Mesh(new T.TorusGeometry(.095, .02, 10, 24), handleM); strap.rotation.x = Math.PI / 2; strap.position.set(A[0] + .08, A[1], A[2]); extra.add(strap);
      }
      if (e.props.cords) {
        const ay = (e.props.cords.y || 1.28), post = new T.Mesh(new T.CylinderGeometry(.07, .09, Math.max(2.6, ay + .5), 24), propM); post.position.set(0, Math.max(2.6, ay + .5) / 2, 1.85); post.castShadow = true; extra.add(post);
        const strap = new T.Mesh(new T.TorusGeometry(.095, .02, 10, 24), handleM); strap.rotation.x = Math.PI / 2; strap.position.set(0, ay, 1.85); extra.add(strap);
        for (let i = 0; i < 2; i++) { const h = new T.Mesh(new T.CylinderGeometry(.02, .02, .12, 16), handleM); h.castShadow = true; extra.add(h); handles.push(h); }
      }
    }
    function tube(points, r) {
      const curve = new T.CatmullRomCurve3(points.map(V3), false, 'catmullrom', .35);
      const m = new T.Mesh(new T.TubeGeometry(curve, 140, r, 10, false), bandM); m.castShadow = true; return m;
    }

    let az = 38, el = 10, dist = 3.9, zoom = 1, tgt = [0, .9, 0], goal = null;
    function aim() {
      const a = az * R, e = el * R, fit = dist * zoom / Math.min(1, cam.aspect * 1.15);
      cam.position.set(tgt[0] + fit * Math.sin(a) * Math.cos(e), Math.max(.15, tgt[1] + fit * Math.sin(e)), tgt[2] + fit * Math.cos(a) * Math.cos(e));
      cam.lookAt(...tgt);
    }
    const mid = (a, b) => a.map((x, i) => (x + b[i]) / 2);
    function center(pts) {
      const ks = Object.values(pts).concat([add(pts.head, [0, .32, 0])]);
      const lo = [0, 1, 2].map(i => Math.min(...ks.map(p => p[i]))), hi = [0, 1, 2].map(i => Math.max(...ks.map(p => p[i])));
      return [(lo[0] + hi[0]) / 2, Math.max(.35, (lo[1] + hi[1]) / 2), (lo[2] + hi[2]) / 2];
    }
    function view(name, pts) {
      const vw = ex.views[name], base = center(pts);
      const t2 = vw.focus === 'grip' ? mid(pts.handL, pts.handR) : vw.focus === 'knees' ? mid(pts.kneeL, pts.kneeR) : vw.focus ? pts[vw.focus] : base;
      goal = { az: vw.az, el: vw.el, dist: vw.d || 3.9, tgt: t2 };
    }

    function poseHand(h, wrist, elbow, palmPt, grip, side) {
      const y = V3(wrist).sub(V3(elbow)), z = V3(palmPt).sub(V3(wrist));
      h.g.position.set(...wrist); h.g.quaternion.copy(basis(y, z));
      const c = grip * 1.35;
      for (const [b1, b2] of h.fingers) { b1.rotation.x = c * .9; b2.rotation.x = c * 1.1; }
      h.th.position.set(-side * .036, .035, .012); h.th.rotation.set(.4 + grip * .5, 0, side * (.8 - grip * .5)); h.th2.rotation.x = grip * .7;
      return V3(wrist).addScaledVector(y.normalize(), .085).addScaledVector(z.normalize(), .03).toArray();
    }

    function draw(t) {
      const { pose, effort } = poseAt(ex, t);
      let p = place(pose, ex.pin);
      const rep = Math.floor(t / ex.keys[ex.keys.length - 1].t) + 1;
      const grip = {};
      if (rig) {
        const clip = ex.mocap && rig.clips && rig.clips[ex.mocap];
        if (clip) p = mocapPose(clip, t * (ex.mocapSpeed || 1)); else { if (rig.act) { rig.mixer.stopAllAction(); rig.act = null; } p = rigSolve(p, ex.pin, pose); }
        for (const s of ['L', 'R']) { const fd = V3(p['hand' + s]).sub(V3(p['elb' + s])).normalize(), pd = V3(p['palm' + s]).sub(V3(p['hand' + s])).normalize(); grip[s] = V3(p['hand' + s]).addScaledVector(fd, .07).addScaledVector(pd, .035).toArray(); }
        rig.glowU.value = .25 + .5 * effort;
      } else {
      const pel = mid(p.hipL, p.hipR);
      P.pelvis.set(p.hipL, p.hipR, 1, .95);
      P.torso.set(pel, p.neck, 1.2, .74);
      P.shoulders.set(p.shL, p.shR); P.neck.set(p.neck, add(p.neck, mul(V3(p.head).sub(V3(p.neck)).normalize().toArray(), .1)));
      for (const s of ['L', 'R']) {
        P['thigh' + s].set(p['hip' + s], p['knee' + s]); P['shin' + s].set(p['knee' + s], p['ank' + s]);
        P['uarm' + s].set(p['sh' + s], p['elb' + s]); P['farm' + s].set(p['elb' + s], p['hand' + s]);
        const am = pose['arm' + s] || pose.arm;
        grip[s] = poseHand(hands[s], p['hand' + s], p['elb' + s], p['palm' + s], am.grip ?? .5, s === 'L' ? -1 : 1);
        const f = V3(p['toe' + s]).sub(V3(p['ank' + s])), u = V3(p['knee' + s]).sub(V3(p['ank' + s]));
        const fq = new T.Matrix4(); const zz = f.clone().normalize(), xx = new T.Vector3().crossVectors(u, zz).normalize(), yy = new T.Vector3().crossVectors(zz, xx).normalize();
        shoes[s].position.set(...p['ank' + s]); shoes[s].quaternion.setFromRotationMatrix(fq.makeBasis(xx, yy, zz));
      }
      // Reloj en la muñeca derecha del modelo (izquierda de Wolfie, como en la referencia)
      const wy = V3(p.handR).sub(V3(p.elbR)).normalize();
      watch.position.copy(V3(p.handR).addScaledVector(wy, -.025)); watch.quaternion.copy(basis(wy, V3(p.palmR).sub(V3(p.handR)).multiplyScalar(-1)));
      // Cabeza y torso
      const hd = V3(p.head), nk = V3(p.neck), fa = V3(p.face);
      const yA = hd.clone().sub(nk).normalize(), zA = fa.clone().sub(hd).normalize();
      const hq = basis(yA, zA); head.position.copy(hd).addScaledVector(yA, .035); head.quaternion.copy(hq);
      const tUp = nk.clone().sub(V3(pel)).normalize(), tq = basis(tUp, zA);
      const tz = new T.Vector3(0, 0, 1).applyQuaternion(tq), tx = new T.Vector3(1, 0, 0).applyQuaternion(tq);
      ruff.position.copy(nk).addScaledVector(tz, .075).addScaledVector(tUp, -.01); ruff.quaternion.copy(tq);
      print.position.copy(V3(pel)).addScaledVector(tUp, .36).addScaledVector(tz, .13); print.quaternion.copy(tq);
      leo.forEach((m, i) => { const sd = i ? 1 : -1; m.position.copy(V3(pel)).addScaledVector(tUp, .3).addScaledVector(tx, sd * .2).addScaledVector(tz, -.01); m.quaternion.copy(tq).multiply(new T.Quaternion().setFromAxisAngle(Y, sd * Math.PI / 2)); });
      // Cola de lobo
      const back = tz.clone().multiplyScalar(-1), down = tUp.clone().multiplyScalar(-1), sw = Math.sin(t * 2.2) * .05;
      const t0 = V3(pel).addScaledVector(back, .12).addScaledVector(tUp, .04);
      const t1 = t0.clone().addScaledVector(back, .16).addScaledVector(down, .09).addScaledVector(tx, sw);
      const t2 = t1.clone().addScaledVector(back, .2).addScaledVector(down, .1).addScaledVector(tx, sw * 1.6);
      const t3 = t2.clone().addScaledVector(back, .16).addScaledVector(down, .02).addScaledVector(tx, sw * 2.2);
      P.tail1.set(t0.toArray(), t1.toArray()); P.tail2.set(t1.toArray(), t2.toArray()); P.tail3.set(t2.toArray(), t3.toArray());
      for (const m of glowSet) m.emissiveIntensity = .02 + .1 * effort;
      }
      if (wallObj) {   // pared donde apoyan las plantas (respiración 90/90)
        const d = V3(p.ankL).sub(V3(p.kneeL)).add(V3(p.ankR).sub(V3(p.kneeR))); d.y = 0; d.normalize();
        const c = V3(mid(p.ankL, p.ankR)).addScaledVector(d, .13); wallObj.position.set(c.x, .65, c.z); wallObj.lookAt(c.x + d.x, .65, c.z + d.z);
      }
      // Banda y cauchos
      if (ex.props.band === 'squat') {
        if (band) { extra.remove(band); band.geometry.dispose(); }
        const sole = s => [p['ank' + s][0] + (s === 'L' ? -.03 : .03), .012, p['ank' + s][2] + .07];
        const out = s => (s === 'L' ? -1 : 1);
        const up = s => { const k = p['knee' + s], h = grip[s]; return [k[0] + out(s) * (rig ? .16 : .07), (k[1] + h[1]) / 2, Math.max(k[2], h[2]) + (rig ? .1 : .05)]; };
        const bk = s => [p['sh' + s][0] * .7, p['sh' + s][1] + .08, p['sh' + s][2] - .1];
        if (rig) {
          const ft = s => p['ank' + s], o = s => (s === 'L' ? -1 : 1);
          const soleIn = s => [ft(s)[0] - o(s) * .05, .008, ft(s)[2] + .06], soleOut = s => [ft(s)[0] + o(s) * .07, .008, ft(s)[2] + .06];
          const knee = s => [p['knee' + s][0] + o(s) * .14, p['knee' + s][1] + .02, p['knee' + s][2] + .04];
          const shT = s => [p['sh' + s][0] * .8, p['sh' + s][1] + .09, p['sh' + s][2] - .05];
          const nk = [0, (p.shL[1] + p.shR[1]) / 2 + .11, (p.shL[2] + p.shR[2]) / 2 - .11];
          band = new T.Mesh(ribbon([soleIn('L'), soleOut('L'), knee('L'), grip.L, shT('L'), nk, shT('R'), grip.R, knee('R'), soleOut('R'), soleIn('R')], .036, true), bandFlat);
          band.castShadow = true;
        } else band = tube([sole('L'), up('L'), grip.L, bk('L'), bk('R'), grip.R, up('R'), sole('R')], .011);
        extra.add(band);
      }
      if (rig && ex.props.band && ex.props.band !== 'squat') {
        if (band) { extra.remove(band); band.geometry.dispose(); }
        const o = s => (s === 'L' ? -1 : 1), ft = s => p['ank' + s];
        let pts, closed = true, w = .034;
        if (ex.props.band === 'rdl') {
          const soleIn = s => [ft(s)[0] - o(s) * .05, .008, ft(s)[2] + .07], soleOut = s => [ft(s)[0] + o(s) * .06, .008, ft(s)[2] + .07];
          const shin = s => [(ft(s)[0] + grip[s][0]) / 2 + o(s) * .05, (grip[s][1] + .05) / 2, Math.max(ft(s)[2], grip[s][2]) + .09];
          pts = [soleIn('L'), soleOut('L'), shin('L'), grip.L, [grip.L[0] - o('L') * .03, grip.L[1] - .05, grip.L[2] + .03], soleIn('L'), soleIn('R'), [grip.R[0] - o('R') * .03, grip.R[1] - .05, grip.R[2] + .03], grip.R, shin('R'), soleOut('R'), soleIn('R')];
        } else if (ex.props.band === 'apart' || ex.props.band === 'hands') {
          // Banda en circuito: se ven los DOS tramos entre las manos (arriba y abajo de los puños)
          const ch = mid(p.shL, p.shR), fz = ex.props.band === 'apart' ? Math.max(grip.L[2], grip.R[2], ch[2] + .2) : (grip.L[2] + grip.R[2]) / 2 + .01;
          const sag = ex.props.band === 'apart' ? .05 : .02, strand = dy => [V3(grip.L).add(new T.Vector3(0, dy, 0)).toArray(), [(grip.L[0] * .55), (grip.L[1] + grip.R[1]) / 2 + dy - sag, fz], [(grip.R[0] * .55), (grip.L[1] + grip.R[1]) / 2 + dy - sag, fz], V3(grip.R).add(new T.Vector3(0, dy, 0)).toArray()];
          band = new T.Group();
          for (const dy of [.028, -.028]) { const m = new T.Mesh(ribbonUp(strand(dy), .02, new T.Vector3(0, 1, 0)), bandFlat); m.castShadow = true; band.add(m); }
          for (const g of [grip.L, grip.R]) { const loop = new T.Mesh(new T.TorusGeometry(.035, .007, 8, 20), bandFlat); loop.position.set(...g); loop.rotation.y = Math.PI / 2; band.add(loop); }
          band.geometry = { dispose() { band.children.forEach(c => c.geometry.dispose()); } };
          extra.add(band); pts = null;
        } else if (ex.props.band === 'mini') {
          // Mini banda: abraza los dos muslos justo encima de las rodillas, en la inclinación de las piernas
          const at = s => V3(p['hip' + s]).lerp(V3(p['knee' + s]), .84), aL = at('L'), aR = at('R'), c = aL.clone().add(aR).multiplyScalar(.5);
          const ax1 = aR.clone().sub(aL), half = ax1.length() / 2 + .115; ax1.normalize();
          const nrm = V3(p.kneeL).sub(V3(p.hipL)).add(V3(p.kneeR).sub(V3(p.hipR))); nrm.sub(ax1.clone().multiplyScalar(nrm.dot(ax1))).normalize();
          const ax2 = new T.Vector3().crossVectors(nrm, ax1).normalize();
          band = new T.Mesh(ringGeo(c, ax1, ax2, nrm, half, .115, .045), bandFlat); band.castShadow = true; extra.add(band); pts = null;
        }
        if (pts) { band = new T.Mesh(ribbon(pts, w, closed), bandFlat); band.castShadow = true; extra.add(band); }
      }
      if (ex.props.pallof) {
        if (band) { extra.remove(band); band.geometry.dispose(); }
        const A = ex.props.pallof, m = mid(grip.L, grip.R);
        band = new T.Mesh(ribbon([A, [(A[0] + m[0]) / 2, (A[1] + m[1]) / 2 - .02, (A[2] + m[2]) / 2], m], .03, false), bandFlat); band.castShadow = true; extra.add(band);
      }
      if (ex.props.cords) {
        for (const c of cords) { extra.remove(c); c.geometry.dispose(); } cords = [];
        const anchor = [0, ex.props.cords.y || 1.28, 1.78];
        ['L', 'R'].forEach((s, i) => {
          const h = grip[s], m = [(anchor[0] + h[0]) / 2, (anchor[1] + h[1]) / 2 - .03, (anchor[2] + h[2]) / 2];
          const c = tube([anchor, m, [h[0], h[1], h[2] + .04]], .009); extra.add(c); cords.push(c);
          const hy = V3(p['hand' + s]).sub(V3(p['elb' + s])), hz = V3(p['palm' + s]).sub(V3(p['hand' + s]));
          handles[i].position.set(...h); handles[i].quaternion.copy(basis(new T.Vector3().crossVectors(hy, hz), hy));
        });
      }
      return { rep, pts: p };
    }

    function size() { const w = host.clientWidth, h = host.clientHeight; renderer.setSize(w, h, false); cam.aspect = w / Math.max(1, h); cam.updateProjectionMatrix(); }
    const ro = new ResizeObserver(size); ro.observe(host);
    const ptr = new Map(); let drag = null, pinch = 0;
    const cvs = renderer.domElement;
    cvs.addEventListener('pointerdown', e => { ptr.set(e.pointerId, [e.clientX, e.clientY]); cvs.setPointerCapture(e.pointerId); drag = [e.clientX, e.clientY, az, el]; goal = null; if (ptr.size === 2) { const [a, b] = [...ptr.values()]; pinch = Math.hypot(a[0] - b[0], a[1] - b[1]); } });
    cvs.addEventListener('pointermove', e => {
      if (!ptr.has(e.pointerId)) return; ptr.set(e.pointerId, [e.clientX, e.clientY]);
      if (ptr.size === 2) { const [a, b] = [...ptr.values()]; const d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch) zoom = Math.min(4, Math.max(.35, zoom * pinch / d)); pinch = d; return; }
      if (drag) { az = drag[2] - (e.clientX - drag[0]) * .4; el = Math.max(-4, Math.min(75, drag[3] + (e.clientY - drag[1]) * .3)); }
    });
    const up = e => { ptr.delete(e.pointerId); pinch = 0; drag = null; };
    cvs.addEventListener('pointerup', up); cvs.addEventListener('pointercancel', up);
    cvs.addEventListener('lostpointercapture', up);
    cvs.addEventListener('wheel', e => { e.preventDefault(); zoom = Math.min(4, Math.max(.35, zoom * (1 + e.deltaY * .0012))); }, { passive: false });

    return {
      load(e) { setup(e); zoom = 1; const r = draw(0); view(Object.keys(e.views)[0], r.pts); az = goal.az; el = goal.el; dist = goal.dist; tgt = goal.tgt; goal = null; size(); },
      releaseGestures() {
        for (const id of ptr.keys()) if (cvs.hasPointerCapture(id)) cvs.releasePointerCapture(id);
        ptr.clear(); drag = null; pinch = 0;
      },
      view(name, t) { const r = draw(t); view(name, r.pts); },
      extras(e) { return extrasFor(e); },
      onReady(cb) { onRig = cb; if (rig) cb(); },
      zoom(f) { zoom = Math.min(4, Math.max(.35, zoom * f)); },
      frame(t) {
        const r = draw(t);
        if (goal) { const k = .12; const da = ((goal.az - az + 540) % 360) - 180; az += da * k; el += (goal.el - el) * k; dist += (goal.dist - dist) * k; tgt = tgt.map((x, i) => x + (goal.tgt[i] - x) * k); if (Math.abs(da) < .1 && Math.abs(goal.dist - dist) < .002) goal = null; }
        aim(); renderer.render(scene, cam); return r.rep;
      },
      el: renderer.domElement
    };
  }

  return { EX, viewer, place, poseAt, body };
})();
if (typeof module !== 'undefined') module.exports = WP3;
