import React from "react";
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {
  SEMANTIC_COLORS,
  type BeatTimestamp,
  type CalloutPosition,
  type ScriptBeat,
  type SemanticColor,
} from "./types";

/** Petakan posisi callout ke koordinat aman (bebas tombol kanan & caption bawah Reels/TikTok/Shorts). */
function getSafePositionStyle(pos: CalloutPosition): React.CSSProperties {
  switch (pos) {
    case "top":
      return { top: "12%", left: "8%", right: "18%", justifyContent: "center" };
    case "upper_center":
      return { top: "18%", left: "8%", right: "18%", justifyContent: "center" };
    case "top_left":
      return { top: "15%", left: "7%", right: "24%", justifyContent: "flex-start" };
    case "left":
      return { top: "32%", left: "7%", right: "28%", justifyContent: "flex-start" };
    case "center_left":
      return { top: "44%", left: "7%", right: "28%", justifyContent: "flex-start" };
    default:
      return { top: "14%", left: "8%", right: "18%", justifyContent: "center" };
  }
}

export const CalloutLayer: React.FC<{
  readonly title: string;
  readonly activeBeat?: ScriptBeat;
  readonly activeBeatTiming?: BeatTimestamp;
  readonly beatIndex: number;
  readonly totalBeats: number;
}> = ({ title, activeBeat, activeBeatTiming, beatIndex, totalBeats }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentSec = frame / fps;

  // 1. Stiker judul miring pembuka (0 - 3.2 detik pertama)
  const showTitleSticker = currentSec <= 3.3 && Boolean(title);
  const titlePop = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 220, mass: 0.7 },
  });
  const titleOpacity = interpolate(
    currentSec,
    [0, 0.25, 2.75, 3.25],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  // 2. Callout badge aktif untuk beat saat ini
  const callout = activeBeat?.callout;
  const localFrame = Math.max(
    0,
    Math.round((currentSec - (activeBeatTiming?.start ?? 0)) * fps),
  );
  const badgePop = spring({
    frame: localFrame,
    fps,
    config: { damping: 13, stiffness: 260, mass: 0.65 },
  });

  const styleKey: SemanticColor = (callout?.style as SemanticColor) || "neutral";
  const palette = SEMANTIC_COLORS[styleKey] || SEMANTIC_COLORS.neutral;

  const badgeIcon =
    styleKey === "danger"
      ? "✕"
      : styleKey === "solution"
        ? "✓"
        : styleKey === "highlight"
          ? "★"
          : "●";

  const progressPct =
    totalBeats > 0 ? Math.min(100, ((beatIndex + 1) / totalBeats) * 100) : 0;

  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      {/* Progress bar tipis di area aman atas */}
      <div
        style={{
          position: "absolute",
          top: 56,
          left: 64,
          right: 64,
          height: 10,
          borderRadius: 999,
          backgroundColor: "rgba(15, 23, 42, 0.18)",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            width: `${progressPct.toFixed(1)}%`,
            height: "100%",
            borderRadius: 999,
            backgroundColor: palette.hex,
          }}
        />
      </div>

      {/* Stiker Judul Miring (Hook Opening) */}
      {showTitleSticker && titleOpacity > 0.01 ? (
        <div
          style={{
            position: "absolute",
            top: "10%",
            left: "7%",
            right: "16%",
            display: "flex",
            justifyContent: "center",
            opacity: titleOpacity,
            transform: `scale(${interpolate(titlePop, [0, 1], [0.78, 1])}) rotate(-2.5deg)`,
          }}
        >
          <div
            style={{
              backgroundColor: "#FACC15",
              color: "#0F172A",
              border: "6px solid #0F172A",
              borderRadius: 24,
              padding: "16px 32px",
              fontSize: 44,
              fontWeight: 900,
              lineHeight: 1.15,
              textAlign: "center",
              fontFamily: "Montserrat, Arial Black, Segoe UI, sans-serif",
              boxShadow: "0 10px 0 #0F172A, 0 18px 34px rgba(15,23,42,0.32)",
            }}
          >
            {title}
          </div>
        </div>
      ) : null}

      {/* Badge Callout Per Beat (dengan tanda X merah / centang hijau di Safe Zone) */}
      {callout && (!showTitleSticker || callout.position !== "top") ? (
        <div
          style={{
            position: "absolute",
            display: "flex",
            ...getSafePositionStyle(callout.position),
          }}
        >
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 16,
              transform: `scale(${interpolate(badgePop, [0, 1], [0.72, 1]).toFixed(4)})`,
              backgroundColor: palette.bg,
              border: `5px solid ${palette.border}`,
              borderRadius: 22,
              padding: "14px 28px",
              color: styleKey === "highlight" ? "#0F172A" : "#FFFFFF",
              fontSize: 36,
              fontWeight: 900,
              letterSpacing: 0.4,
              fontFamily: "Montserrat, Arial Black, Segoe UI, sans-serif",
              boxShadow: "0 8px 0 rgba(15,23,42,0.55), 0 14px 28px rgba(15,23,42,0.28)",
            }}
          >
            <span
              style={{
                width: 44,
                height: 44,
                borderRadius: 999,
                backgroundColor: "rgba(15, 23, 42, 0.28)",
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 28,
                fontWeight: 900,
              }}
            >
              {badgeIcon}
            </span>
            <span>{callout.label}</span>
          </div>
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
