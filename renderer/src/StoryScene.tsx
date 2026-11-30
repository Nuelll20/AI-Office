import React, { useId } from "react";
import {
  AbsoluteFill,
  Easing,
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Audio } from "@remotion/media";
import {
  ACTOR_VIEWBOX_H,
  ACTOR_VIEWBOX_W,
  Actor,
  type ActorExpression,
  WALK_OMEGA,
  getActorMetrics,
  getWalkGroundSpeed,
} from "./Actor";
import { StorybookScene } from "./StorybookScene";
import type { SceneBundle, SubtitleCue } from "./types";

const SAD_PATTERN =
  /sedih|ragu|lesu|kecewa|rendah|maaf|gagal|ejek|usang|sulit|berat|takut|khawatir|cemas|murung|menyesal|belum bisa|tidak mampu|lelah|letih|tertekan|malu|prihatin/;
const HAPPY_TEARS_PATTERN = /menangis haru|air mata.*berbuah manis|haru.*bangga|bersyukur dan bangga/;
const RESILIENT_PATTERN =
  /tidak pernah surut|pantang menyerah|tetap melangkah|tidak menyerah|terus berjuang|pasti bisa/;
const HAPPY_PATTERN =
  /berhasil|lulus|bangga|bahagia|senang|gembira|syukur|juara|hebat|berbinar|lega|berseri/;
const WARM_PATTERN =
  /tidak apa-apa|terima kasih|kasih|hangat|menenangkan|tulus|lembut|haru|senyum|gigih|semangat|jangan menyerah|pasti bisa/;
const FOCUSED_PATTERN = /fokus|tekad|konsentrasi|serius|tegas|tenang|teliti|tegap/;

const resolveExpression = (
  actorExpr: string,
  pose: string,
  activeLineText: string,
  activeSpeaker: string | null,
  isSpeaking: boolean,
  isSleeping: boolean,
): ActorExpression => {
  if (isSleeping || pose === "sleep") return "sleep";

  const lineLow = (activeLineText || "").toLowerCase();
  const exprLow = (actorExpr || "").toLowerCase();
  const isNarratorLine = activeSpeaker === null && Boolean(lineLow);

  // "Menangis haru" / "bersyukur dan bangga" adalah ekspresi BAHAGIA/HARU, bukan sedih!
  if (HAPPY_TEARS_PATTERN.test(exprLow) || HAPPY_TEARS_PATTERN.test(lineLow)) {
    return "happy";
  }

  // 1. Jika tokoh sedang mengucapkan kalimat sendiri, ekspresi mengikuti emosi kalimatnya
  if (isSpeaking && lineLow) {
    if (SAD_PATTERN.test(lineLow) && !RESILIENT_PATTERN.test(lineLow)) {
      return "sad";
    }
    if (HAPPY_PATTERN.test(lineLow)) return "happy";
    if (WARM_PATTERN.test(lineLow)) return "warm";
  }

  // 2. Jika pose atau deskripsi adegan memang sedih/lesu/lelah
  if (pose === "sad" || SAD_PATTERN.test(exprLow)) {
    if (isSpeaking && WARM_PATTERN.test(lineLow)) return "warm";
    return "sad";
  }

  // 3. Jika mendengarkan kalimat sedih dari lawan bicara (bukan kalimat narator yang justru memuji keteguhan!)
  if (
    !isSpeaking &&
    lineLow &&
    SAD_PATTERN.test(lineLow) &&
    !(isNarratorLine && RESILIENT_PATTERN.test(lineLow))
  ) {
    return WARM_PATTERN.test(exprLow) ? "warm" : "sad";
  }

  if (HAPPY_PATTERN.test(exprLow)) return "happy";
  if (FOCUSED_PATTERN.test(exprLow)) return "focused";
  if (WARM_PATTERN.test(exprLow)) return "warm";
  return "normal";
};

const SubtitleOverlay: React.FC<{
  readonly cues: readonly SubtitleCue[];
}> = ({ cues }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const active = cues.find((c) => t >= c.start && t <= c.end);
  if (!active || !active.text) return null;

  return (
    <div
      style={{
        position: "absolute",
        left: 64,
        right: 64,
        bottom: 18,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        pointerEvents: "none",
      }}
    >
      <div style={{ position: "relative", maxWidth: "100%" }}>
        {active.speaker_label ? (
          <div
            style={{
              position: "absolute",
              top: -30,
              left: 22,
              backgroundColor: "#e8a258",
              color: "#261a14",
              border: "3px solid #2c221e",
              borderRadius: 12,
              padding: "2px 16px",
              fontSize: 22,
              fontWeight: 800,
              fontFamily: "Segoe UI, Arial, sans-serif",
              boxShadow: "0 4px 10px rgba(0,0,0,0.28)",
            }}
          >
            {active.speaker_label}
          </div>
        ) : null}
        <div
          style={{
            backgroundColor: "rgba(32, 23, 19, 0.9)",
            border: "3px solid rgba(236, 194, 130, 0.72)",
            borderRadius: 20,
            padding: "13px 26px",
            color: "#fcf6ec",
            fontSize: 32,
            lineHeight: 1.26,
            fontWeight: 700,
            textAlign: "center",
            fontFamily: "Segoe UI, Arial, sans-serif",
            boxShadow: "0 10px 28px rgba(0,0,0,0.38)",
          }}
        >
          {active.text}
        </div>
      </div>
    </div>
  );
};

/**
 * Interior ruangan kayu hangat 2.5D dengan jendela beranimasi (hujan malam / langit pagi)
 * dan rak buku, dipakai otomatis ketika latar ComfyUI untuk lokasi rumah masih eksterior.
 */
