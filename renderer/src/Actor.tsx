import React, { useId } from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { ActorSpec, RGB } from "./types";

const OUTLINE = "#2c221e";

export const ACTOR_VIEWBOX_W = 420;
export const ACTOR_VIEWBOX_H = 680;

export type ActorExpression =
  | "happy"
  | "warm"
  | "normal"
  | "focused"
  | "sad"
  | "sleep";

export type ActorMetrics = {
  readonly isChild: boolean;
  readonly cx: number;
  readonly headR: number;
  readonly headCy: number;
  readonly neckY: number;
  readonly torsoW: number;
  readonly torsoH: number;
  readonly torsoTop: number;
  readonly torsoBot: number;
  readonly hipY: number;
  readonly upperLeg: number;
  readonly lowerLeg: number;
  readonly upperArm: number;
  readonly lowerArm: number;
  readonly shY: number;
  readonly feetY: number;
  readonly waistY: number;
  readonly sleepRestY: number;
};

export function getActorMetrics(spec: ActorSpec): ActorMetrics {
  if (spec.species === "fish") {
    return {
      isChild: false,
      cx: 210,
      headR: 78,
      headCy: 210,
      neckY: 280,
      torsoW: 100,
      torsoH: 150,
      torsoTop: 280,
      torsoBot: 430,
      hipY: 420,
      upperLeg: 0,
      lowerLeg: 0,
      upperArm: 0,
      lowerArm: 0,
      shY: 300,
      feetY: 340,
      waistY: 340,
      sleepRestY: 340,
    };
  }
  const isChild = spec.age === "child";
  const build =
    spec.body_build === "slim"
      ? 0.92
      : spec.body_build === "sturdy"
        ? 1.14
        : 1.0;
  const cx = 210;
  const headR = isChild ? 84 : 76;
  const headCy = isChild ? 178 : 154;
  const neckY = headCy + headR * 0.92;
  const torsoW = (isChild ? 96 : 108) * build;
  const torsoH = isChild ? 150 : 172;
  const torsoTop = neckY + 10;
  const torsoBot = torsoTop + torsoH;
  const hipY = torsoBot - 12;
  const upperLeg = isChild ? 82 : 98;
  const lowerLeg = isChild ? 80 : 96;
  const upperArm = isChild ? 58 : 66;
  const lowerArm = isChild ? 54 : 62;
  const shY = torsoTop + 26;
  // Titik tepat telapak sepatu menyentuh lantai dalam koordinat viewBox 0..680
  const feetY = hipY + upperLeg + lowerLeg + 14;
  // Titik pinggang untuk posisi duduk di balik meja
  const waistY = torsoBot - 8;
  // Titik lengan terlipat & kepala saat tertidur menempel di atas meja
  const sleepRestY = torsoTop + 68;

  return {
    isChild,
    cx,
    headR,
    headCy,
    neckY,
    torsoW,
    torsoH,
    torsoTop,
    torsoBot,
    hipY,
    upperLeg,
    lowerLeg,
    upperArm,
    lowerArm,
    shY,
    feetY,
    waistY,
    sleepRestY,
  };
}

/** Kecepatan sudut siklus jalan (rad/detik) & amplitudo ayunan paha (derajat). */
export const WALK_OMEGA = 5.0;
export const WALK_THIGH_AMP = 22;

/**
 * Kecepatan tanah (px layar/detik) yang PERSIS sama dengan sapuan kaki tumpu,
 * sehingga saat latar digeser dengan kecepatan ini, sepatu terlihat menapak (tidak meluncur).
 */
export function getWalkGroundSpeed(spec: ActorSpec, actorHeightPx: number): number {
  const m = getActorMetrics(spec);
  const legLen = m.upperLeg + m.lowerLeg;
  const strideUnits = 2 * legLen * Math.sin((WALK_THIGH_AMP * Math.PI) / 180);
  const unitsPerSec = (strideUnits * WALK_OMEGA) / Math.PI;
  return unitsPerSec * (actorHeightPx / ACTOR_VIEWBOX_H);
}

const rgb = (c: RGB, a = 1) => `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${a})`;
const colorDist = (a: RGB, b: RGB) =>
  Math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2);
const tint = (c: RGB, f: number): RGB => [
  Math.max(0, Math.min(255, Math.round(c[0] * f))),
  Math.max(0, Math.min(255, Math.round(c[1] * f))),
  Math.max(0, Math.min(255, Math.round(c[2] * f))),
];
const mix = (a: RGB, b: RGB, t: number): RGB => [
  Math.round(a[0] + (b[0] - a[0]) * t),
  Math.round(a[1] + (b[1] - a[1]) * t),
  Math.round(a[2] + (b[2] - a[2]) * t),
];

const degToRad = (d: number) => (d * Math.PI) / 180;

/** Hitung posisi Y telapak kaki dari sudut paha dan lutut agar kaki selalu menapak tanah. */
function computeFootY(
  hipY: number,
  upperLeg: number,
  lowerLeg: number,
  thighDeg: number,
  kneeDeg: number,
): number {
  const a1 = degToRad(thighDeg);
  const a2 = degToRad(thighDeg + kneeDeg);
  const kneeY = hipY + Math.cos(a1) * upperLeg;
  const ankleY = kneeY + Math.cos(a2) * lowerLeg;
  return ankleY + 14;
}

export type ActorProps = {
  readonly spec: ActorSpec;
  readonly pose: "idle" | "write" | "walk" | "hold" | "sleep" | "hug" | "sad";
  readonly expression: ActorExpression;
  readonly facing: "left" | "right";
  readonly isSpeaking: boolean;
  readonly speechLevel: number; // smoothed 0..1
  readonly lineStartFrame: number;
  readonly blinkOffset?: number;
  readonly seated?: boolean;
  readonly hasBackpack?: boolean;
  readonly sparkle?: boolean;
  readonly width?: number;
  readonly height?: number;
};

