import React, { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import {
  AbsoluteFill,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Audio } from "@remotion/media";
import type { AtmosphereKind, LineTiming, SceneBundle } from "../types";
import {
  CHAR_TEX_H,
  CHAR_TEX_W,
  drawDmationCharacter,
  inferEmotionFromText,
} from "./characterCanvas";
import { animateCSWorld, inferCSWorldKind } from "./csWorlds";
import { buildDioramaWorld, type BuiltWorld } from "./dioramaWorlds";

const RENDER_W = 1080;
const RENDER_H = 1920;

type PopChunk = {
  readonly text: string;
  readonly start: number;
  readonly end: number;
  readonly highlight: boolean;
  readonly speakerLabel: string;
};

const EMPHASIS_RE =
  /(http|https|tls|ssl|dns|ip|ram|ssd|cpu|api|server|client|paket|packet|hash|enkripsi|dekripsi|gembok|firewall|ddos|algoritma|array|binary|git|branch|merge|commit|bug|error|404|cache|database|sql|token|bit|byte|hacker|peretas|sadap|aman|rahasia|kunci|komputer|kode|janji|sukses|ibu|raka|beasiswa|juara|bangga|belajar)/i;

/** Pecah setiap baris dialog/narasi menjadi potongan 1..2 kata sinkron audio ala D'Mation Studio. */
function buildPopChunks(lines: readonly LineTiming[]): PopChunk[] {
  const out: PopChunk[] = [];
  for (const ln of lines) {
    const rawWords = (ln.text || "").trim().split(/\s+/).filter(Boolean);
    if (!rawWords.length) continue;

    // Kelompokkan menjadi 1..2 kata pendek agar sangat enak dibaca (persis ref_grid_1 & ref_grid_2)
    const groups: string[] = [];
    let i = 0;
    while (i < rawWords.length) {
      const w1 = rawWords[i];
      const w2 = rawWords[i + 1];
      if (w2 && w1.length + w2.length <= 12 && !/[.!?]$/.test(w1)) {
        groups.push(`${w1} ${w2}`);
        i += 2;
      } else {
        groups.push(w1);
        i += 1;
      }
    }

    const span = Math.max(0.25, ln.end - ln.start);
    const weights = groups.map((g) => Math.max(3, g.replace(/[^a-zA-Z0-9]/g, "").length));
    const totalW = weights.reduce((a, b) => a + b, 0);
    let cursor = ln.start;

    for (let gIdx = 0; gIdx < groups.length; gIdx++) {
      const dur = span * (weights[gIdx] / totalW);
      const start = cursor;
      const end = gIdx === groups.length - 1 ? ln.end : cursor + dur;
      cursor = end;
      const text = groups[gIdx].replace(/[.,]+$/, "");
      out.push({
        text,
        start,
        end,
        highlight: EMPHASIS_RE.test(text) || gIdx % 4 === 1,
        speakerLabel: ln.speaker_label || "",
      });
    }
  }
  return out;
}

/** Subtitle pop 1..2 kata di area tengah-bawah dengan outline hitam tebal & warna kuning/putih khas D'Mation. */
const DmationPopSubtitle: React.FC<{
  readonly chunks: readonly PopChunk[];
}> = ({ chunks }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const active = chunks.find((c) => t >= c.start - 0.04 && t <= c.end + 0.05);
  if (!active || !active.text) return null;

  const localF = Math.max(0, Math.round((t - active.start) * fps));
  const popScale = spring({
    frame: localF,
    fps,
    config: { damping: 14, stiffness: 260, mass: 0.65 },
  });
  const scale = interpolate(popScale, [0, 1], [0.82, 1.0]);

  return (
    <div
      style={{
        position: "absolute",
        left: 60,
        right: 60,
        bottom: 430,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        pointerEvents: "none",
      }}
    >
      {active.speakerLabel ? (
        <div
          style={{
            marginBottom: 10,
            backgroundColor: "rgba(26, 20, 34, 0.78)",
            border: "2.5px solid #ffd633",
            borderRadius: 999,
            padding: "4px 20px",
            color: "#ffd633",
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: 0.4,
            fontFamily: "Segoe UI, Arial Black, sans-serif",
            boxShadow: "0 4px 14px rgba(0,0,0,0.45)",
          }}
        >
          {active.speakerLabel}
        </div>
      ) : null}
      <div
        style={{
          transform: `scale(${scale.toFixed(4)})`,
          color: active.highlight ? "#ffd633" : "#ffffff",
          fontSize: 70,
          fontWeight: 900,
          lineHeight: 1.08,
          textAlign: "center",
          fontFamily: "Arial Black, Segoe UI, sans-serif",
          WebkitTextStroke: "4px #1b1422",
          paintOrder: "stroke fill",
          textShadow:
            "0 5px 0 #1b1422, 0 10px 22px rgba(0, 0, 0, 0.55)",
          maxWidth: "92%",
          wordBreak: "break-word",
        }}
      >
        {active.text}
      </div>
    </div>
  );
};

/** Lapisan cuaca/atmosfer ringan (hujan/perayaan) yang melengkapi dunia 3D. */
const AtmosphereOverlay: React.FC<{ readonly kind: AtmosphereKind }> = ({ kind }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  if (kind === "rain") {
    return (
      <svg
        width={RENDER_W}
        height={RENDER_H}
        viewBox={`0 0 ${RENDER_W} ${RENDER_H}`}
        style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
      >
        {Array.from({ length: 32 }).map((_, i) => {
          const speed = i % 3 === 0 ? 30 : 21;
          const x = (((i * 83 - frame * 2.5) % 1200) + 1200) % 1200 - 60;
          const y = ((i * 149 + frame * speed) % 2100) - 90;
          const len = i % 3 === 0 ? 48 : 30;
          return (
            <line
              key={i}
              x1={x}
              y1={y}
              x2={x - len * 0.16}
              y2={y + len}
              stroke="rgba(214, 234, 255, 0.72)"
              strokeWidth={2}
              strokeLinecap="round"
            />
          );
        })}
      </svg>
    );
  }

  if (kind === "celebration") {
    return (
      <svg
        width={RENDER_W}
        height={RENDER_H}
        viewBox={`0 0 ${RENDER_W} ${RENDER_H}`}
        style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
      >
        {Array.from({ length: 20 }).map((_, i) => {
          const x = 80 + ((i * 97) % 920) + Math.sin(t * 1.6 + i) * 26;
          const y = 1860 - ((frame * (1.8 + (i % 3) * 0.6) + i * 95) % 1800);
          const op = 0.35 + 0.5 * (0.5 + 0.5 * Math.sin(t * 4.2 + i));
          return (
            <circle
              key={i}
              cx={x}
              cy={y}
              r={4 + (i % 3) * 2}
              fill={i % 2 === 0 ? "#ffd633" : "#fff6d1"}
              opacity={op}
            />
          );
        })}
      </svg>
    );
  }

  return null;
};

type ActorRuntime = {
  readonly actorIndex: number;
  readonly mesh: THREE.Mesh;
  readonly canvas: HTMLCanvasElement;
  readonly ctx: CanvasRenderingContext2D;
  readonly texture: THREE.CanvasTexture;
  readonly basePos: THREE.Vector3;
};

type SceneEngine = {
  readonly renderer: THREE.WebGLRenderer;
  readonly threeScene: THREE.Scene;
  readonly camera: THREE.PerspectiveCamera;
  readonly world: BuiltWorld;
  readonly actors: ActorRuntime[];
};

function lerpVec(a: THREE.Vector3, b: THREE.Vector3, t: number): THREE.Vector3 {
  const clamped = Math.max(0, Math.min(1, t));
  const eased = clamped * clamped * (3 - 2 * clamped);
  return new THREE.Vector3().lerpVectors(a, b, eased);
}

export const Toon3DScene: React.FC<{
  readonly scene: SceneBundle;
  readonly storyTitle?: string;
}> = ({ scene, storyTitle }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const engineRef = useRef<SceneEngine | null>(null);

  const popChunks = useMemo(() => buildPopChunks(scene.lines), [scene.lines]);

  // Inisialisasi dunia 3D Three.js & mesh karakter sekali per scene
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: false,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    });
    renderer.setSize(RENDER_W, RENDER_H, false);
    renderer.setPixelRatio(1);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;

    const threeScene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, RENDER_W / RENDER_H, 0.1, 120);
    const world = buildDioramaWorld(threeScene, scene);

    // Tempatkan setiap tokoh di dunia 3D secara rapi dengan jarak natural & bayangan nyata
    const actorRuntimes: ActorRuntime[] = [];
    const actorCount = scene.actors.length;

    scene.actors.forEach((act, idx) => {
      const charCanvas = document.createElement("canvas");
      charCanvas.width = CHAR_TEX_W;
      charCanvas.height = CHAR_TEX_H;
      const ctx = charCanvas.getContext("2d")!;
      const texture = new THREE.CanvasTexture(charCanvas);
      texture.colorSpace = THREE.SRGBColorSpace;
      texture.minFilter = THREE.LinearFilter;
      texture.magFilter = THREE.LinearFilter;

      const isChild = act.spec.species === "humanoid" && act.spec.age === "child";
      const planeH = isChild ? 2.38 : 2.86;
      const planeW = planeH * (CHAR_TEX_W / CHAR_TEX_H);

      const geom = new THREE.PlaneGeometry(planeW, planeH);
      // Geser pivot ke kaki bawah (y=0) agar karakter selalu menapak pas di tanah 3D!
      geom.translate(0, planeH * 0.5, 0);

      const mat = new THREE.MeshStandardMaterial({
        map: texture,
        transparent: false,
        alphaTest: 0.45,
        side: THREE.DoubleSide,
        roughness: 0.88,
        metalness: 0.0,
      });

      const mesh = new THREE.Mesh(geom, mat);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.customDepthMaterial = new THREE.MeshDepthMaterial({
        depthPacking: THREE.RGBADepthPacking,
        map: texture,
        alphaTest: 0.45,
      });

      // Posisi dasar 3D tergantung jenis adegan & jumlah tokoh
      let bx = 0;
      let by = 0;
      let bz = 0;
      if (world.kind === "underwater") {
        bx = actorCount === 1 ? 0 : idx === 0 ? -1.1 : 1.1;
        by = 1.65;
        bz = 0;
      } else if (scene.is_seated_desk || scene.is_sleeping) {
        bx = actorCount === 1 ? -0.15 : idx === 0 ? -0.75 : 1.05;
        by = 0.08;
        bz = -0.15;
      } else if (scene.is_walking) {
        bx = actorCount === 1 ? 0.15 : idx === 0 ? -0.6 : 0.6;
        by = 0;
        bz = -3.2;
      } else if (actorCount >= 2) {
        const spread = world.csWorld ? 1.24 : 1.32;
        const normX = (idx / Math.max(1, actorCount - 1)) * 2 - 1;
        bx = normX * (spread * 0.5);
        bz = idx % 2 === 0 ? 0.12 : -0.12;
      } else {
        bx = 0;
        bz = 0;
      }

      mesh.position.set(bx, by, bz);
      threeScene.add(mesh);

      actorRuntimes.push({
        actorIndex: idx,
        mesh,
        canvas: charCanvas,
        ctx,
        texture,
        basePos: new THREE.Vector3(bx, by, bz),
      });
    });

    engineRef.current = {
      renderer,
      threeScene,
      camera,
      world,
      actors: actorRuntimes,
    };

    return () => {
      for (const a of actorRuntimes) {
        a.texture.dispose();
        a.mesh.geometry.dispose();
        (a.mesh.material as THREE.Material).dispose();
      }
      for (const d of world.disposables) {
        d.dispose();
      }
      renderer.dispose();
      engineRef.current = null;
    };
  }, [scene]);

  // Render deterministik sinkron per-frame (posisi aktor, lip-sync RMS, gerak kamera 3D)
  useEffect(() => {
    const eng = engineRef.current;
    if (!eng) return;

    const t = frame / fps;
    const progress = Math.max(0, Math.min(1, frame / Math.max(1, scene.duration_frames - 1)));

    // Cari baris dialog/narasi yang aktif tepat di frame ini
    const activeLine =
      scene.lines.find((ln) => t >= ln.start - 0.05 && t <= ln.end + 0.05) ?? null;

    // Hitung RMS audio murni yang dihaluskan 3-frame agar lip-sync tajam & responsif
    const rmsAt = (f: number) => scene.rms[Math.max(0, Math.min(scene.rms.length - 1, f))] ?? 0;
    const smoothRms = (rmsAt(frame - 1) + rmsAt(frame) * 2 + rmsAt(frame + 1)) * 0.25;
    const mouthLevel = Math.min(1, Math.max(0, (smoothRms - 0.015) / 0.16));

    // Animasi lampu minyak / lentera teras hangat
    if (eng.world.lampLight && eng.world.lampFlame) {
      const flicker = 1 + Math.sin(t * 8.5) * 0.06 + Math.sin(t * 15.2) * 0.03;
      const baseIntensity =
        eng.world.kind === "village_yard"
          ? 12.0
          : scene.lighting_mode === "night" || scene.lighting_mode === "dark"
            ? 7.2
            : 3.4;
      eng.world.lampLight.intensity = baseIntensity * flicker;
      if (eng.world.kind === "house_interior") {
        eng.world.lampFlame.scale.set(0.92 * flicker, 1.05 * (0.95 + Math.sin(t * 14) * 0.1), 0.92);
      }
    }

    // Animasi dunia 3D Informatika (paket data melesat, LED server, sorting bars, gembok HTTPS)
    if (eng.world.csWorld) {
      animateCSWorld(eng.world.csWorld, t, progress);
    }

    // Animasi pensil 3D menggambar langsung DI ATAS halaman buku sketsa!
    if (eng.world.writingPencil) {
      eng.world.writingPencil.position.x = 0.04 + Math.sin(t * 7.5) * 0.16;
      eng.world.writingPencil.position.z = 0.42 + Math.cos(t * 5.2) * 0.09;
      eng.world.writingPencil.rotation.z = -0.38 + Math.sin(t * 9.0) * 0.12;
    }

    for (const item of eng.world.animatedMeshes) {
      if (item.kind === "sway") {
        item.mesh.rotation.z = Math.sin(t * 1.4 + item.phase) * 0.035;
      } else if (item.kind === "bubble") {
        item.mesh.position.y = ((item.basePos.y + t * 0.85) % 6.2) + 0.2;
        item.mesh.position.x = item.basePos.x + Math.sin(t * 2.1 + item.phase) * 0.18;
      } else if (item.kind === "cloud") {
        item.mesh.position.x = item.basePos.x + t * 0.14;
      } else if (item.kind === "bystander") {
        // Anak kampung di latar belakang sedikit bergerak/menunjuk saat Raka lewat
        item.mesh.position.y = Math.abs(Math.sin(t * 3.8 + item.phase)) * 0.06;
        item.mesh.rotation.y = Math.sin(t * 1.8 + item.phase) * 0.22;
      }
    }

    // 1. Update posisi 3D, ekspresi wajah, & lip-sync setiap aktor
    const activeSpeakerIdx = activeLine?.speaker
      ? scene.actors.findIndex((a) => a.character_id === activeLine.speaker)
      : -1;
    const allSceneText = `${scene.action} ${scene.lines.map((l) => l.text).join(" ")}`.toLowerCase();
    const sceneDiscussesBackpack =
      !scene.is_walking &&
      !scene.is_seated_desk &&
      !scene.is_sleeping &&
      /(ransel|tas biru|jahitan|tas ini)/.test(allSceneText);

    eng.actors.forEach((rt) => {
      const act = scene.actors[rt.actorIndex];
      const isSpeakerTurn = Boolean(activeLine) && activeLine!.speaker === act.character_id;
      const isSpeaking = isSpeakerTurn && mouthLevel > 0.05;

      // Gerak maju nyata di sumbu Z saat adegan berjalan!
      let posX = rt.basePos.x;
      let posY = rt.basePos.y;
      let posZ = rt.basePos.z;
      if (scene.is_walking) {
        posZ = rt.basePos.z + progress * 6.8;
      } else if (eng.world.kind === "underwater") {
        posX = rt.basePos.x + Math.sin(t * 0.9 + rt.actorIndex) * 0.55;
        posY = rt.basePos.y + Math.sin(t * 1.7 + rt.actorIndex) * 0.22;
      }
      rt.mesh.position.set(posX, posY, posZ);

      // Tentukan arah hadap tokoh secara natural (saling menghadap saat berdialog!)
      let facingSign: 1 | -1 = act.facing === "left" ? -1 : 1;
      if (scene.actors.length >= 2) {
        const other = eng.actors.find((o) => o.actorIndex !== rt.actorIndex);
        if (other) {
          facingSign = other.mesh.position.x >= posX ? 1 : -1;
        }
      }

      // Properti tas biru harus STABIL sepanjang adegan (TIDAK boleh muncul-hilang mengikuti suara!)
      const holdProp =
        sceneDiscussesBackpack &&
        act.spec.species === "humanoid" &&
        act.spec.age === "child"
          ? "backpack_front"
          : null;

      const emotion = inferEmotionFromText(
        act.expression,
        isSpeakerTurn ? activeLine?.emotion : undefined,
      );

      // Deteksi ikon reaksi ekspresif (?, !, bohlam ide) untuk dialog CS / edukasi!
      const lineTxtLow = (activeLine?.text || "").toLowerCase();
      let reactionBadge: "idea" | "question" | "alert" | null = null;
      if (eng.world.csWorld && isSpeakerTurn) {
        if (/(oh+|paham|ternyata|keren|berarti|pantas|mantap|oke paham)/.test(lineTxtLow)) {
          reactionBadge = "idea";
        } else if (lineTxtLow.includes("?") || /(kenapa|gimana|bagaimana|kok|apa bedanya|maksudnya)/.test(lineTxtLow)) {
          reactionBadge = "question";
        } else if (/(error|bahaya|hack|sadap|crash|ddos|bocor|404|gawat|waduh)/.test(lineTxtLow)) {
          reactionBadge = "alert";
        }
      }

      drawDmationCharacter(rt.ctx, act.spec, {
        timeSec: t,
        isSpeaking,
        isSpeakerTurn,
        mouthOpen: isSpeaking ? mouthLevel : 0,
        emotion,
        pose: act.pose,
        isWalking: scene.is_walking,
        walkPhase: t * 6.4 + rt.actorIndex * 1.2,
        facingSign,
        hasBackpack: Boolean(act.has_backpack) || /(ransel|tas)/.test(scene.action.toLowerCase()),
        gestureStrength: isSpeakerTurn ? 1.0 : 0.0,
        holdProp,
        reactionBadge,
      });
      rt.texture.needsUpdate = true;
    });

    // 2. Sutradara Kamera 3D Sinematik (sinkron penuh dengan giliran pembicara & aksi cerita!)
    const camPos = new THREE.Vector3(0, 2.3, 6.2);
    const camLook = new THREE.Vector3(0, 1.5, 0);

    const primaryActor = eng.actors[0];
    const focusActor =
      activeSpeakerIdx >= 0 && eng.actors[activeSpeakerIdx]
        ? eng.actors[activeSpeakerIdx]
        : primaryActor;

    if (scene.is_walking && primaryActor) {
      const p = primaryActor.mesh.position;
      if (progress < 0.45) {
        // Shot 1 (paruh pertama): wide sedikit tinggi memperlihatkan jalan kampung & anak-anak di latar!
        const sub = progress / 0.45;
        camPos.set(
          interpolate(sub, [0, 1], [2.4, 1.8]),
          interpolate(sub, [0, 1], [3.6, 2.1]),
          p.z + interpolate(sub, [0, 1], [5.8, 4.6]),
        );
        camLook.set(p.x - 0.35, 1.35, p.z - 0.8);
      } else {
        // Shot 2 (paruh kedua): medium tracking close-up mengikuti langkah tegas tokoh!
        const sub = (progress - 0.45) / 0.55;
        camPos.set(
          interpolate(sub, [0, 1], [-1.1, 0.7]),
          1.72,
          p.z + interpolate(sub, [0, 1], [3.6, 3.1]),
        );
        camLook.set(p.x, 1.48, p.z);
      }
    } else if ((scene.is_seated_desk || scene.is_sleeping) && primaryActor) {
      const p = primaryActor.mesh.position;
      if (progress < 0.52) {
        // Shot 1: Medium 3/4 memperlihatkan Raka penuh di belakang meja, buku sketsa gedung tinggi, & lampu minyak!
        const sub = progress / 0.52;
        camPos.set(
          interpolate(sub, [0, 1], [1.45, 0.85]),
          interpolate(sub, [0, 1], [2.45, 2.08]),
          interpolate(sub, [0, 1], [4.55, 3.85]),
        );
        camLook.set(p.x + 0.08, 1.56, 0.15);
      } else {
        // Shot 2: Close-up ekspresi wajah penuh tekad/harapan di atas buku sketsa!
        const sub = (progress - 0.52) / 0.48;
        camPos.set(
          interpolate(sub, [0, 1], [-0.4, 0.2]),
          1.98,
          interpolate(sub, [0, 1], [3.05, 2.65]),
        );
        camLook.set(p.x, 1.82, p.z);
      }
    } else if (eng.actors.length >= 2) {
      // Adegan dialog 2 tokoh: kamera selalu menjaga KEDUA tokoh + diagram 3D CS di belakang!
      const isCS = Boolean(eng.world.csWorld);
      const midX = (eng.actors[0].mesh.position.x + eng.actors[1].mesh.position.x) * 0.5;
      const widePos = new THREE.Vector3(
        midX + Math.sin(progress * Math.PI) * (isCS ? 0.18 : 0.35),
        isCS ? 2.25 : 2.15,
        isCS ? 6.25 : 5.15,
      );
      const wideLook = new THREE.Vector3(midX, isCS ? 2.12 : 1.55, isCS ? -0.6 : 0);

      if (activeSpeakerIdx >= 0 && focusActor) {
        const sp = focusActor.mesh.position;
        const other = eng.actors.find((a) => a.actorIndex !== focusActor.actorIndex);
        // Geser kamera sedikit mengarah ke pembicara sambil menjaga KEDUA tokoh & diagram 3D CS 100% utuh di layar 9:16!
        const sideShift = other ? Math.sign(other.mesh.position.x - sp.x) * (isCS ? 0.22 : 0.42) : 0;
        const tightPos = new THREE.Vector3(
          isCS ? sp.x * 0.22 + midX * 0.78 + sideShift * 0.35 : sp.x * 0.52 + midX * 0.48 + sideShift * 0.5,
          isCS ? 2.18 : 1.98,
          isCS ? 5.75 : 4.35,
        );
        const focusSpec = scene.actors[focusActor.actorIndex].spec;
        const focusHeadY = focusSpec.species === "humanoid" && focusSpec.age === "child" ? 1.56 : 1.76;
        const tightLook = new THREE.Vector3(
          isCS ? sp.x * 0.18 + midX * 0.82 : sp.x * 0.45 + midX * 0.55,
          isCS ? 2.08 : sp.y + focusHeadY,
          isCS ? -0.55 : sp.z,
        );
        // Transisi halus selama 0.45 dtk dari awal kalimat pembicara aktif
        const lineAge = activeLine ? Math.max(0, t - activeLine.start) : 1;
        const blend = Math.min(1, lineAge / 0.45);
        camPos.copy(lerpVec(widePos, tightPos, blend));
        camLook.copy(lerpVec(wideLook, tightLook, blend));
      } else {
        // Pembuka singkat high-angle sebelum kalimat pertama mulai (gaya D'Mation!)
        const intro = Math.min(1, t / 0.9);
        camPos.copy(lerpVec(new THREE.Vector3(midX + 1.2, 4.4, 7.2), widePos, intro));
        camLook.copy(wideLook);
      }
    } else if (primaryActor) {
      const p = primaryActor.mesh.position;
      const startPos = new THREE.Vector3(p.x + 1.4, 4.2, p.z + 6.6);
      const endPos = new THREE.Vector3(p.x - 0.3, 1.95, p.z + 3.4);
      camPos.copy(lerpVec(startPos, endPos, progress));
      camLook.set(p.x, p.y + 1.55, p.z);
    }

    eng.camera.position.copy(camPos);
    eng.camera.lookAt(camLook);

    // Pastikan setiap billboard karakter selalu menghadap kamera di sumbu Y agar tidak gepeng saat kamera berputar!
    for (const rt of eng.actors) {
      const dx = eng.camera.position.x - rt.mesh.position.x;
      const dz = eng.camera.position.z - rt.mesh.position.z;
      rt.mesh.rotation.y = Math.atan2(dx, dz);
    }

    eng.renderer.render(eng.threeScene, eng.camera);
  }, [frame, fps, scene]);

  // Kartu judul pembuka halus di Scene 1 (3.2 detik awal) + Pill Tahap Alur CS (Kasus -> Pengetahuan -> Solusi!)
  const showOpeningTitle = scene.id === 1 && Boolean(storyTitle);
  const titleOpacity = showOpeningTitle
    ? interpolate(
        frame,
        [Math.round(fps * 0.1), Math.round(fps * 0.45), Math.round(fps * 2.65), Math.round(fps * 3.2)],
        [0, 1, 1, 0],
        { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
      )
    : 0;

  const isCSScene = Boolean(inferCSWorldKind(scene));
  const stageLabel = (scene.time_label || "").trim();
  const stageLow = stageLabel.toLowerCase();
  const stageColors =
    /(kasus|insiden|masalah|penyebab|error|bahaya)/.test(stageLow)
      ? { bg: "rgba(185, 28, 28, 0.92)", border: "#fca5a5", dot: "#fef08a" }
      : /(solusi|jawaban|aman|takeaway|praktis)/.test(stageLow)
        ? { bg: "rgba(21, 128, 61, 0.92)", border: "#86efac", dot: "#fde047" }
        : { bg: "rgba(30, 58, 138, 0.92)", border: "#7dd3fc", dot: "#38bdf8" };

  return (
    <AbsoluteFill style={{ backgroundColor: "#14100d", overflow: "hidden" }}>
      {scene.audio_file ? <Audio src={staticFile(scene.audio_file)} /> : null}

      <canvas
        ref={canvasRef}
        width={RENDER_W}
        height={RENDER_H}
        style={{
          position: "absolute",
          inset: 0,
          width: "100%",
          height: "100%",
          display: "block",
        }}
      />

      <AtmosphereOverlay kind={scene.atmosphere ?? "none"} />

      {/* Vignette ringan sinematik */}
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(circle at 50% 45%, rgba(0,0,0,0) 60%, rgba(16,12,18,0.34) 100%)",
          pointerEvents: "none",
        }}
      />

      {isCSScene && stageLabel ? (
        <div
          style={{
            position: "absolute",
            top: 56,
            left: 48,
            right: 48,
            display: "flex",
            justifyContent: "center",
            pointerEvents: "none",
          }}
        >
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 12,
              backgroundColor: stageColors.bg,
              border: `3px solid ${stageColors.border}`,
              borderRadius: 999,
              padding: "8px 26px",
              color: "#ffffff",
              fontSize: 28,
              fontWeight: 900,
              letterSpacing: 1.2,
              textTransform: "uppercase",
              fontFamily: "Arial Black, Segoe UI, sans-serif",
              boxShadow: "0 8px 24px rgba(0,0,0,0.45)",
            }}
          >
            <span
              style={{
                width: 14,
                height: 14,
                borderRadius: 999,
                backgroundColor: stageColors.dot,
                display: "inline-block",
              }}
            />
            {stageLabel}
          </div>
        </div>
      ) : null}

      {showOpeningTitle && titleOpacity > 0.01 ? (
        <div
          style={{
            position: "absolute",
            top: isCSScene && stageLabel ? 132 : 118,
            left: 56,
            right: 56,
            display: "flex",
            justifyContent: "center",
            opacity: titleOpacity,
            pointerEvents: "none",
          }}
        >
          <div
            style={{
              backgroundColor: "rgba(20, 14, 28, 0.88)",
              border: isCSScene ? "3px solid #f87171" : "3px solid #ffd633",
              borderRadius: 20,
              padding: "14px 30px",
              color: "#fff7df",
              fontSize: 38,
              fontWeight: 900,
              textAlign: "center",
              fontFamily: "Arial Black, Segoe UI, sans-serif",
              boxShadow: "0 10px 28px rgba(0,0,0,0.5)",
            }}
          >
            {storyTitle}
          </div>
        </div>
      ) : null}

      <DmationPopSubtitle chunks={popChunks} />
    </AbsoluteFill>
  );
};
