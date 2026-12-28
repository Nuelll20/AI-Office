import React, { useMemo } from "react";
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
  type HighlightWord,
  type ScriptBeat,
  type SemanticColor,
  type WordTimestamp,
} from "./types";

function cleanToken(w: string): string {
  return w.toLowerCase().replace(/[^a-z0-9à-ÿ]/gi, "");
}

/** Cek apakah kata ke-i berada di dalam salah satu frasa highlight_words milik beat aktif. */
function findSemanticColor(
  words: readonly WordTimestamp[],
  index: number,
  highlights: readonly HighlightWord[],
): SemanticColor | null {
  const token = cleanToken(words[index]?.word || "");
  if (!token) return null;

  for (const hw of highlights) {
    const phraseTokens = hw.word
      .split(/\s+/)
      .map(cleanToken)
      .filter(Boolean);
    if (!phraseTokens.length) continue;

    if (phraseTokens.length === 1 && phraseTokens[0] === token) {
      return hw.color;
    }

    // Cocokkan frasa multi-kata (misal "nggak kepakai", "ventilasi silang")
    for (let offset = 0; offset < phraseTokens.length; offset++) {
      const startIdx = index - offset;
      if (startIdx < 0 || startIdx + phraseTokens.length > words.length) {
        continue;
      }
      let allMatch = true;
      for (let k = 0; k < phraseTokens.length; k++) {
        if (cleanToken(words[startIdx + k].word) !== phraseTokens[k]) {
          allMatch = false;
          break;
        }
      }
      if (allMatch) {
        return hw.color;
      }
    }
  }
  return null;
}

/** Subtitle karaoke per kata di safe zone bawah-tengah (bebas tombol kanan & caption Reels/TikTok/Shorts). */
export const SubtitleLayer: React.FC<{
  readonly activeBeat?: ScriptBeat;
  readonly activeBeatTiming?: BeatTimestamp;
  readonly allWords: readonly WordTimestamp[];
}> = ({ activeBeat, activeBeatTiming, allWords }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentSec = frame / fps;

  const beatWords = useMemo(() => {
    if (activeBeatTiming?.words?.length) {
      return activeBeatTiming.words;
    }
    if (activeBeat) {
      return allWords.filter((w) => w.beat_id === activeBeat.beat_id);
    }
    return [];
  }, [activeBeat, activeBeatTiming, allWords]);

  // Kelompokkan menjadi jendela 4 kata agar mudah dibaca sekejap mata (ritme cepat 2.4 WPS)
  const chunks = useMemo(() => {
    const groups: { words: WordTimestamp[]; startIdx: number; start: number; end: number }[] = [];
    const CHUNK_SIZE = 4;
    for (let i = 0; i < beatWords.length; i += CHUNK_SIZE) {
      const slice = beatWords.slice(i, i + CHUNK_SIZE);
      if (!slice.length) continue;
      groups.push({
        words: slice,
        startIdx: i,
        start: slice[0].start,
        end: slice[slice.length - 1].end,
      });
    }
    return groups;
  }, [beatWords]);

  if (!chunks.length) return null;

  const activeChunk =
    chunks.find((c) => currentSec >= c.start - 0.05 && currentSec <= c.end + 0.08) ||
    chunks[chunks.length - 1];

  const highlights = activeBeat?.highlight_words || [];

  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <div
        style={{
          position: "absolute",
          left: "6%",
          right: "18%",
          bottom: "23%",
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
        }}
      >
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "center",
            gap: "12px 18px",
            backgroundColor: "rgba(15, 23, 42, 0.72)",
            border: "3px solid rgba(255, 255, 255, 0.18)",
            borderRadius: 26,
            padding: "18px 28px",
            boxShadow: "0 14px 36px rgba(15, 23, 42, 0.45)",
          }}
        >
          {activeChunk.words.map((w, localIdx) => {
            const globalIdx = activeChunk.startIdx + localIdx;
            const isActive =
              currentSec >= w.start - 0.04 && currentSec <= w.end + 0.06;
            const isSpoken = currentSec >= w.start - 0.04;
            const sem = findSemanticColor(beatWords, globalIdx, highlights);

            const wordFrame = Math.max(0, Math.round((currentSec - w.start) * fps));
            const pop = isActive
              ? spring({
                  frame: wordFrame,
                  fps,
                  config: { damping: 12, stiffness: 290, mass: 0.55 },
                })
              : 0;
            const scale = isActive ? interpolate(pop, [0, 1], [0.92, 1.14]) : 1.0;

            let textColor = "#FFFFFF";
            if (sem) {
              textColor = SEMANTIC_COLORS[sem].hex;
            } else if (isActive) {
              textColor = SEMANTIC_COLORS.highlight.hex;
            } else if (!isSpoken) {
              textColor = "rgba(241, 245, 249, 0.72)";
            }

            return (
              <span
                key={`${w.beat_id}-${globalIdx}`}
                style={{
                  display: "inline-block",
                  transform: `scale(${scale.toFixed(4)})`,
                  color: textColor,
                  fontSize: 60,
                  fontWeight: 900,
                  lineHeight: 1.12,
                  fontFamily: "Montserrat, Arial Black, Segoe UI, sans-serif",
                  WebkitTextStroke: "3px #0F172A",
                  paintOrder: "stroke fill",
                  textShadow: "0 4px 0 #0F172A",
                }}
              >
                {w.word}
              </span>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
};
