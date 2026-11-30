import React from "react";
import {
  AbsoluteFill,
  Easing,
  Img,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Audio, Video } from "@remotion/media";
import type {
  AtmosphereKind,
  SceneBundle,
  StorybookShot,
  SubtitleCue,
} from "./types";

const SHOT_FADE_FRAMES = 12;

/** Overlay atmosfer hidup (hujan, lampu hangat, sinar matahari, gelembung air, kilau perayaan). */
const AtmosphereLayer: React.FC<{
  readonly kind: AtmosphereKind;
  readonly lightingMode: SceneBundle["lighting_mode"];
}> = ({ kind, lightingMode }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  if (kind === "none") return null;

  if (kind === "rain") {
    return (
      <svg
        width={1080}
        height={1920}
        viewBox="0 0 1080 1920"
        style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
      >
        {/* Rintik hujan multi-kedalaman bergerak diagonal lembut */}
        {Array.from({ length: 34 }).map((_, i) => {
          const speed = i % 3 === 0 ? 28 : i % 3 === 1 ? 20 : 14;
          const x = ((i * 79 + frame * -2.2) % 1200 + 1200) % 1200 - 60;
          const y = ((i * 151 + frame * speed) % 2100) - 90;
          const len = i % 3 === 0 ? 52 : 34;
          const op = i % 3 === 0 ? 0.32 : 0.2;
          return (
            <line
              key={i}
              x1={x}
              y1={y}
              x2={x - len * 0.18}
              y2={y + len}
              stroke="rgba(210, 228, 250, 0.9)"
              strokeWidth={i % 3 === 0 ? 2.4 : 1.5}
              strokeLinecap="round"
              opacity={op}
            />
          );
        })}
      </svg>
    );
  }

  if (kind === "lamp") {
    const flicker = 0.88 + Math.sin(t * 7.2) * 0.07 + Math.sin(t * 13.4) * 0.04;
    return (
      <AbsoluteFill style={{ pointerEvents: "none" }}>
        <AbsoluteFill
          style={{
            background:
              "radial-gradient(circle at 46% 62%, rgba(255,198,96,0.28) 0%, rgba(255,168,64,0.08) 42%, rgba(12,16,32,0.28) 100%)",
            opacity: flicker,
          }}
        />
        <svg width={1080} height={1920} viewBox="0 0 1080 1920">
          {Array.from({ length: 12 }).map((_, i) => {
            const x = 180 + ((i * 89 + Math.sin(t * 0.7 + i) * 28) % 740);
            const y = 1350 - ((frame * (0.7 + (i % 3) * 0.25) + i * 95) % 850);
            const op = 0.25 + 0.2 * Math.sin(t * 2.4 + i);
            return (
              <circle
                key={i}
                cx={x}
                cy={y}
                r={3 + (i % 3) * 1.8}
                fill="#ffe2a4"
                opacity={op}
              />
            );
          })}
        </svg>
      </AbsoluteFill>
    );
  }

  if (kind === "bubbles") {
    return (
      <svg
        width={1080}
        height={1920}
        viewBox="0 0 1080 1920"
        style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
      >
        {Array.from({ length: 18 }).map((_, i) => {
          const speed = 2.4 + (i % 4) * 1.1;
          const x = 90 + ((i * 97) % 900) + Math.sin(t * 1.8 + i) * 22;
          const y = 1980 - ((frame * speed + i * 118) % 2100);
          const r = 6 + (i % 4) * 4;
          return (
            <g key={i} opacity={0.34}>
              <circle
                cx={x}
                cy={y}
                r={r}
                fill="rgba(210, 244, 255, 0.22)"
                stroke="rgba(235, 250, 255, 0.75)"
                strokeWidth={2}
              />
              <circle
                cx={x - r * 0.3}
                cy={y - r * 0.3}
                r={r * 0.24}
                fill="#ffffff"
              />
            </g>
          );
        })}
      </svg>
    );
  }

  if (kind === "celebration") {
    return (
      <svg
        width={1080}
        height={1920}
        viewBox="0 0 1080 1920"
        style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
      >
        {Array.from({ length: 22 }).map((_, i) => {
          const speed = 1.4 + (i % 4) * 0.65;
          const x = 70 + ((i * 83) % 940) + Math.sin(t * 1.4 + i) * 32;
          const y = 1860 - ((frame * speed + i * 92) % 1800);
          const pulse = 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(t * 3.8 + i * 1.3));
          const r = 3.5 + (i % 3) * 2.2;
          return (
            <circle
              key={i}
              cx={x}
              cy={y}
              r={r}
              fill={i % 2 === 0 ? "#ffe394" : "#fff6d4"}
              opacity={pulse}
            />
          );
        })}
      </svg>
    );
  }

  // sunbeams (default hangat siang/pagi)
  const drift = Math.sin(t * 0.6) * 18;
  return (
    <svg
      width={1080}
      height={1920}
      viewBox="0 0 1080 1920"
      style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
    >
      <g opacity={lightingMode === "dusk" ? 0.14 : 0.11}>
        <polygon
          points={`${180 + drift},0 ${430 + drift},0 ${880 + drift},1920 ${540 + drift},1920`}
          fill="#fff1cf"
        />
        <polygon
          points={`${580 - drift},0 ${760 - drift},0 ${1140 - drift},1920 ${920 - drift},1920`}
          fill="#ffe7b6"
        />
      </g>
      {Array.from({ length: 14 }).map((_, i) => {
        const x = 90 + ((i * 91 + frame * 0.55) % 920);
        const y = 260 + ((i * 129 + Math.sin(t + i) * 26) % 1280);
        const op = 0.18 + 0.24 * (0.5 + 0.5 * Math.sin(t * 2.0 + i));
        return (
          <circle
            key={i}
            cx={x}
            cy={y}
            r={2.8 + (i % 3) * 1.6}
            fill="#fff5dc"
            opacity={op}
          />
        );
      })}
    </svg>
  );
};