const IndoorRoomBackdrop: React.FC<{
  readonly lightingMode: SceneBundle["lighting_mode"];
  readonly isSeatedDesk: boolean;
}> = ({ lightingMode, isSeatedDesk }) => {
  const frame = useCurrentFrame();
  const safeId = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const isNight = lightingMode === "night" || lightingMode === "dark";
  const isDusk = lightingMode === "dusk";

  const wallTop = isNight ? "#3f2b20" : isDusk ? "#7a523a" : "#9c6d49";
  const wallBot = isNight ? "#261812" : isDusk ? "#523424" : "#744c30";
  const skyTop = isNight ? "#121a30" : isDusk ? "#8c5258" : "#8ec5e8";
  const skyBot = isNight ? "#243452" : isDusk ? "#df9264" : "#d8eef8";

  return (
    <svg
      width={1080}
      height={1920}
      viewBox="0 0 1080 1920"
      style={{ position: "absolute", inset: 0 }}
    >
      <defs>
        <linearGradient id={`wall-${safeId}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={wallTop} />
          <stop offset="100%" stopColor={wallBot} />
        </linearGradient>
        <linearGradient id={`sky-${safeId}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={skyTop} />
          <stop offset="100%" stopColor={skyBot} />
        </linearGradient>
        <linearGradient id={`floor-${safeId}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={isNight ? "#422a1c" : "#845736"} />
          <stop offset="100%" stopColor={isNight ? "#25160e" : "#5a3922"} />
        </linearGradient>
        <clipPath id={`win-clip-${safeId}`}>
          <rect x={118} y={320} width={356} height={410} rx={10} />
        </clipPath>
      </defs>

      {/* Dinding kayu dalam rumah */}
      <rect x={0} y={0} width={1080} height={1920} fill={`url(#wall-${safeId})`} />
      {/* Garis papan kayu horizontal dinding */}
      {[120, 260, 400, 540, 680, 820, 960, 1100, 1240, 1380].map((y) => (
        <line
          key={y}
          x1={0}
          y1={y}
          x2={1080}
          y2={y}
          stroke="rgba(22, 12, 8, 0.28)"
          strokeWidth={5}
        />
      ))}
      {/* Tiang kayu sudut dinding agar terasa ruang 3D */}
      <rect x={0} y={0} width={54} height={1920} fill="rgba(28, 16, 10, 0.45)" />
      <rect x={1026} y={0} width={54} height={1920} fill="rgba(28, 16, 10, 0.45)" />

      {/* Jendela rumah: melihat langit luar & hujan malam dari DALAM rumah */}
      <rect
        x={104}
        y={306}
        width={384}
        height={438}
        rx={16}
        fill={isNight ? "#4f3422" : "#6c452b"}
        stroke="#241812"
        strokeWidth={6}
      />
      <rect
        x={118}
        y={320}
        width={356}
        height={410}
        rx={10}
        fill={`url(#sky-${safeId})`}
      />
      <g clipPath={`url(#win-clip-${safeId})`}>
        {isNight ? (
          <>
            {/* Bulan sabit lembut di luar jendela */}
            <circle cx={386} cy={412} r={34} fill="#f7e7b4" opacity={0.85} />
            <circle cx={400} cy={404} r={30} fill={skyTop} />
            {/* Siluet pohon luar jendela */}
            <ellipse cx={210} cy={710} rx={120} ry={78} fill="#182236" />
            <ellipse cx={380} cy={730} rx={130} ry={82} fill="#141c2d" />
            {/* Rintik hujan lembut di luar kaca jendela */}
            {Array.from({ length: 14 }).map((_, i) => {
              const rx = 135 + ((i * 37) % 320);
              const ry = 310 + ((frame * 11 + i * 73) % 440);
              return (
                <line
                  key={i}
                  x1={rx}
                  y1={ry}
                  x2={rx - 7}
                  y2={ry + 36}
                  stroke="rgba(195, 218, 245, 0.42)"
                  strokeWidth={2.5}
                  strokeLinecap="round"
                />
              );
            })}
          </>
        ) : (
          <>
            {/* Awan & siluet pepohonan pagi/sore di luar jendela */}
            <ellipse cx={230} cy={430} rx={68} ry={28} fill="rgba(255,252,244,0.72)" />
            <ellipse cx={370} cy={470} rx={58} ry={22} fill="rgba(255,252,244,0.65)" />
            <ellipse cx={220} cy={720} rx={130} ry={74} fill="#5c8452" />
            <ellipse cx={395} cy={735} rx={120} ry={70} fill="#4d7244" />
          </>
        )}
      </g>
      {/* Palang kusen jendela */}
      <line x1={296} y1={320} x2={296} y2={730} stroke="#3c2619" strokeWidth={12} />
      <line x1={118} y1={525} x2={474} y2={525} stroke="#3c2619" strokeWidth={12} />
      <rect x={92} y={736} width={408} height={24} rx={6} fill={isNight ? "#5d3e2a" : "#7e5234"} stroke="#241812" strokeWidth={5} />

      {/* Rak buku kayu di dinding kanan */}
      <rect x={615} y={470} width={340} height={24} rx={6} fill={isNight ? "#5d3e2a" : "#805336"} stroke="#241812" strokeWidth={5} />
      {/* Buku-buku berdiri di rak */}
      <rect x={645} y={372} width={34} height={98} rx={4} fill="#9e4d42" stroke="#241812" strokeWidth={4} />
      <rect x={682} y={386} width={30} height={84} rx={4} fill="#4c6e8e" stroke="#241812" strokeWidth={4} />
      <rect x={716} y={364} width={36} height={106} rx={4} fill="#c49448" stroke="#241812" strokeWidth={4} />
      <rect x={755} y={392} width={28} height={78} rx={4} fill="#5d7c58" stroke="#241812" strokeWidth={4} />
      {/* Bingkai foto/sketsa kecil di dinding */}
      <rect x={832} y={348} width={96} height={122} rx={8} fill="#724a30" stroke="#241812" strokeWidth={5} />
      <rect x={846} y={362} width={68} height={94} rx={4} fill={isNight ? "#c8bba2" : "#efe5d2"} />
      <rect x={858} y={406} width={16} height={38} fill="#9ab2c8" />
      <rect x={878} y={390} width={22} height={54} fill="#7e9cb8" />

      {/* Lantai kayu dalam ruangan bila berdiri (tidak tertutup meja) */}
      {!isSeatedDesk ? (
        <g>
          <rect
            x={0}
            y={1490}
            width={1080}
            height={430}
            fill={`url(#floor-${safeId})`}
            stroke="#241812"
            strokeWidth={5}
          />
          <line x1={0} y1={1590} x2={1080} y2={1590} stroke="rgba(22,12,8,0.28)" strokeWidth={4} />
          <line x1={0} y1={1710} x2={1080} y2={1710} stroke="rgba(22,12,8,0.28)" strokeWidth={4} />
        </g>
      ) : null}
    </svg>
  );
};

/**
 * Lapisan paralaks depan + partikel debu jalan + kepulan debu langkah
 * sehingga adegan berjalan terasa kamera benar-benar bergerak menyusuri jalan!
 */
/** Hash deterministik kecil agar batu/rumput yang sama selalu muncul di posisi dunia yang sama. */
const hash01 = (n: number) => {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};

export const WALK_GROUND_Y = 1610;
export const WALK_ACTOR_X = 450;

/**
 * Dunia side-scrolling untuk adegan berjalan: kamera MENGIKUTI tokoh.
 * - Latar ComfyUI (rumah, tembok, pohon) bergeser ke kiri (paralaks 0.5x).
 * - Jalan berbatu bergeser PERSIS secepat sapuan kaki tumpu (1.0x) -> sepatu menapak, tidak meluncur.
 * - Rumput & kerikil depan bergeser lebih cepat (1.4x) untuk kedalaman.
 */
const WalkingWorld: React.FC<{
  readonly backgroundFile: string | null;
  readonly groundSpeed: number;
  readonly lightingMode: SceneBundle["lighting_mode"];
}> = ({ backgroundFile, groundSpeed, lightingMode }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const isDark = lightingMode === "night" || lightingMode === "dark";

  const tileW = 1080;
  const bgShift = groundSpeed * 0.5 * t;
  const roadShift = groundSpeed * t;
  const fgShift = groundSpeed * 1.4 * t;

  const firstTile = Math.floor(bgShift / tileW);
  const tiles = [firstTile, firstTile + 1, firstTile + 2];

  const stoneSpacing = 150;
  const firstStone = Math.floor(roadShift / stoneSpacing) - 1;
  const stoneIdx = Array.from({ length: 11 }, (_, i) => firstStone + i);

  const tuftSpacing = 420;
  const firstTuft = Math.floor(fgShift / tuftSpacing) - 1;
  const tuftIdx = Array.from({ length: 5 }, (_, i) => firstTuft + i);

  const roadTop = isDark ? "#4e4036" : "#b79a7a";
  const roadBot = isDark ? "#3a2f28" : "#9c7f62";
  const stoneFill = isDark ? "#6a5a4c" : "#d2b694";
  const stoneShade = isDark ? "#3c3028" : "#8c6e52";

  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      {/* Lapisan tengah: latar ComfyUI bersambung (cermin bergantian agar tanpa sambungan) */}
      {backgroundFile
        ? tiles.map((i) => (
            <Img
              key={i}
              src={staticFile(backgroundFile)}
              style={{
                position: "absolute",
                top: 0,
                left: Math.round(i * tileW - bgShift),
                width: tileW,
                height: 1920,
                objectFit: "cover",
                transform: Math.abs(i) % 2 === 1 ? "scaleX(-1)" : undefined,
              }}
            />
          ))
        : null}

      <svg
        width={1080}
        height={1920}
        viewBox="0 0 1080 1920"
        style={{ position: "absolute", inset: 0 }}
      >
        <defs>
          <linearGradient id="walk-road" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={roadTop} stopOpacity={0} />
            <stop offset="18%" stopColor={roadTop} stopOpacity={0.96} />
            <stop offset="100%" stopColor={roadBot} stopOpacity={1} />
          </linearGradient>
        </defs>

        {/* Jalan tanah/batu tempat tokoh menapak */}
        <rect x={0} y={1485} width={1080} height={435} fill="url(#walk-road)" />

        {/* Batu jalan bergeser sinkron dengan langkah kaki */}
        {stoneIdx.map((k) => {
          const baseX = k * stoneSpacing - roadShift;
          return [0, 1, 2].map((row) => {
            const h = hash01(k * 3 + row);
            const y = [1565, 1632, 1735][row];
            const w = [64, 84, 110][row] * (0.8 + h * 0.4);
            const ht = [16, 22, 30][row] * (0.8 + h * 0.3);
            const x = baseX + (row % 2) * (stoneSpacing / 2) + h * 30;
            return (
              <g key={`${k}-${row}`}>
                <ellipse cx={x} cy={y + ht * 0.35} rx={w / 2} ry={ht / 2} fill={stoneShade} opacity={0.55} />
                <ellipse cx={x} cy={y} rx={w / 2} ry={ht / 2} fill={stoneFill} stroke="rgba(44,30,22,0.55)" strokeWidth={3} />
              </g>
            );
          });
        })}

        {/* Rumput & kerikil latar depan (lebih cepat = lebih dekat ke kamera) */}
        {tuftIdx.map((k) => {
          const h = hash01(k * 7.3);
          const x = k * tuftSpacing - fgShift + h * 160;
          const y = 1905;
          const green = isDark ? "#2e4430" : "#5f8a48";
          const greenDark = isDark ? "#20321f" : "#46703a";
          return (
            <g key={`tuft-${k}`}>
              <path
                d={`M ${x - 46} ${y} Q ${x - 38} ${y - 70} ${x - 18} ${y - 92} Q ${x - 14} ${y - 40} ${x - 4} ${y} Z`}
                fill={greenDark}
              />
              <path
                d={`M ${x - 20} ${y} Q ${x} ${y - 110} ${x + 14} ${y - 128} Q ${x + 16} ${y - 52} ${x + 26} ${y} Z`}
                fill={green}
              />
              <path
                d={`M ${x + 10} ${y} Q ${x + 34} ${y - 64} ${x + 58} ${y - 80} Q ${x + 46} ${y - 30} ${x + 50} ${y} Z`}
                fill={greenDark}
              />
              <ellipse cx={x + 96} cy={y - 8} rx={22 + h * 10} ry={12} fill={stoneFill} stroke="rgba(44,30,22,0.6)" strokeWidth={3} />
            </g>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};

/** Kepulan debu kecil di tumit setiap kali kaki menapak (2 langkah per siklus jalan). */
const FootDust: React.FC<{
  readonly actorX: number;
  readonly groundY: number;
}> = ({ actorX, groundY }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const stepCycle = ((frame / fps) * (WALK_OMEGA / Math.PI)) % 1;
  return (
    <svg
      width={1080}
      height={1920}
      viewBox="0 0 1080 1920"
      style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
    >
      <g opacity={interpolate(stepCycle, [0, 0.2, 0.7, 1], [0.5, 0.35, 0, 0])}>
        <circle
          cx={actorX - 30 - stepCycle * 60}
          cy={groundY - 6 - stepCycle * 14}
          r={12 + stepCycle * 16}
          fill="rgba(232, 206, 174, 0.55)"
        />
        <circle
          cx={actorX - 52 - stepCycle * 80}
          cy={groundY - 2 - stepCycle * 8}
          r={8 + stepCycle * 12}
          fill="rgba(232, 206, 174, 0.4)"
        />
      </g>
    </svg>
  );
};

const DESK_TOP_Y = 1320;

const DeskForeground: React.FC<{
  readonly lightingMode: SceneBundle["lighting_mode"];
}> = ({ lightingMode }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const safeId = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const isDark = lightingMode === "night" || lightingMode === "dark";
  const showLamp = isDark || lightingMode === "warm";
  const flicker = 0.92 + Math.sin((frame / fps) * 9.5) * 0.08;

  const topLight = isDark ? "#7c563a" : "#c89060";
  const topDark = isDark ? "#5c3d28" : "#9c6b42";
  const frontTop = isDark ? "#4a3020" : "#805434";
  const frontBot = isDark ? "#2c1b12" : "#563620";

  return (
    <svg
      width={1080}
      height={1920}
      viewBox="0 0 1080 1920"
      style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
    >
      <defs>
        <linearGradient id={`desk-top-${safeId}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={topLight} />
          <stop offset="100%" stopColor={topDark} />
        </linearGradient>
        <linearGradient id={`desk-front-${safeId}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={frontTop} />
          <stop offset="100%" stopColor={frontBot} />
        </linearGradient>
        <radialGradient id={`lamp-glow-${safeId}`} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="rgba(255, 214, 118, 0.72)" />
          <stop offset="42%" stopColor="rgba(255, 180, 82, 0.24)" />
          <stop offset="100%" stopColor="rgba(255, 160, 60, 0)" />
        </radialGradient>
      </defs>

      {/* Permukaan atas meja kayu */}
      <rect
        x={-10}
        y={DESK_TOP_Y}
        width={1100}
        height={64}
        fill={`url(#desk-top-${safeId})`}
        stroke="#2c221e"
        strokeWidth={5}
      />
      <line
        x1={0}
        y1={DESK_TOP_Y + 6}
        x2={1080}
        y2={DESK_TOP_Y + 6}
        stroke="rgba(255, 224, 184, 0.28)"
        strokeWidth={4}
      />
      {/* Bagian depan meja */}
      <rect
        x={-10}
        y={DESK_TOP_Y + 64}
        width={1100}
        height={1920 - DESK_TOP_Y - 54}
        fill={`url(#desk-front-${safeId})`}
        stroke="#2c221e"
        strokeWidth={5}
      />
      <rect
        x={0}
        y={DESK_TOP_Y + 64}
        width={1080}
        height={24}
        fill="rgba(20, 12, 8, 0.34)"
      />
      <line
        x1={0}
        y1={DESK_TOP_Y + 180}
        x2={1080}
        y2={DESK_TOP_Y + 180}
        stroke="rgba(34, 20, 12, 0.28)"
        strokeWidth={4}
      />
      <line
        x1={0}
        y1={DESK_TOP_Y + 320}
        x2={1080}
        y2={DESK_TOP_Y + 320}
        stroke="rgba(34, 20, 12, 0.24)"
        strokeWidth={4}
      />

      {/* Buku catatan terbuka rapi di atas permukaan meja */}
      <ellipse
        cx={635}
        cy={DESK_TOP_Y + 36}
        rx={210}
        ry={16}
        fill="rgba(24, 14, 8, 0.35)"
      />
      <polygon
        points={`435,${DESK_TOP_Y + 34} 468,${DESK_TOP_Y - 12} 632,${DESK_TOP_Y - 4} 632,${DESK_TOP_Y + 38}`}
        fill={isDark ? "#e4d7be" : "#f7f0e0"}
        stroke="#2c221e"
        strokeWidth={4}
        strokeLinejoin="round"
      />
      <polygon
        points={`632,${DESK_TOP_Y - 4} 796,${DESK_TOP_Y - 12} 828,${DESK_TOP_Y + 34} 632,${DESK_TOP_Y + 38}`}
        fill={isDark ? "#ede1c8" : "#fcf7ea"}
        stroke="#2c221e"
        strokeWidth={4}
        strokeLinejoin="round"
      />
      <line
        x1={632}
        y1={DESK_TOP_Y - 4}
        x2={632}
        y2={DESK_TOP_Y + 38}
        stroke="#a4927a"
        strokeWidth={4}
      />

      {/* Pensil kecil tergeletak di kanan buku */}
      <line
        x1={848}
        y1={DESK_TOP_Y + 28}
        x2={936}
        y2={DESK_TOP_Y + 18}
        stroke="#2c221e"
        strokeWidth={12}
        strokeLinecap="round"
      />
      <line
        x1={850}
        y1={DESK_TOP_Y + 28}
        x2={934}
        y2={DESK_TOP_Y + 18}
        stroke="#eab342"
        strokeWidth={6}
        strokeLinecap="round"
      />

      {/* Lampu minyak / lampu meja interaktif menyala hangat di kiri meja */}
      {showLamp ? (
        <g>
          <circle
            cx={168}
            cy={DESK_TOP_Y - 78}
            r={isDark ? 340 : 210}
            fill={`url(#lamp-glow-${safeId})`}
            opacity={flicker * (isDark ? 0.95 : 0.45)}
          />
          {/* Alas kuningan lampu */}
          <ellipse
            cx={168}
            cy={DESK_TOP_Y + 24}
            rx={44}
            ry={14}
            fill="#b6803e"
            stroke="#2c221e"
            strokeWidth={4}
          />
          <path
            d={`M 136 ${DESK_TOP_Y + 22} Q 134 ${DESK_TOP_Y - 14} 152 ${DESK_TOP_Y - 26} L 184 ${DESK_TOP_Y - 26} Q 202 ${DESK_TOP_Y - 14} 200 ${DESK_TOP_Y + 22} Z`}
            fill="#d49b4e"
            stroke="#2c221e"
            strokeWidth={4}
          />
          {/* Semprong kaca lampu */}
          <path
            d={`M 148 ${DESK_TOP_Y - 26} Q 134 ${DESK_TOP_Y - 72} 150 ${DESK_TOP_Y - 122} L 186 ${DESK_TOP_Y - 122} Q 202 ${DESK_TOP_Y - 72} 188 ${DESK_TOP_Y - 26} Z`}
            fill="rgba(255, 240, 200, 0.35)"
            stroke="#2c221e"
            strokeWidth={3.5}
          />
          {/* Nyala api hangat bergetar pelan */}
          <path
            d={`M 168 ${DESK_TOP_Y - 46} Q ${156} ${DESK_TOP_Y - 70} ${168 + Math.sin(frame * 0.35) * 3} ${DESK_TOP_Y - 96 * (0.98 + 0.02 * flicker)} Q ${180} ${DESK_TOP_Y - 70} 168 ${DESK_TOP_Y - 46} Z`}
            fill="#ffbe42"
          />
          <ellipse
            cx={168}
            cy={DESK_TOP_Y - 62}
            rx={6}
            ry={13}
            fill="#fff4c4"
          />
        </g>
      ) : null}
    </svg>
  );
};

const NotebookInsertLayer: React.FC<{
  readonly progress: number;
  readonly actionText: string;
}> = ({ progress, actionText }) => {
  const isBuildings = /gedung|impian|menggambar|kota|menara/i.test(actionText);
  const p = Math.max(0, Math.min(1, progress));

  const b1 = Math.max(0, Math.min(1, (p - 0.1) / 0.25));
  const b2 = Math.max(0, Math.min(1, (p - 0.34) / 0.28));
  const b3 = Math.max(0, Math.min(1, (p - 0.6) / 0.24));
  const penX = isBuildings ? 660 + p * 210 : 590 + ((p * 4) % 1) * 280;
  const penY = isBuildings ? 1240 - b2 * 300 : 580 + Math.floor(p * 4) * 110;

  return (
    <AbsoluteFill style={{ backgroundColor: "#8b603e" }}>
      <svg width={1080} height={1920} viewBox="0 0 1080 1920">
        {[220, 420, 620, 820, 1020, 1220, 1420, 1620].map((y) => (
          <line
            key={y}
            x1={0}
            y1={y}
            x2={1080}
            y2={y}
            stroke="rgba(82,50,28,0.42)"
            strokeWidth={5}
          />
        ))}
        <rect
          x={106}
          y={448}
          width={896}
          height={996}
          rx={24}
          fill="rgba(34,20,10,0.36)"
        />
        <rect
          x={76}
          y={414}
          width={928}
          height={1028}
          rx={24}
          fill="#c47c52"
          stroke="#2c221e"
          strokeWidth={6}
        />
        <rect
          x={92}
          y={430}
          width={896}
          height={996}
          rx={14}
          fill="#fcf6e8"
          stroke="#2c221e"
          strokeWidth={5}
        />
        <line
          x1={540}
          y1={430}
          x2={540}
          y2={1426}
          stroke="#c6b69e"
          strokeWidth={6}
        />
        {Array.from({ length: 14 }).map((_, i) => {
          const ly = 510 + i * 62;
          return (
            <g key={i}>
              <line
                x1={126}
                y1={ly}
                x2={514}
                y2={ly}
                stroke="rgba(180,198,214,0.55)"
                strokeWidth={2}
              />
              <line
                x1={566}
                y1={ly}
                x2={954}
                y2={ly}
                stroke="rgba(180,198,214,0.55)"
                strokeWidth={2}
              />
            </g>
          );
        })}

        {isBuildings ? (
          <g>
            {[0, 1, 2, 3].map((i) => {
              const frac = Math.max(0, Math.min(1, (p - i * 0.08) / 0.16));
              return (
                <line
                  key={i}
                  x1={150}
                  y1={560 + i * 74}
                  x2={150 + 280 * frac * (i % 2 === 0 ? 1 : 0.72)}
                  y2={560 + i * 74}
                  stroke="#5d6474"
                  strokeWidth={6}
                  strokeLinecap="round"
                />
              );
            })}
            <line
              x1={575}
              y1={1310}
              x2={930}
              y2={1310}
              stroke="#383e4c"
              strokeWidth={6}
              strokeLinecap="round"
            />
            {b1 > 0 ? (
              <rect
                x={598}
                y={1310 - 250 * b1}
                width={88}
                height={250 * b1}
                fill="#e6eef7"
                stroke="#383e4c"
                strokeWidth={5}
              />
            ) : null}
            {b2 > 0 ? (
              <rect
                x={700}
                y={1310 - 400 * b2}
                width={116}
                height={400 * b2}
                fill="#e6eef7"
                stroke="#383e4c"
                strokeWidth={5}
              />
            ) : null}
            {b3 > 0 ? (
              <rect
                x={830}
                y={1310 - 300 * b3}
                width={84}
                height={300 * b3}
                fill="#e6eef7"
                stroke="#383e4c"
                strokeWidth={5}
              />
            ) : null}
            {p > 0.78 ? (
              <circle
                cx={885}
                cy={550}
                r={34 * Math.min(1, (p - 0.78) / 0.22)}
                fill="#f8c65c"
                stroke="#383e4c"
                strokeWidth={4}
              />
            ) : null}
          </g>
        ) : (
          <g>
            {[0, 1, 2, 3, 4].map((i) => {
              const frac = Math.max(0, Math.min(1, (p - i * 0.16) / 0.18));
              return frac > 0 ? (
                <line
                  key={i}
                  x1={585}
                  y1={560 + i * 110}
                  x2={585 + 310 * frac}
                  y2={560 + i * 110}
                  stroke="#383e4c"
                  strokeWidth={7}
                  strokeLinecap="round"
                />
              ) : null;
            })}
          </g>
        )}

        <g transform={`translate(${penX}, ${penY}) rotate(-38)`}>
          <line
            x1={0}
            y1={0}
            x2={220}
            y2={0}
            stroke="#2c221e"
            strokeWidth={28}
            strokeLinecap="round"
          />
          <line
            x1={0}
            y1={0}
            x2={220}
            y2={0}
            stroke="#eeba4c"
            strokeWidth={18}
            strokeLinecap="round"
          />
          <circle cx={0} cy={0} r={6} fill="#302c2e" />
        </g>
      </svg>
    </AbsoluteFill>
  );
};

export const StoryScene: React.FC<{
  readonly scene: SceneBundle;
  readonly storyTitle?: string;
}> = ({ scene, storyTitle }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  // Opsi 1 (Animated Storybook 3D Clay): jika scene sudah memiliki keyframe shot ComfyUI,
  // langsung tampilkan StorybookScene sinematik tanpa overlay boneka 2D!
  if (scene.shots && scene.shots.length > 0) {
    return <StorybookScene scene={scene} storyTitle={storyTitle} />;
  }

  const t = frame / fps;

  // RMS suara dengan noise-gate ketat agar mulut tidak komat-kamit saat jeda/hening
  const rawRms = (idx: number) =>
    idx >= 0 && idx < scene.rms.length ? scene.rms[idx] : 0;
  const instantRms = rawRms(frame - 1) * 0.3 + rawRms(frame) * 0.7;
  const gatedRms = instantRms < 0.016 ? 0 : instantRms - 0.012;
  const speechLevel = Math.min(1, gatedRms / 0.095);

  const activeSubtitle =
    scene.subtitles.find((c) => t >= c.start && t <= c.end) ?? null;
  const hasVisibleSubtitle = Boolean(
    activeSubtitle && activeSubtitle.text.trim(),
  );

  const activeLine =
    scene.lines.find((ln) => t >= ln.start && t <= ln.end) ?? null;
  const activeSpeaker = activeLine?.speaker ?? null;
  const activeLineText = activeSubtitle?.text || activeLine?.text || "";
  const lineStartFrame = activeLine ? Math.round(activeLine.start * fps) : 0;

  // Insert buku HANYA muncul kalau scene memang aksi menggambar/menulis (bukan tidur!)
  const insertStart = Math.round(fps * 1.6);
  const insertEnd = Math.min(
    durationInFrames - Math.round(fps * 2.4),
    Math.round(fps * 4.4),
  );
  const isInsertActive =
    scene.show_notebook_insert &&
    !scene.is_sleeping &&
    insertEnd > insertStart + fps &&
    frame >= insertStart &&
    frame < insertEnd;

  const walkProgress = Math.max(
    0,
    Math.min(1, frame / Math.max(1, durationInFrames - 1)),
  );

  // Kamera tenang untuk dialog/duduk (untuk jalan menggunakan WalkingWorld side-scrolling!)
  const bgZoom = scene.is_walking
    ? 1.0
    : scene.camera_motion === "push_in"
      ? interpolate(frame, [0, durationInFrames], [1.0, 1.05], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
          easing: Easing.bezier(0.25, 0.1, 0.25, 1),
        })
      : 1.02;

  const bgPanX = scene.is_walking
    ? 0
    : scene.camera_motion === "pan_left"
      ? interpolate(frame, [0, durationInFrames], [18, -18], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : scene.camera_motion === "pan_right"
        ? interpolate(frame, [0, durationInFrames], [-18, 18], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          })
        : 0;

  const lightingTint: Record<SceneBundle["lighting_mode"], string> = {
    warm: "rgba(255, 200, 118, 0.12)",
    day: "rgba(255, 250, 236, 0.04)",
    dusk: "rgba(204, 118, 92, 0.16)",
    night: "rgba(18, 28, 58, 0.36)",
    dark: "rgba(16, 18, 34, 0.44)",
  };

  // Gunakan interior ruangan hangat 2.5D bila scene berada di dalam rumah namun latar ComfyUI masih eksterior!
  const useBuiltInInterior =
    scene.is_indoor && scene.background_is_interior === false;

  // Latar bangunan fasad penuh (seperti toko/warung/kios) memiliki garis trotoar sangat rendah (y~1815).
  // Geser latar sedikit ke atas (-135px) dan sambung trotoar di bawahnya agar pintu berada di atas lantai
  // dan kaki tokoh benar-benar menapak di atas trotoar (sejajar ember/tong di kiri-kanan pintu).
  const isLowFloorFacade =
    !scene.is_seated_desk &&
    !scene.is_walking &&
    !useBuiltInInterior &&
    /toko|warung|kios|ruko|etalase/i.test(
      `${scene.background_file ?? ""} ${scene.action}`,
    );
  const bgOffsetY = isLowFloorFacade ? -135 : 0;

  const primaryWalkActor = scene.actors[0];
  const walkAgeScale =
    primaryWalkActor &&
    primaryWalkActor.spec.species === "humanoid" &&
    primaryWalkActor.spec.age === "child"
      ? 0.88
      : 1.0;
  const walkActorH = Math.round(740 * walkAgeScale);
  const walkGroundSpeed = primaryWalkActor
    ? getWalkGroundSpeed(primaryWalkActor.spec, walkActorH)
    : 220;
  const walkActorX = interpolate(walkProgress, [0, 1], [430, 510]);
  const walkGroundY = WALK_GROUND_Y;

  return (
    <AbsoluteFill style={{ backgroundColor: "#1f1814", overflow: "hidden" }}>
      {scene.audio_file ? <Audio src={staticFile(scene.audio_file)} /> : null}

      {isInsertActive ? (
        <NotebookInsertLayer
          progress={
            (frame - insertStart) / Math.max(1, insertEnd - insertStart)
          }
          actionText={scene.action}
        />
      ) : (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          {/* Lapisan Latar Belakang: side-scrolling nyata saat berjalan, atau latar ruangan/lokasi */}
          {scene.is_walking ? (
            <WalkingWorld
              backgroundFile={scene.background_file}
              groundSpeed={walkGroundSpeed}
              lightingMode={scene.lighting_mode}
            />
          ) : (
            <AbsoluteFill
              style={{
                scale: String(bgZoom),
                translate: `${bgPanX}px 0px`,
                transformOrigin: "50% 52%",
              }}
            >
              {useBuiltInInterior ? (
                <IndoorRoomBackdrop
                  lightingMode={scene.lighting_mode}
                  isSeatedDesk={scene.is_seated_desk}
                />
              ) : scene.background_file ? (
                <>
                  {isLowFloorFacade ? (
                    <div
                      style={{
                        position: "absolute",
                        left: 0,
                        right: 0,
                        bottom: 0,
                        height: 220,
                        background:
                          "linear-gradient(180deg, #d7a8a0 0%, #c19189 45%, #a87a72 100%)",
                      }}
                    />
                  ) : null}
                  <Img
                    src={staticFile(scene.background_file)}
                    style={{
                      position: "absolute",
                      top: bgOffsetY,
                      left: 0,
                      width: "100%",
                      height: "100%",
                      objectFit: "cover",
                      filter: scene.is_seated_desk
                        ? "blur(1.4px) saturate(1.02)"
                        : "blur(0.7px) saturate(1.02)",
                    }}
                  />
                </>
              ) : (
                <AbsoluteFill
                  style={{
                    background:
                      scene.lighting_mode === "night" ||
                      scene.lighting_mode === "dark"
                        ? "linear-gradient(180deg, #28324a 0%, #161a2a 100%)"
                        : "linear-gradient(180deg, #f3d7af 0%, #c68e5e 100%)",
                  }}
                />
              )}
            </AbsoluteFill>
          )}

          {/* Atmosfer pencahayaan */}
          <AbsoluteFill
            style={{
              backgroundColor:
                lightingTint[scene.lighting_mode] ?? "transparent",
              pointerEvents: "none",
            }}
          />

          {/* Cahaya lampu hangat pada adegan malam/gelap */}
          {scene.lighting_mode === "dark" ||
          scene.lighting_mode === "night" ? (
            <AbsoluteFill
              style={{
                background:
                  "radial-gradient(circle at 38% 66%, rgba(255,190,92,0.36) 0%, rgba(255,170,70,0.08) 42%, rgba(0,0,0,0.34) 100%)",
                opacity: 0.92 + Math.sin(t * 5.5) * 0.05,
                pointerEvents: "none",
              }}
            />
          ) : null}

          {/* Vignette sinematik lembut */}
          <AbsoluteFill
            style={{
              background:
                "radial-gradient(circle at 50% 46%, rgba(0,0,0,0) 58%, rgba(24,16,12,0.42) 100%)",
              pointerEvents: "none",
            }}
          />

          {/* Panggung Aktor: SELALU MENAPAK LANTAI / JALAN / MEJA */}
          {scene.actors.map((actor, idx) => {
            const count = scene.actors.length;
            // Mulut HANYA boleh bergerak saat teks subtitle sedang tampil DAN aktor ini adalah pembicaranya!
            const isSpeaking =
              hasVisibleSubtitle && activeSpeaker === actor.character_id;
            const actorSpeechLevel = isSpeaking ? speechLevel : 0;
            const metrics = getActorMetrics(actor.spec);
            const isFish = actor.spec.species === "fish";
            const ageScale =
              actor.spec.species === "humanoid" && actor.spec.age === "child"
                ? 0.88
                : 1.0;

            let posX = 540;
            let actorH = 820;
            let top = 800;
            let actorFacing = actor.facing;

            if (isFish) {
              posX =
                count === 2
                  ? idx === 0
                    ? 340
                    : 740
                  : interpolate(walkProgress, [0, 1], [320, 760]);
              actorH = 420;
              top = Math.round(900 - actorH / 2);
            } else if (scene.is_seated_desk) {
              actorH = Math.round((count >= 2 ? 780 : 900) * ageScale);
              const scale = actorH / ACTOR_VIEWBOX_H;

              if (count === 2) {
                posX = idx === 0 ? 340 : 740;
                actorFacing = idx === 0 ? "right" : "left";
              } else {
                posX = 480;
              }

              if (scene.is_sleeping) {
                posX = 445;
                top = Math.round(
                  DESK_TOP_Y + 4 - metrics.sleepRestY * scale,
                );
              } else {
                top = Math.round(DESK_TOP_Y + 68 - metrics.waistY * scale);
              }
            } else if (scene.is_walking) {
              actorH = walkActorH;
              const scale = actorH / ACTOR_VIEWBOX_H;
              posX = walkActorX;
              actorFacing = "right";
              top = Math.round(walkGroundY - metrics.feetY * scale);
            } else if (count === 2) {
              const groundY = isLowFloorFacade ? 1720 : 1730;
              actorH = Math.round(760 * ageScale);
              const scale = actorH / ACTOR_VIEWBOX_H;
              const isHug = actor.pose === "hug";
              posX = isHug
                ? idx === 0
                  ? 465
                  : 585
                : isLowFloorFacade
                  ? idx === 0
                    ? 365
                    : 685
                  : idx === 0
                    ? 340
                    : 740;
              actorFacing = idx === 0 ? "right" : "left";
              top = Math.round(groundY - metrics.feetY * scale);
            } else {
              const groundY = isLowFloorFacade ? 1720 : 1730;
              actorH = Math.round(790 * ageScale);
              const scale = actorH / ACTOR_VIEWBOX_H;
              posX = 530;
              top = Math.round(groundY - metrics.feetY * scale);
            }

            const actorW = isFish
              ? actorH
              : Math.round(actorH * (ACTOR_VIEWBOX_W / ACTOR_VIEWBOX_H));

            const activePose = scene.is_sleeping
              ? "sleep"
              : scene.is_walking
                ? "walk"
                : actor.pose;

            const expr = resolveExpression(
              actor.expression,
              activePose,
              activeLineText,
              activeSpeaker,
              isSpeaking,
              scene.is_sleeping,
            );

            return (
              <div
                key={actor.asset_id}
                style={{
                  position: "absolute",
                  left: Math.round(posX - actorW / 2),
                  top,
                  width: actorW,
                  height: actorH,
                }}
              >
                <Actor
                  spec={actor.spec}
                  pose={activePose}
                  expression={expr}
                  facing={actorFacing}
                  isSpeaking={isSpeaking}
                  speechLevel={actorSpeechLevel}
                  lineStartFrame={lineStartFrame}
                  blinkOffset={idx * 1.1}
                  seated={scene.is_seated_desk}
                  hasBackpack={Boolean(actor.has_backpack)}
                  sparkle={isSpeaking && expr === "happy"}
                  width={actorW}
                  height={actorH}
                />
              </div>
            );
          })}

          {/* Kepulan debu langkah di tumit saat berjalan */}
          {scene.is_walking ? (
            <FootDust actorX={walkActorX} groundY={walkGroundY} />
          ) : null}

          {/* Meja belajar kayu 2.5D + lampu minyak interaktif */}
          {scene.is_seated_desk ? (
            <DeskForeground lightingMode={scene.lighting_mode} />
          ) : null}

          {/* Partikel Zzz lembut di atas kepala saat tertidur di meja */}
          {scene.is_sleeping ? (
            <div
              style={{
                position: "absolute",
                left: 560,
                top: 1085 - ((frame * 1.2) % 130),
                opacity: interpolate(
                  (frame * 1.2) % 130,
                  [0, 28, 102, 130],
                  [0, 0.85, 0.85, 0],
                ),
                color: "#fce6b8",
                fontSize: 48,
                fontWeight: 800,
                fontFamily: "Segoe UI, Arial, sans-serif",
                textShadow: "0 2px 10px rgba(0,0,0,0.65)",
              }}
            >
              z Z z
            </div>
          ) : null}
        </AbsoluteFill>
      )}

      <SubtitleOverlay cues={scene.subtitles} />
    </AbsoluteFill>
  );
};