const FishActor: React.FC<{
  readonly spec: Extract<ActorSpec, { species: "fish" }>;
  readonly isSpeaking: boolean;
  readonly speechLevel: number;
  readonly facing: "left" | "right";
  readonly width: number;
  readonly height: number;
}> = ({ spec, isSpeaking, speechLevel, facing, width, height }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const safeId = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const uid = `fish-${safeId}`;
  const t = frame / fps;
  const tailDeg = Math.sin(t * 5.2) * 14;
  const finDeg = Math.sin(t * 4.0 + 0.8) * 10;
  const bob = Math.sin(t * 2.2) * 6;
  const flip = facing === "right" ? -1 : 1;

  return (
    <svg
      width={width}
      height={height}
      viewBox="0 0 420 420"
      style={{ overflow: "visible" }}
    >
      <defs>
        <radialGradient id={`${uid}-body`} cx="35%" cy="30%" r="70%">
          <stop
            offset="0%"
            stopColor={rgb(mix(spec.body_color, [255, 252, 245], 0.25))}
          />
          <stop offset="68%" stopColor={rgb(spec.body_color)} />
          <stop offset="100%" stopColor={rgb(tint(spec.body_color, 0.74))} />
        </radialGradient>
      </defs>
      <g
        transform={`translate(210, ${210 + bob}) scale(${flip}, 1) translate(-210, -210)`}
      >
        <g
          transform={`translate(295, 210) rotate(${tailDeg}) translate(-295, -210)`}
        >
          <path
            d="M 288 210 L 372 146 L 354 210 L 372 274 Z"
            fill={rgb(spec.fin_color)}
            stroke={OUTLINE}
            strokeWidth={6}
            strokeLinejoin="round"
          />
        </g>
        <path
          d="M 180 132 Q 222 72 256 140 Z"
          fill={rgb(spec.fin_color)}
          stroke={OUTLINE}
          strokeWidth={6}
          strokeLinejoin="round"
        />
        <ellipse
          cx={205}
          cy={210}
          rx={106}
          ry={78}
          fill={`url(#${uid}-body)`}
          stroke={OUTLINE}
          strokeWidth={6.5}
        />
        <circle
          cx={155}
          cy={196}
          r={20}
          fill="#ffffff"
          stroke={OUTLINE}
          strokeWidth={5}
        />
        <circle cx={151} cy={196} r={10} fill={OUTLINE} />
        <circle cx={147} cy={191} r={3.5} fill="#ffffff" />
        {isSpeaking && speechLevel > 0.22 ? (
          <ellipse
            cx={118}
            cy={228}
            rx={10}
            ry={speechLevel > 0.55 ? 11 : 6}
            fill="#9e3b42"
            stroke={OUTLINE}
            strokeWidth={4}
          />
        ) : (
          <path
            d="M 110 226 Q 124 238 140 226"
            fill="none"
            stroke={OUTLINE}
            strokeWidth={5}
            strokeLinecap="round"
          />
        )}
        <g
          transform={`translate(215, 224) rotate(${finDeg}) translate(-215, -224)`}
        >
          <ellipse
            cx={224}
            cy={236}
            rx={32}
            ry={20}
            fill={rgb(spec.belly_color)}
            stroke={OUTLINE}
            strokeWidth={4.5}
          />
        </g>
      </g>
    </svg>
  );
};