/** Subtitle sinematik dengan fade-in/out 4 frame agar pergantian kalimat halus. */
const CinematicSubtitle: React.FC<{
  readonly cues: readonly SubtitleCue[];
}> = ({ cues }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const active = cues.find((c) => t >= c.start && t <= c.end);
  if (!active || !active.text) return null;

  const cueStartF = active.start * fps;
  const cueEndF = active.end * fps;
  const cueDurF = Math.max(8, cueEndF - cueStartF);
  const fade = Math.min(4, cueDurF * 0.25);
  const opacity = interpolate(
    frame,
    [cueStartF, cueStartF + fade, cueEndF - fade, cueEndF],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  return (
    <div
      style={{
        position: "absolute",
        left: 58,
        right: 58,
        bottom: 64,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        pointerEvents: "none",
        opacity,
      }}
    >
      <div style={{ position: "relative", maxWidth: "100%" }}>
        {active.speaker_label ? (
          <div
            style={{
              position: "absolute",
              top: -32,
              left: 24,
              background: "linear-gradient(180deg, #f2b468 0%, #db8f3e 100%)",
              color: "#221610",
              border: "2.5px solid rgba(36, 24, 18, 0.85)",
              borderRadius: 12,
              padding: "3px 18px",
              fontSize: 23,
              fontWeight: 800,
              letterSpacing: 0.3,
              fontFamily: "Segoe UI, Arial, sans-serif",
              boxShadow: "0 4px 12px rgba(0,0,0,0.34)",
            }}
          >
            {active.speaker_label}
          </div>
        ) : null}
        <div
          style={{
            backgroundColor: "rgba(22, 16, 14, 0.84)",
            border: "2px solid rgba(244, 206, 148, 0.58)",
            borderRadius: 22,
            padding: "16px 28px",
            color: "#fdf8ef",
            fontSize: 34,
            lineHeight: 1.28,
            fontWeight: 700,
            textAlign: "center",
            fontFamily: "Segoe UI, Arial, sans-serif",
            boxShadow: "0 12px 32px rgba(0,0,0,0.45)",
          }}
        >
          {active.text}
        </div>
      </div>
    </div>
  );
};

/** Satu shot sinematik 3D (klip video bergerak Wan 2.2 bila tersedia, atau keyframe PNG + gerak kamera halus). */
const StorybookShotLayer: React.FC<{
  readonly shot: StorybookShot;
  readonly isFirst: boolean;
}> = ({ shot, isFirst }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const localF = frame - shot.start_frame;
  const dur = Math.max(15, shot.duration_frames);

  // Hanya render ketika berada dalam jendela aktif shot (termasuk overlap crossfade)
  if (localF < -SHOT_FADE_FRAMES || localF > dur + SHOT_FADE_FRAMES) {
    return null;
  }

  const progress = interpolate(localF, [0, dur], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.25, 0.08, 0.25, 1),
  });

  const hasVideo = Boolean(shot.video_file);
  const tSec = Math.max(0, localF) / fps;
  const breathY = Math.sin(tSec * 1.45) * (hasVideo ? 2.5 : 5.5);

  let scale = hasVideo ? 1.02 : 1.05;
  let tx = 0;
  let ty = 0;

  if (hasVideo) {
    // Klip Wan 2.2 sudah memiliki gerakan karakter & kamera nyata -> beri drift sangat halus saja
    scale = interpolate(progress, [0, 1], [1.02, 1.06]);
    ty = interpolate(progress, [0, 1], [4, -6]) + breathY;
  } else {
    switch (shot.camera_preset) {
      case "slow_push_in":
        scale = interpolate(progress, [0, 1], [1.03, 1.15]);
        ty = interpolate(progress, [0, 1], [14, -18]) + breathY;
        break;
      case "slow_pull_out":
        scale = interpolate(progress, [0, 1], [1.16, 1.03]);
        ty = interpolate(progress, [0, 1], [-16, 12]) + breathY;
        break;
      case "pan_right":
        scale = 1.14;
        tx = interpolate(progress, [0, 1], [54, -54]);
        ty = interpolate(progress, [0, 1], [8, -8]) + breathY;
        break;
      case "pan_left":
        scale = 1.14;
        tx = interpolate(progress, [0, 1], [-54, 54]);
        ty = interpolate(progress, [0, 1], [-8, 8]) + breathY;
        break;
      default:
        // gentle_drift
        scale = interpolate(progress, [0, 1], [1.05, 1.12]);
        tx = interpolate(progress, [0, 1], [-22, 22]);
        ty = interpolate(progress, [0, 1], [10, -12]) + breathY;
        break;
    }
  }

  const fadeIn = isFirst
    ? 1
    : interpolate(localF, [0, SHOT_FADE_FRAMES], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });

  const mediaStyle: React.CSSProperties = {
    position: "absolute",
    inset: 0,
    width: "100%",
    height: "100%",
    objectFit: "cover",
    transform: `translate(${tx.toFixed(2)}px, ${ty.toFixed(2)}px) scale(${scale.toFixed(4)})`,
    transformOrigin: "50% 48%",
  };

  return (
    <AbsoluteFill style={{ opacity: fadeIn, overflow: "hidden" }}>
      {shot.video_file ? (
        <Sequence
          from={Math.max(0, shot.start_frame)}
          durationInFrames={dur + SHOT_FADE_FRAMES + 6}
          layout="none"
        >
          <Video
            src={staticFile(shot.video_file)}
            muted
            loop
            playbackRate={0.78}
            style={mediaStyle}
          />
        </Sequence>
      ) : (
        <Img src={staticFile(shot.file)} style={mediaStyle} />
      )}
    </AbsoluteFill>
  );
};