export const Actor: React.FC<ActorProps> = ({
  spec,
  pose,
  expression,
  facing,
  isSpeaking,
  speechLevel,
  lineStartFrame,
  blinkOffset = 0,
  seated = false,
  hasBackpack = false,
  sparkle = false,
  width = 420,
  height = 680,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const safeId = useId().replace(/[^a-zA-Z0-9_-]/g, "");

  if (spec.species === "fish") {
    return (
      <FishActor
        spec={spec}
        isSpeaking={isSpeaking}
        speechLevel={speechLevel}
        facing={facing}
        width={width}
        height={Math.round(width)}
      />
    );
  }

  const t = frame / fps;
  // ID unik per instance SVG agar tidak pernah bertabrakan saat transisi antar-scene!
  const uid = `act-${safeId}`;
  const m = getActorMetrics(spec);
  const {
    isChild,
    cx,
    headR,
    headCy,
    neckY,
    torsoW,
    torsoH,
    torsoTop,
    torsoBot,
    hipY,
    upperLeg,
    lowerLeg,
    upperArm,
    lowerArm,
    shY,
    feetY,
  } = m;
  const isWalk = pose === "walk";
  const lShX = isWalk ? cx + 8 : cx - torsoW * 0.48;
  const rShX = isWalk ? cx - 10 : cx + torsoW * 0.48;
  const lHipX = isWalk ? cx - 5 : cx - torsoW * 0.22;
  const rHipX = isWalk ? cx + 5 : cx + torsoW * 0.22;

  const isSad = expression === "sad" || pose === "sad";
  const isSleeping = expression === "sleep" || pose === "sleep";

  // Napas halus alami
  const breathe =
    Math.sin(t * (isSleeping ? 1.5 : 2.2) + blinkOffset) *
    (isSleeping ? 2.6 : 1.8);

  // Gestur bicara lembut (1 lengan dominan naik tenang, lalu turun kembali)
  const gestureAge = Math.max(0, frame - lineStartFrame);
  const gestureRise = isSpeaking
    ? spring({
        frame: gestureAge,
        fps,
        config: { damping: 24, stiffness: 85, mass: 1.15 },
      })
    : 0;
  const gestureSettle = isSpeaking
    ? spring({
        frame: Math.max(0, gestureAge - Math.round(fps * 1.3)),
        fps,
        config: { damping: 28, stiffness: 60, mass: 1.25 },
      })
    : 1;
  const talkGesture = Math.max(0, gestureRise - gestureSettle * 0.78);

  // Sudut sendi default: RILEKS ALAMI DI SAMPING BADAN
  let lArmDeg = 10 + Math.sin(t * 1.2 + blinkOffset) * 1.4;
  let lForeDeg = -8;
  let rArmDeg = -10 - Math.sin(t * 1.2 + blinkOffset) * 1.4;
  let rForeDeg = 8;

  let lLegDeg = 0;
  let lKneeDeg = 0;
  let rLegDeg = 0;
  let rKneeDeg = 0;

  let torsoLeanDeg = 0;
  let headTiltDeg = Math.sin(t * 1.0 + blinkOffset) * 1.2;
  let headShiftY = 0;
  let headShiftX = 0;

  if (pose === "walk") {
    // Siklus jalan menapak tanah: kaki tumpu lurus menapak, kaki ayun menekuk lutut
    const walkPhase = t * WALK_OMEGA;
    const s = Math.sin(walkPhase);
    const c = Math.cos(walkPhase);

    // Kaki tumpu (lutut lurus) menyapu ke belakang, kaki ayun (lutut menekuk) maju ke depan
    lLegDeg = s * WALK_THIGH_AMP;
    lKneeDeg = Math.max(0, -c) * 32 + Math.max(0, s) * 10;
    rLegDeg = -s * WALK_THIGH_AMP;
    rKneeDeg = Math.max(0, c) * 32 + Math.max(0, -s) * 10;

    // Ayunan lengan berlawanan langkah + sedikit tekukan siku alami
    lArmDeg = -s * 18 + 4;
    lForeDeg = -16 - Math.max(0, s) * 10;
    rArmDeg = s * 18 - 4;
    rForeDeg = -16 - Math.max(0, -s) * 10;

    torsoLeanDeg = 3.5;
    headTiltDeg = -1.5 + s * 1.4;
  } else if (pose === "write") {
    // Duduk di meja: lengan kiri menahan buku, tangan kanan menulis halus
    lArmDeg = -20;
    lForeDeg = -46;
    rArmDeg = 16 + Math.sin(t * 4.8) * 2.5;
    rForeDeg = 48 + Math.cos(t * 4.8) * 3.0;
    headTiltDeg = isSpeaking ? 0 : 8;
    headShiftY = isSpeaking ? 2 : 10;
  } else if (pose === "sleep") {
    // Tertidur menempel rapi di atas meja dengan kepala bersandar di lipatan lengan
    lArmDeg = -42;
    lForeDeg = -72;
    rArmDeg = 42;
    rForeDeg = 72;
    headTiltDeg = 20;
    headShiftY = 62;
    headShiftX = 12;
  } else if (pose === "hold") {
    // Tangan kiri rileks di samping, tangan kanan gestur terbuka natural (tidak menyilang perut!)
    lArmDeg = 9;
    lForeDeg = -8;
    rArmDeg = isSpeaking ? -12 - talkGesture * 18 : -10;
    rForeDeg = isSpeaking ? -14 - talkGesture * 26 : -12;
    headTiltDeg = isSpeaking ? Math.sin(t * 2.0) * 2.0 : 1.5;
  } else if (pose === "hug") {
    lArmDeg = -26;
    lForeDeg = -34;
    rArmDeg = -32;
    rForeDeg = -28;
    headTiltDeg = 5;
  } else if (isSad) {
    // Bahu agak lesu dan kepala sedikit menunduk saat sedih
    lArmDeg = 6;
    lForeDeg = -4;
    rArmDeg = isSpeaking ? -8 - talkGesture * 14 : -6;
    rForeDeg = isSpeaking ? 4 - talkGesture * 20 : 4;
    headTiltDeg = 7 + Math.sin(t * 1.1) * 1.0;
    headShiftY = 6;
  } else {
    // Idle / dialog normal: hanya 1 tangan memberi penekanan pelan saat mulai berbicara
    if (isSpeaking) {
      rArmDeg = -10 - talkGesture * 22;
      rForeDeg = 6 - talkGesture * 36;
      headTiltDeg = Math.sin(t * 2.1 + blinkOffset) * 2.2;
    }
  }

  // JAMINAN MENAPAK TANAH: hitung telapak kaki terendah pada frame ini,
  // lalu geser tubuh secara vertikal agar kaki tumpu TEPAT menyentuh feetY (0px melayang!)
  const lFootY = computeFootY(hipY, upperLeg, lowerLeg, lLegDeg, lKneeDeg);
  const rFootY = computeFootY(hipY, upperLeg, lowerLeg, rLegDeg, rKneeDeg);
  const lowestFootY = Math.max(lFootY, rFootY);
  const groundLockY = seated ? 0 : feetY - lowestFootY;

  // Kedip mata natural & singkat (~2 frame) tiap 3.6 detik
  const blinkCycle = (t + blinkOffset * 1.37) % 3.6;
  const isBlinking = blinkCycle > 3.53;

  // Bukaan mulut kontinu 0..1 langsung dari amplitudo suara nyata frame ini
  // (diam = mulut tertutup rapat, tidak pernah "komat-kamit" saat hening)
  const mouthOpen =
    !isSpeaking || isSleeping ? 0 : Math.max(0, Math.min(1, speechLevel));
  const mouthState: "closed" | "small" | "wide" =
    mouthOpen > 0.55 ? "wide" : mouthOpen > 0.1 ? "small" : "closed";

  const flipX = facing === "left" ? -1 : 1;
  // Pastikan warna baju kontras dengan kulit (tidak terlihat seperti tidak berbaju)
  const shirt: RGB = (() => {
    if (colorDist(spec.shirt_color, spec.skin) >= 72) return spec.shirt_color;
    const viaAccent = mix(spec.shirt_color, spec.accent_color, 0.7);
    if (colorDist(viaAccent, spec.skin) >= 72) return viaAccent;
    return spec.is_female ? [150, 84, 98] : [72, 104, 140];
  })();
  const isFemale = spec.is_female;
  const skinLight = mix(spec.skin, [255, 250, 242], 0.24);
  const skinDark = tint(spec.skin, 0.78);
  const shirtLight = mix(shirt, [255, 252, 246], 0.22);
  const shirtDark = tint(shirt, 0.78);
  const hairLight = mix(spec.hair_color, [255, 255, 255], 0.14);
  const hairDark = tint(spec.hair_color, 0.7);
  const armW = isChild ? 17 : 19;
  const legW = isChild ? 21 : 24;

  const renderArm = (
    shX: number,
    upperDeg: number,
    foreDeg: number,
    key: string,
    withPencil = false,
  ) => (
    <g key={key} transform={`translate(${shX}, ${shY}) rotate(${upperDeg})`}>
      <line
        x1={0}
        y1={0}
        x2={0}
        y2={upperArm}
        stroke={OUTLINE}
        strokeWidth={armW + 8}
        strokeLinecap="round"
      />
      <line
        x1={0}
        y1={0}
        x2={0}
        y2={upperArm}
        stroke={rgb(spec.skin)}
        strokeWidth={armW}
        strokeLinecap="round"
      />
      <line
        x1={0}
        y1={-2}
        x2={0}
        y2={upperArm * 0.56}
        stroke={OUTLINE}
        strokeWidth={armW + 14}
        strokeLinecap="round"
      />
      <line
        x1={0}
        y1={-2}
        x2={0}
        y2={upperArm * 0.56}
        stroke={rgb(shirt)}
        strokeWidth={armW + 6}
        strokeLinecap="round"
      />
      <g transform={`translate(0, ${upperArm}) rotate(${foreDeg})`}>
        <line
          x1={0}
          y1={0}
          x2={0}
          y2={lowerArm}
          stroke={OUTLINE}
          strokeWidth={armW + 8}
          strokeLinecap="round"
        />
        <line
          x1={0}
          y1={0}
          x2={0}
          y2={lowerArm}
          stroke={rgb(spec.skin)}
          strokeWidth={armW}
          strokeLinecap="round"
        />
        {withPencil ? (
          <g transform={`translate(0, ${lowerArm}) rotate(-50)`}>
            <line
              x1={-12}
              y1={0}
              x2={34}
              y2={0}
              stroke={OUTLINE}
              strokeWidth={11}
              strokeLinecap="round"
            />
            <line
              x1={-10}
              y1={0}
              x2={32}
              y2={0}
              stroke="#eab342"
              strokeWidth={6}
              strokeLinecap="round"
            />
          </g>
        ) : null}
        <circle
          cx={0}
          cy={lowerArm}
          r={armW * 0.58}
          fill={rgb(spec.skin)}
          stroke={OUTLINE}
          strokeWidth={4}
        />
      </g>
    </g>
  );

  const renderLeg = (
    hipX: number,
    thighDeg: number,
    kneeDeg: number,
    key: string,
    isBackLeg: boolean,
  ) => {
    const baseFill = spec.shorts ? spec.skin : spec.pants_color;
    const legFill = isBackLeg ? tint(baseFill, 0.88) : baseFill;
    const pantsFill = isBackLeg ? tint(spec.pants_color, 0.86) : spec.pants_color;
    const shoeFill = isBackLeg ? tint(spec.shoe_color, 0.85) : spec.shoe_color;
    // Kompensasi sudut sepatu agar sol sepatu tetap rata di tanah saat melangkah
    const shoeCounterDeg = -(thighDeg + kneeDeg) * 0.65;

    return (
      <g key={key} transform={`translate(${hipX}, ${hipY}) rotate(${thighDeg})`}>
        <line
          x1={0}
          y1={0}
          x2={0}
          y2={upperLeg}
          stroke={OUTLINE}
          strokeWidth={legW + 8}
          strokeLinecap="round"
        />
        <line
          x1={0}
          y1={0}
          x2={0}
          y2={upperLeg}
          stroke={rgb(legFill)}
          strokeWidth={legW}
          strokeLinecap="round"
        />
        {/* Potongan paha celana pendek ikut berputar bersama paha saat melangkah! */}
        {spec.shorts ? (
          <>
            <line
              x1={0}
              y1={-2}
              x2={0}
              y2={upperLeg * 0.56}
              stroke={OUTLINE}
              strokeWidth={legW + 15}
              strokeLinecap="round"
            />
            <line
              x1={0}
              y1={-2}
              x2={0}
              y2={upperLeg * 0.56}
              stroke={rgb(pantsFill)}
              strokeWidth={legW + 7}
              strokeLinecap="round"
            />
          </>
        ) : null}
        <g transform={`translate(0, ${upperLeg}) rotate(${kneeDeg})`}>
          <line
            x1={0}
            y1={0}
            x2={0}
            y2={lowerLeg}
            stroke={OUTLINE}
            strokeWidth={legW + 8}
            strokeLinecap="round"
          />
          <line
            x1={0}
            y1={0}
            x2={0}
            y2={lowerLeg}
            stroke={rgb(legFill)}
            strokeWidth={legW}
            strokeLinecap="round"
          />
          {spec.shorts && spec.socks ? (
            <line
              x1={0}
              y1={lowerLeg * 0.42}
              x2={0}
              y2={lowerLeg}
              stroke={isBackLeg ? "#e2e2e2" : "#f7f7f7"}
              strokeWidth={legW}
              strokeLinecap="round"
            />
          ) : null}
          {/* Sepatu menapak datar */}
          <g transform={`translate(0, ${lowerLeg}) rotate(${shoeCounterDeg})`}>
            <rect
              x={-16}
              y={-11}
              width={48}
              height={25}
              rx={12}
              fill={rgb(shoeFill)}
              stroke={OUTLINE}
              strokeWidth={4.5}
            />
            <line
              x1={-12}
              y1={10}
              x2={28}
              y2={10}
              stroke="rgba(255,255,255,0.28)"
              strokeWidth={3}
              strokeLinecap="round"
            />
          </g>
        </g>
      </g>
    );
  };

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${ACTOR_VIEWBOX_W} ${ACTOR_VIEWBOX_H}`}
      style={{ overflow: "visible" }}
    >
      <defs>
        <radialGradient id={`${uid}-skin`} cx="35%" cy="28%" r="72%">
          <stop offset="0%" stopColor={rgb(skinLight)} />
          <stop offset="66%" stopColor={rgb(spec.skin)} />
          <stop offset="100%" stopColor={rgb(skinDark)} />
        </radialGradient>
        <radialGradient id={`${uid}-shirt`} cx="35%" cy="26%" r="76%">
          <stop offset="0%" stopColor={rgb(shirtLight)} />
          <stop offset="68%" stopColor={rgb(shirt)} />
          <stop offset="100%" stopColor={rgb(shirtDark)} />
        </radialGradient>
        <radialGradient id={`${uid}-hair`} cx="38%" cy="26%" r="74%">
          <stop offset="0%" stopColor={rgb(hairLight)} />
          <stop offset="70%" stopColor={rgb(spec.hair_color)} />
          <stop offset="100%" stopColor={rgb(hairDark)} />
        </radialGradient>
        <radialGradient id={`${uid}-shadow`} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="rgba(26, 18, 14, 0.48)" />
          <stop offset="65%" stopColor="rgba(26, 18, 14, 0.24)" />
          <stop offset="100%" stopColor="rgba(26, 18, 14, 0)" />
        </radialGradient>
      </defs>

      <g transform={`translate(210, 0) scale(${flipX}, 1) translate(-210, 0)`}>
        {/* Bayangan kontak terkunci TEPAT di lantai (tidak ikut naik-turun saat berjalan!) */}
        {!seated ? (
          <ellipse
            cx={cx + 6}
            cy={feetY + 2}
            rx={torsoW * (pose === "walk" ? 1.05 : 0.9)}
            ry={19}
            fill={`url(#${uid}-shadow)`}
          />
        ) : null}

        <g transform={`translate(0, ${groundLockY})`}>
          {/* Ransel biru bertambal di punggung */}
          {hasBackpack ? (
            <g transform={`rotate(${torsoLeanDeg}, ${cx}, ${hipY})`}>
              <rect
                x={cx - torsoW * 0.8}
                y={torsoTop + 14}
                width={54}
                height={106}
                rx={20}
                fill="#4a76a8"
                stroke={OUTLINE}
                strokeWidth={5}
              />
              <rect
                x={cx - torsoW * 0.74}
                y={torsoTop + 64}
                width={32}
                height={26}
                rx={6}
                fill="#769cc6"
                stroke={OUTLINE}
                strokeWidth={3}
                strokeDasharray="5 4"
              />
            </g>
          ) : null}

          {/* Kaki (kaki belakang sedikit lebih gelap untuk kedalaman 2.5D) */}
          {!seated ? (
            <>
              {renderLeg(lHipX, lLegDeg, lKneeDeg, "leg-l", true)}
              {renderLeg(rHipX, rLegDeg, rKneeDeg, "leg-r", false)}
            </>
          ) : null}

          {/* Tubuh bagian atas + napas halus + condong jalan */}
          <g
            transform={`translate(0, ${breathe}) rotate(${torsoLeanDeg}, ${cx}, ${hipY})`}
          >
            {/* Lengan belakang */}
            {renderArm(lShX, lArmDeg, lForeDeg, "arm-l", false)}

            {/* Pinggang celana pendek bila seragam (paha celana sudah ikut berputar di renderLeg) */}
            {spec.shorts && !seated ? (
              <rect
                x={cx - torsoW * (isWalk ? 0.4 : 0.46)}
                y={torsoBot - 22}
                width={torsoW * (isWalk ? 0.8 : 0.92)}
                height={34}
                rx={12}
                fill={rgb(spec.pants_color)}
                stroke={OUTLINE}
                strokeWidth={5}
              />
            ) : null}

            {/* Rok panjang untuk tokoh perempuan dewasa (bukan seragam celana pendek) */}
            {isFemale && !spec.shorts && !seated && !m.isChild ? (
              <path
                d={`M ${cx - torsoW * 0.46} ${torsoBot - 26}
                    L ${cx + torsoW * 0.46} ${torsoBot - 26}
                    L ${cx + torsoW * 0.66 + (pose === "walk" ? Math.sin(t * WALK_OMEGA) * 8 : 0)} ${hipY + upperLeg + lowerLeg * 0.62}
                    Q ${cx} ${hipY + upperLeg + lowerLeg * 0.7} ${cx - torsoW * 0.66 + (pose === "walk" ? Math.sin(t * WALK_OMEGA) * 8 : 0)} ${hipY + upperLeg + lowerLeg * 0.62} Z`}
                fill={rgb(mix(spec.pants_color, spec.accent_color, 0.45))}
                stroke={OUTLINE}
                strokeWidth={5}
                strokeLinejoin="round"
              />
            ) : null}

            {/* Torso */}
            <rect
              x={cx - torsoW * 0.5}
              y={torsoTop}
              width={torsoW}
              height={torsoH}
              rx={torsoW * 0.34}
              fill={`url(#${uid}-shirt)`}
              stroke={OUTLINE}
              strokeWidth={5.5}
            />

            {/* Detail pakaian */}
            {spec.outfit_layer === "stripe" ? (
              <>
                {[0.38, 0.58, 0.78].map((f) => (
                  <line
                    key={f}
                    x1={cx - torsoW * 0.43}
                    y1={torsoTop + torsoH * f}
                    x2={cx + torsoW * 0.43}
                    y2={torsoTop + torsoH * f}
                    stroke={rgb(spec.accent_color, 0.85)}
                    strokeWidth={8}
                  />
                ))}
              </>
            ) : null}

            {spec.outfit_layer === "vest" ? (
              <>
                <rect
                  x={cx - torsoW * 0.47}
                  y={torsoTop + 8}
                  width={torsoW * 0.4}
                  height={torsoH - 14}
                  rx={12}
                  fill={rgb(spec.accent_color)}
                  stroke={OUTLINE}
                  strokeWidth={4}
                />
                <rect
                  x={cx + torsoW * 0.07}
                  y={torsoTop + 8}
                  width={torsoW * 0.4}
                  height={torsoH - 14}
                  rx={12}
                  fill={rgb(spec.accent_color)}
                  stroke={OUTLINE}
                  strokeWidth={4}
                />
              </>
            ) : null}

            {spec.outfit_layer === "apron" ? (
              <g>
                <line
                  x1={cx - torsoW * 0.24}
                  y1={torsoTop + 8}
                  x2={cx - torsoW * 0.24}
                  y2={torsoTop + 42}
                  stroke={OUTLINE}
                  strokeWidth={4}
                />
                <line
                  x1={cx + torsoW * 0.24}
                  y1={torsoTop + 8}
                  x2={cx + torsoW * 0.24}
                  y2={torsoTop + 42}
                  stroke={OUTLINE}
                  strokeWidth={4}
                />
                <rect
                  x={cx - torsoW * 0.34}
                  y={torsoTop + 38}
                  width={torsoW * 0.68}
                  height={torsoH - 26}
                  rx={12}
                  fill={rgb(spec.accent_color)}
                  stroke={OUTLINE}
                  strokeWidth={4}
                />
              </g>
            ) : null}

            {spec.outfit_style === "uniform" ||
            spec.outfit_style === "formal" ? (
              <g>
                <polygon
                  points={`${cx},${torsoTop + 26} ${cx - 24},${torsoTop + 4} ${cx - 8},${torsoTop + 32}`}
                  fill="#fcfcfc"
                  stroke={OUTLINE}
                  strokeWidth={3.5}
                  strokeLinejoin="round"
                />
                <polygon
                  points={`${cx},${torsoTop + 26} ${cx + 24},${torsoTop + 4} ${cx + 8},${torsoTop + 32}`}
                  fill="#fcfcfc"
                  stroke={OUTLINE}
                  strokeWidth={3.5}
                  strokeLinejoin="round"
                />
                {spec.outfit_layer === null ? (
                  <line
                    x1={cx}
                    y1={torsoTop + 28}
                    x2={cx}
                    y2={torsoBot - 12}
                    stroke={rgb(tint(shirt, 0.72))}
                    strokeWidth={2.5}
                  />
                ) : null}
                {spec.outfit_style === "uniform" ? (
                  <g>
                    <rect
                      x={cx + torsoW * 0.12}
                      y={torsoTop + 44}
                      width={20}
                      height={24}
                      rx={4}
                      fill="#f2f0ec"
                      stroke={OUTLINE}
                      strokeWidth={2.5}
                    />
                    <rect
                      x={cx + torsoW * 0.16}
                      y={torsoTop + 50}
                      width={12}
                      height={9}
                      fill="#c43e3a"
                    />
                  </g>
                ) : null}
              </g>
            ) : (
              <path
                d={`M ${cx - 20} ${torsoTop + 6} Q ${cx} ${torsoTop + 22} ${cx + 20} ${torsoTop + 6}`}
                fill="none"
                stroke={OUTLINE}
                strokeWidth={4}
                strokeLinecap="round"
              />
            )}

            {spec.outfit_layer === "scarf" ? (
              <rect
                x={cx - torsoW * 0.34}
                y={torsoTop - 4}
                width={torsoW * 0.68}
                height={28}
                rx={14}
                fill={rgb(spec.accent_color)}
                stroke={OUTLINE}
                strokeWidth={4.5}
              />
            ) : null}

            {/* Tali ransel */}
            {hasBackpack ? (
              <>
                <line
                  x1={cx - torsoW * 0.28}
                  y1={torsoTop + 6}
                  x2={cx - torsoW * 0.28}
                  y2={torsoBot - 18}
                  stroke="#3c628f"
                  strokeWidth={8}
                  strokeLinecap="round"
                />
                <line
                  x1={cx + torsoW * 0.28}
                  y1={torsoTop + 6}
                  x2={cx + torsoW * 0.28}
                  y2={torsoBot - 18}
                  stroke="#3c628f"
                  strokeWidth={8}
                  strokeLinecap="round"
                />
              </>
            ) : null}

            {/* Lengan depan (terlipat di meja saat tidur, atau memegang pensil saat menulis) */}
            {pose === "sleep" ? (
              <g>
                <rect
                  x={cx - torsoW * 0.72}
                  y={torsoTop + 42}
                  width={torsoW * 1.44}
                  height={32}
                  rx={16}
                  fill={rgb(shirt)}
                  stroke={OUTLINE}
                  strokeWidth={5}
                />
                <circle
                  cx={cx - torsoW * 0.52}
                  cy={torsoTop + 58}
                  r={12}
                  fill={rgb(spec.skin)}
                  stroke={OUTLINE}
                  strokeWidth={4}
                />
              </g>
            ) : (
              renderArm(rShX, rArmDeg, rForeDeg, "arm-r", pose === "write")
            )}

            {/* Leher */}
            {pose !== "sleep" ? (
              <rect
                x={cx - 12}
                y={neckY - 12}
                width={24}
                height={32}
                rx={10}
                fill={rgb(tint(spec.skin, 0.9))}
                stroke={OUTLINE}
                strokeWidth={4.5}
              />
            ) : null}

            {/* Kepala berengsel di leher */}
            <g
              transform={`translate(${cx + headShiftX}, ${neckY + headShiftY}) rotate(${headTiltDeg}) translate(${-cx}, ${-neckY})`}
            >
              {/* Rambut belakang / hijab belakang */}
              {/* Volume rambut belakang perempuan (supaya tidak terlihat botak) */}
              {isFemale && spec.hair_style !== "hijab" ? (
                <path
                  d={`M ${cx - headR * 1.08} ${headCy - headR * 0.1}
                      Q ${cx - headR * 1.18} ${headCy + headR * 0.95} ${cx - headR * 0.62} ${headCy + headR * 1.02}
                      L ${cx + headR * 0.62} ${headCy + headR * 1.02}
                      Q ${cx + headR * 1.18} ${headCy + headR * 0.95} ${cx + headR * 1.08} ${headCy - headR * 0.1}
                      A ${headR * 1.08} ${headR * 1.08} 0 0 0 ${cx - headR * 1.08} ${headCy - headR * 0.1} Z`}
                  fill={`url(#${uid}-hair)`}
                  stroke={OUTLINE}
                  strokeWidth={5}
                  strokeLinejoin="round"
                />
              ) : null}
              {spec.hair_style === "bun" ? (
                <circle
                  cx={cx - headR * 0.18}
                  cy={headCy - headR * 1.02}
                  r={headR * 0.4}
                  fill={`url(#${uid}-hair)`}
                  stroke={OUTLINE}
                  strokeWidth={5}
                />
              ) : null}
              {spec.hair_style === "ponytail" ? (
                <ellipse
                  cx={cx - headR * 0.92}
                  cy={headCy + headR * 0.2}
                  rx={headR * 0.26}
                  ry={headR * 0.52}
                  fill={`url(#${uid}-hair)`}
                  stroke={OUTLINE}
                  strokeWidth={5}
                />
              ) : null}
              {spec.hair_style === "bob" ? (
                <rect
                  x={cx - headR * 1.1}
                  y={headCy - headR * 0.84}
                  width={headR * 2.2}
                  height={headR * 1.72}
                  rx={headR * 0.54}
                  fill={`url(#${uid}-hair)`}
                  stroke={OUTLINE}
                  strokeWidth={5}
                />
              ) : null}
              {spec.hair_style === "hijab" ? (
                <rect
                  x={cx - headR * 1.18}
                  y={headCy - headR * 1.12}
                  width={headR * 2.36}
                  height={headR * 2.55}
                  rx={headR * 0.86}
                  fill={rgb(spec.hijab_color ?? [168, 122, 114])}
                  stroke={OUTLINE}
                  strokeWidth={5.5}
                />
              ) : null}

              {/* Telinga */}
              {spec.hair_style !== "hijab" ? (
                <>
                  <circle
                    cx={cx - headR * 0.95}
                    cy={headCy + 6}
                    r={headR * 0.17}
                    fill={rgb(spec.skin)}
                    stroke={OUTLINE}
                    strokeWidth={4.5}
                  />
                  <circle
                    cx={cx + headR * 0.95}
                    cy={headCy + 6}
                    r={headR * 0.17}
                    fill={rgb(spec.skin)}
                    stroke={OUTLINE}
                    strokeWidth={4.5}
                  />
                </>
              ) : null}

              {/* Bentuk kepala */}
              {spec.face_shape === "square" ? (
                <rect
                  x={cx - headR * 0.95}
                  y={headCy - headR * 0.96}
                  width={headR * 1.9}
                  height={headR * 1.92}
                  rx={headR * 0.54}
                  fill={`url(#${uid}-skin)`}
                  stroke={OUTLINE}
                  strokeWidth={5.5}
                />
              ) : spec.face_shape === "oval" ? (
                <ellipse
                  cx={cx}
                  cy={headCy}
                  rx={headR * 0.91}
                  ry={headR * 1.02}
                  fill={`url(#${uid}-skin)`}
                  stroke={OUTLINE}
                  strokeWidth={5.5}
                />
              ) : spec.face_shape === "chubby" ? (
                <ellipse
                  cx={cx}
                  cy={headCy + 2}
                  rx={headR * 1.04}
                  ry={headR * 0.96}
                  fill={`url(#${uid}-skin)`}
                  stroke={OUTLINE}
                  strokeWidth={5.5}
                />
              ) : (
                <circle
                  cx={cx}
                  cy={headCy}
                  r={headR}
                  fill={`url(#${uid}-skin)`}
                  stroke={OUTLINE}
                  strokeWidth={5.5}
                />
              )}

              {/* Pipi merona (hilangkan saat sedih agar ekspresi murung terasa nyata) */}
              {!isSad ? (
                <>
                  <ellipse
                    cx={cx - headR * 0.48}
                    cy={headCy + headR * 0.24}
                    rx={headR * 0.15}
                    ry={headR * 0.09}
                    fill="rgba(235, 128, 118, 0.22)"
                  />
                  <ellipse
                    cx={cx + headR * 0.48}
                    cy={headCy + headR * 0.24}
                    rx={headR * 0.15}
                    ry={headR * 0.09}
                    fill="rgba(235, 128, 118, 0.22)"
                  />
                </>
              ) : null}

              {/* Mata & Alis Ekspresif */}
              {[-1, 1].map((sign) => {
                const ex = cx + sign * headR * 0.33;
                const ey = headCy + 2;
                const er = headR * (spec.eye_style === "wide" ? 0.13 : 0.115);
                const browY = ey - er * 1.85;
                const isJoySquint =
                  expression === "happy" && pose === "hug" && !isSpeaking;

                return (
                  <g key={sign}>
                    {isBlinking || isSleeping ? (
                      <path
                        d={`M ${ex - er} ${ey + 2} Q ${ex} ${ey + er * 0.9} ${ex + er} ${ey + 2}`}
                        fill="none"
                        stroke={OUTLINE}
                        strokeWidth={5}
                        strokeLinecap="round"
                      />
                    ) : isJoySquint ? (
                      <path
                        d={`M ${ex - er} ${ey + 4} Q ${ex} ${ey - er * 0.95} ${ex + er} ${ey + 4}`}
                        fill="none"
                        stroke={OUTLINE}
                        strokeWidth={5.5}
                        strokeLinecap="round"
                      />
                    ) : (
                      <>
                        {/* Bola mata ekspresif */}
                        <ellipse
                          cx={ex}
                          cy={ey + (isSad ? 2 : 0)}
                          rx={er * 0.85}
                          ry={er * (isSad ? 0.92 : 1.0)}
                          fill={OUTLINE}
                        />
                        <circle
                          cx={ex - er * 0.24}
                          cy={ey - er * 0.28 + (isSad ? 2 : 0)}
                          r={er * (sparkle ? 0.34 : 0.27)}
                          fill="#ffffff"
                        />
                        {/* Kilau mata berkaca-kaca lembut saat sedih */}
                        {isSad ? (
                          <circle
                            cx={ex + er * 0.22}
                            cy={ey + er * 0.34}
                            r={er * 0.18}
                            fill="rgba(215, 236, 255, 0.82)"
                          />
                        ) : sparkle ? (
                          <circle
                            cx={ex + er * 0.22}
                            cy={ey + er * 0.24}
                            r={er * 0.16}
                            fill="#fff4cf"
                          />
                        ) : null}
                        {spec.eye_style === "gentle" ? (
                          <line
                            x1={ex + sign * er * 0.74}
                            y1={ey - er * 0.25}
                            x2={ex + sign * (er * 0.74 + 7)}
                            y2={ey - er * 0.65}
                            stroke={OUTLINE}
                            strokeWidth={3.5}
                            strokeLinecap="round"
                          />
                        ) : null}
                      </>
                    )}

                    {/* Alis:
                        SAD = ujung dalam NAIK, ujung luar TURUN (/ \) -> y1 = browY - sign*5.5, y2 = browY + sign*5.5
                        FOCUSED = sedikit menukik tegas ke dalam (\ /) -> y1 = browY + sign*2.5, y2 = browY - sign*2.5
                    */}
                    {isSad ? (
                      <path
                        d={`M ${ex - er * 1.05} ${browY - sign * 5.5} Q ${ex} ${browY - 3} ${ex + er * 1.05} ${browY + sign * 5.5}`}
                        fill="none"
                        stroke={OUTLINE}
                        strokeWidth={4.6}
                        strokeLinecap="round"
                      />
                    ) : expression === "focused" ? (
                      <line
                        x1={ex - er}
                        y1={browY + sign * 2.5}
                        x2={ex + er}
                        y2={browY - sign * 2.5}
                        stroke={OUTLINE}
                        strokeWidth={4.6}
                        strokeLinecap="round"
                      />
                    ) : (
                      <path
                        d={`M ${ex - er} ${browY + 3} Q ${ex} ${browY - 5} ${ex + er} ${browY + 3}`}
                        fill="none"
                        stroke={OUTLINE}
                        strokeWidth={4.5}
                        strokeLinecap="round"
                      />
                    )}
                  </g>
                );
              })}

              {/* Hidung */}
              {spec.nose_style === "button" ? (
                <ellipse
                  cx={cx}
                  cy={headCy + headR * 0.22}
                  rx={headR * 0.08}
                  ry={headR * 0.06}
                  fill={rgb(skinDark, 0.8)}
                />
              ) : spec.nose_style === "long" ? (
                <path
                  d={`M ${cx + 2} ${headCy + headR * 0.12} Q ${cx + 8} ${headCy + headR * 0.24} ${cx - 2} ${headCy + headR * 0.28}`}
                  fill="none"
                  stroke={OUTLINE}
                  strokeWidth={3.5}
                  strokeLinecap="round"
                />
              ) : (
                <path
                  d={`M ${cx - 6} ${headCy + headR * 0.22} Q ${cx} ${headCy + headR * 0.29} ${cx + 6} ${headCy + headR * 0.22}`}
                  fill="none"
                  stroke={OUTLINE}
                  strokeWidth={3.5}
                  strokeLinecap="round"
                />
              )}

              {/* Kacamata */}
              {spec.glasses_style ? (
                <g fill="none" stroke={OUTLINE} strokeWidth={4.2}>
                  {[-1, 1].map((sign) => {
                    const gx = cx + sign * headR * 0.33;
                    const gr = headR * 0.24;
                    return spec.glasses_style === "square" ? (
                      <rect
                        key={sign}
                        x={gx - gr}
                        y={headCy + 2 - gr * 0.78}
                        width={gr * 2}
                        height={gr * 1.56}
                        rx={8}
                      />
                    ) : (
                      <circle
                        key={sign}
                        cx={gx}
                        cy={headCy + 2}
                        r={gr * 0.92}
                      />
                    );
                  })}
                  <line
                    x1={cx - headR * 0.09}
                    y1={headCy + 2}
                    x2={cx + headR * 0.09}
                    y2={headCy + 2}
                  />
                </g>
              ) : null}

              {/* Mulut & Lip-Sync SESUAI EMOSI (saat sedih TIDAK pernah tersenyum!) */}
              {(() => {
                const my = headCy + headR * 0.49;
                const mw = headR * 0.24;

                if (isSad) {
                  if (mouthState === "wide") {
                    // Mulut terbuka cemas/sedih: lengkung ke bawah, bukan senyum!
                    return (
                      <path
                        d={`M ${cx - mw * 0.72} ${my + 8} Q ${cx} ${my - 10} ${cx + mw * 0.72} ${my + 8} Q ${cx} ${my + 13} ${cx - mw * 0.72} ${my + 8} Z`}
                        fill="#7a2c34"
                        stroke={OUTLINE}
                        strokeWidth={4}
                        strokeLinejoin="round"
                      />
                    );
                  }
                  if (mouthState === "small") {
                    return (
                      <ellipse
                        cx={cx}
                        cy={my + 4}
                        rx={mw * 0.36}
                        ry={mw * (0.1 + 0.36 * mouthOpen)}
                        fill="#7a2c34"
                        stroke={OUTLINE}
                        strokeWidth={3.8}
                      />
                    );
                  }
                  return (
                    <path
                      d={`M ${cx - mw * 0.72} ${my + 8} Q ${cx} ${my - 6} ${cx + mw * 0.72} ${my + 8}`}
                      fill="none"
                      stroke={OUTLINE}
                      strokeWidth={4.8}
                      strokeLinecap="round"
                    />
                  );
                }

                if (mouthState === "wide") {
                  if (expression === "happy" || expression === "warm") {
                    return (
                      <g>
                        <path
                          d={`M ${cx - mw * 0.92} ${my - 3} Q ${cx} ${my + mw * 1.15} ${cx + mw * 0.92} ${my - 3} Z`}
                          fill="#943038"
                          stroke={OUTLINE}
                          strokeWidth={4}
                          strokeLinejoin="round"
                        />
                        <ellipse
                          cx={cx}
                          cy={my + mw * 0.36}
                          rx={mw * 0.45}
                          ry={mw * 0.2}
                          fill="#e87272"
                        />
                      </g>
                    );
                  }
                  // Bicara fokus/normal: oval tegas, bukan senyum lebar
                  return (
                    <ellipse
                      cx={cx}
                      cy={my + 2}
                      rx={mw * 0.56}
                      ry={mw * (0.28 + 0.22 * mouthOpen)}
                      fill="#8a2e36"
                      stroke={OUTLINE}
                      strokeWidth={4}
                    />
                  );
                }

                if (mouthState === "small") {
                  return (
                    <ellipse
                      cx={cx}
                      cy={my + 2}
                      rx={mw * (0.38 + 0.18 * mouthOpen)}
                      ry={mw * (0.12 + 0.45 * mouthOpen)}
                      fill="#8a2e36"
                      stroke={OUTLINE}
                      strokeWidth={3.8}
                    />
                  );
                }

                if (expression === "focused" || isSleeping) {
                  return (
                    <line
                      x1={cx - mw * 0.5}
                      y1={my + 2}
                      x2={cx + mw * 0.5}
                      y2={my + 2}
                      stroke={OUTLINE}
                      strokeWidth={4.5}
                      strokeLinecap="round"
                    />
                  );
                }

                if (expression === "normal") {
                  return (
                    <path
                      d={`M ${cx - mw * 0.58} ${my + 1} Q ${cx} ${my + 6} ${cx + mw * 0.58} ${my + 1}`}
                      fill="none"
                      stroke={OUTLINE}
                      strokeWidth={4.5}
                      strokeLinecap="round"
                    />
                  );
                }

                return (
                  <path
                    d={`M ${cx - mw * 0.78} ${my - 2} Q ${cx} ${my + mw * 0.52} ${cx + mw * 0.78} ${my - 2}`}
                    fill="none"
                    stroke={OUTLINE}
                    strokeWidth={4.8}
                    strokeLinecap="round"
                  />
                );
              })()}

              {/* Kumis / Jenggot */}
              {spec.facial_hair === "mustache_thick" ? (
                <rect
                  x={cx - headR * 0.34}
                  y={headCy + headR * 0.34}
                  width={headR * 0.68}
                  height={headR * 0.16}
                  rx={8}
                  fill={rgb(spec.hair_color)}
                  stroke={OUTLINE}
                  strokeWidth={3.5}
                />
              ) : spec.facial_hair === "mustache_thin" ? (
                <path
                  d={`M ${cx - headR * 0.28} ${headCy + headR * 0.42} Q ${cx} ${headCy + headR * 0.3} ${cx + headR * 0.28} ${headCy + headR * 0.42}`}
                  fill="none"
                  stroke={rgb(spec.hair_color)}
                  strokeWidth={7}
                  strokeLinecap="round"
                />
              ) : spec.facial_hair === "goatee" ? (
                <g>
                  <path
                    d={`M ${cx - headR * 0.26} ${headCy + headR * 0.42} Q ${cx} ${headCy + headR * 0.31} ${cx + headR * 0.26} ${headCy + headR * 0.42}`}
                    fill="none"
                    stroke={rgb(spec.hair_color)}
                    strokeWidth={6}
                    strokeLinecap="round"
                  />
                  <path
                    d={`M ${cx - headR * 0.26} ${headCy + headR * 0.64} Q ${cx} ${headCy + headR * 1.04} ${cx + headR * 0.26} ${headCy + headR * 0.64} Z`}
                    fill={rgb(spec.hair_color)}
                    stroke={OUTLINE}
                    strokeWidth={3.5}
                  />
                </g>
              ) : null}

              {/* Helai rambut samping wajah untuk tokoh perempuan */}
              {isFemale && spec.hair_style !== "hijab" ? (
                <g fill={`url(#${uid}-hair)`} stroke={OUTLINE} strokeWidth={4.5} strokeLinejoin="round">
                  <path
                    d={`M ${cx - headR * 1.02} ${headCy - headR * 0.3} Q ${cx - headR * 1.08} ${headCy + headR * 0.45} ${cx - headR * 0.8} ${headCy + headR * 0.72} Q ${cx - headR * 0.82} ${headCy + headR * 0.1} ${cx - headR * 0.62} ${headCy - headR * 0.42} Z`}
                  />
                  <path
                    d={`M ${cx + headR * 1.02} ${headCy - headR * 0.3} Q ${cx + headR * 1.08} ${headCy + headR * 0.45} ${cx + headR * 0.8} ${headCy + headR * 0.72} Q ${cx + headR * 0.82} ${headCy + headR * 0.1} ${cx + headR * 0.62} ${headCy - headR * 0.42} Z`}
                  />
                </g>
              ) : null}

              {/* Rambut depan / Hijab depan */}
              {spec.hair_style === "hijab" ? (
                <path
                  d={`M ${cx - headR * 1.1} ${headCy - headR * 0.32} A ${headR * 1.12} ${headR * 0.92} 0 0 1 ${cx + headR * 1.1} ${headCy - headR * 0.32} Q ${cx} ${headCy - headR * 0.56} ${cx - headR * 1.1} ${headCy - headR * 0.32} Z`}
                  fill={rgb(spec.hijab_color ?? [168, 122, 114])}
                  stroke={OUTLINE}
                  strokeWidth={5.5}
                  strokeLinejoin="round"
                />
              ) : spec.hair_style === "curly" ? (
                <g
                  fill={`url(#${uid}-hair)`}
                  stroke={OUTLINE}
                  strokeWidth={5}
                >
                  {[
                    [-0.76, -0.58, 0.34],
                    [-0.4, -0.84, 0.38],
                    [0.0, -0.92, 0.4],
                    [0.4, -0.84, 0.38],
                    [0.76, -0.58, 0.34],
                  ].map(([ox, oy, rr], idx) => (
                    <circle
                      key={idx}
                      cx={cx + headR * ox}
                      cy={headCy + headR * oy}
                      r={headR * rr}
                    />
                  ))}
                </g>
              ) : spec.hair_style === "balding" ? (
                <g
                  fill={`url(#${uid}-hair)`}
                  stroke={OUTLINE}
                  strokeWidth={4.5}
                >
                  <ellipse
                    cx={cx - headR * 0.84}
                    cy={headCy - headR * 0.26}
                    rx={headR * 0.22}
                    ry={headR * 0.24}
                  />
                  <ellipse
                    cx={cx + headR * 0.84}
                    cy={headCy - headR * 0.26}
                    rx={headR * 0.22}
                    ry={headR * 0.24}
                  />
                </g>
              ) : spec.hair_style === "messy" ? (
                <path
                  d={`M ${cx - headR * 1.03} ${headCy - headR * 0.28}
                      A ${headR * 1.04} ${headR * 0.92} 0 0 1 ${cx - headR * 0.38} ${headCy - headR * 1.0}
                      L ${cx - headR * 0.14} ${headCy - headR * 1.24}
                      L ${cx + headR * 0.14} ${headCy - headR * 0.98}
                      L ${cx + headR * 0.48} ${headCy - headR * 1.18}
                      L ${cx + headR * 0.72} ${headCy - headR * 0.86}
                      A ${headR * 1.04} ${headR * 0.92} 0 0 1 ${cx + headR * 1.03} ${headCy - headR * 0.28}
                      Q ${cx + headR * 0.35} ${headCy - headR * 0.44} ${cx - headR * 0.1} ${headCy - headR * 0.26}
                      Q ${cx - headR * 0.6} ${headCy - headR * 0.3} ${cx - headR * 1.03} ${headCy - headR * 0.28} Z`}
                  fill={`url(#${uid}-hair)`}
                  stroke={OUTLINE}
                  strokeWidth={5.5}
                  strokeLinejoin="round"
                />
              ) : (
                <path
                  d={`M ${cx - headR * 1.02} ${headCy - headR * 0.26}
                      A ${headR * 1.03} ${headR * 0.92} 0 0 1 ${cx + headR * 1.02} ${headCy - headR * 0.26}
                      Q ${cx} ${headCy - headR * 0.54} ${cx - headR * 1.02} ${headCy - headR * 0.26} Z`}
                  fill={`url(#${uid}-hair)`}
                  stroke={OUTLINE}
                  strokeWidth={5.5}
                  strokeLinejoin="round"
                />
              )}

              {/* Penutup kepala */}
              {spec.headwear === "peci" ? (
                <rect
                  x={cx - headR * 0.78}
                  y={headCy - headR * 1.36}
                  width={headR * 1.56}
                  height={headR * 0.68}
                  rx={16}
                  fill="#242428"
                  stroke={OUTLINE}
                  strokeWidth={5}
                />
              ) : spec.headwear === "cap" ? (
                <g
                  fill={rgb(spec.accent_color)}
                  stroke={OUTLINE}
                  strokeWidth={5}
                >
                  <path
                    d={`M ${cx - headR * 0.94} ${headCy - headR * 0.64} A ${headR * 0.94} ${headR * 0.62} 0 0 1 ${cx + headR * 0.94} ${headCy - headR * 0.64} Z`}
                  />
                  <rect
                    x={cx - headR * 0.25}
                    y={headCy - headR * 0.78}
                    width={headR * 1.5}
                    height={headR * 0.24}
                    rx={10}
                  />
                </g>
              ) : spec.headwear === "headband" ? (
                <rect
                  x={cx - headR * 0.96}
                  y={headCy - headR * 0.72}
                  width={headR * 1.92}
                  height={headR * 0.24}
                  rx={10}
                  fill={rgb(spec.accent_color)}
                  stroke={OUTLINE}
                  strokeWidth={4.5}
                />
              ) : null}
            </g>
          </g>
        </g>
      </g>
    </svg>
  );
};