export const StorybookScene: React.FC<{
  readonly scene: SceneBundle;
  readonly storyTitle?: string;
}> = ({ scene, storyTitle }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const shots = scene.shots ?? [];

  const gradeTint: Record<SceneBundle["lighting_mode"], string> = {
    warm: "rgba(255, 198, 122, 0.08)",
    day: "rgba(255, 250, 238, 0.03)",
    dusk: "rgba(210, 118, 88, 0.14)",
    night: "rgba(18, 28, 56, 0.24)",
    dark: "rgba(14, 18, 34, 0.30)",
  };

  // Kartu judul pembuka halus hanya di 3 detik pertama Scene 1
  const showOpeningTitle = scene.id === 1 && Boolean(storyTitle);
  const titleOpacity = showOpeningTitle
    ? interpolate(
        frame,
        [Math.round(fps * 0.2), Math.round(fps * 0.7), Math.round(fps * 2.5), Math.round(fps * 3.1)],
        [0, 1, 1, 0],
        { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
      )
    : 0;

  return (
    <AbsoluteFill style={{ backgroundColor: "#14100d", overflow: "hidden" }}>
      {scene.audio_file ? <Audio src={staticFile(scene.audio_file)} /> : null}

      {/* Lapisan multi-shot keyframe 3D clay dengan gerak kamera sinematik */}
      {shots.map((shot, idx) => (
        <StorybookShotLayer key={shot.shot_id} shot={shot} isFirst={idx === 0} />
      ))}

      {/* Color grading halus sesuai pencahayaan adegan */}
      <AbsoluteFill
        style={{
          backgroundColor: gradeTint[scene.lighting_mode] ?? "transparent",
          pointerEvents: "none",
        }}
      />

      {/* Lapisan atmosfer hidup (hujan, lampu minyak, sinar matahari, gelembung, perayaan) */}
      <AtmosphereLayer
        kind={scene.atmosphere ?? "sunbeams"}
        lightingMode={scene.lighting_mode}
      />

      {/* Vignette sinematik + gradasi bawah halus agar subtitle selalu mudah dibaca */}
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(circle at 50% 44%, rgba(0,0,0,0) 54%, rgba(16,12,10,0.46) 100%)",
          pointerEvents: "none",
        }}
      />
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(16,12,10,0.18) 0%, rgba(16,12,10,0) 18%, rgba(16,12,10,0) 74%, rgba(16,12,10,0.52) 100%)",
          pointerEvents: "none",
        }}
      />

      {/* Judul cerita sinematik di pembuka Scene 1 */}
      {showOpeningTitle && titleOpacity > 0.01 ? (
        <div
          style={{
            position: "absolute",
            top: 120,
            left: 72,
            right: 72,
            display: "flex",
            justifyContent: "center",
            opacity: titleOpacity,
            pointerEvents: "none",
          }}
        >
          <div
            style={{
              backgroundColor: "rgba(22, 16, 13, 0.72)",
              border: "2px solid rgba(244, 206, 148, 0.65)",
              borderRadius: 20,
              padding: "14px 32px",
              color: "#fff4de",
              fontSize: 40,
              fontWeight: 800,
              textAlign: "center",
              letterSpacing: 0.6,
              fontFamily: "Georgia, Segoe UI, serif",
              boxShadow: "0 10px 30px rgba(0,0,0,0.45)",
            }}
          >
            {storyTitle}
          </div>
        </div>
      ) : null}

      <CinematicSubtitle cues={scene.subtitles} />
    </AbsoluteFill>
  );
};
