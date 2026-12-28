import React, { useMemo } from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { AudioLayer } from "./AudioLayer";
import { CalloutLayer } from "./CalloutLayer";
import { Scene3D } from "./Scene3D";
import { SubtitleLayer } from "./SubtitleLayer";
import type { BeatTimestamp, ExplainerBundleProps, WordTimestamp } from "./types";

export const IsometricExplainer: React.FC<ExplainerBundleProps> = (props) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentTimeSec = frame / fps;

  // Pastikan daftar beats & words selalu terisi dengan aman
  const beatTimings: readonly BeatTimestamp[] = useMemo(() => {
    if (props.timestamps?.beats?.length) {
      return props.timestamps.beats;
    }
    const beats = props.script?.beats || [];
    const targetWps = props.script?.target_wps || 2.4;
    let cursor = 0;
    return beats.map((b) => {
      const tokens = b.text.trim().split(/\s+/).filter(Boolean);
      const dur = Math.max(1.5, tokens.length / targetWps);
      const start = cursor;
      const end = start + dur;
      cursor = end + 0.06;
      const wStep = dur / Math.max(1, tokens.length);
      const words: WordTimestamp[] = tokens.map((w, i) => ({
        word: w,
        start: start + i * wStep,
        end: start + (i + 1) * wStep,
        beat_id: b.beat_id,
      }));
      return { beat_id: b.beat_id, start, end, text: b.text, words };
    });
  }, [props.script, props.timestamps]);

  const allWords: readonly WordTimestamp[] = useMemo(() => {
    if (props.timestamps?.words?.length) {
      return props.timestamps.words;
    }
    return beatTimings.flatMap((b) => b.words);
  }, [props.timestamps, beatTimings]);

  const activeBeatIndex = useMemo(() => {
    if (!beatTimings.length) return 0;
    const found = beatTimings.findIndex(
      (b) => currentTimeSec >= b.start - 0.04 && currentTimeSec <= b.end + 0.04,
    );
    if (found >= 0) return found;
    if (currentTimeSec > beatTimings[beatTimings.length - 1].end) {
      return beatTimings.length - 1;
    }
    return 0;
  }, [beatTimings, currentTimeSec]);

  const activeBeatTiming = beatTimings[activeBeatIndex];
  const activeScriptBeat =
    props.script.beats.find((b) => b.beat_id === activeBeatTiming?.beat_id) ||
    props.script.beats[activeBeatIndex] ||
    props.script.beats[0];

  return (
    <AbsoluteFill style={{ backgroundColor: "#E0F2FE", overflow: "hidden" }}>
      {/* Layer 1: Audio Mixer (VO 0dB + SFX -6dB + BGM -22dB) */}
      <AudioLayer
        audio={props.audio}
        audioLevelsDb={props.audio_levels_db}
        beats={props.script.beats}
        beatTimings={beatTimings}
      />

      {/* Layer 2: Dunia 3D Isometrik Konsisten (@react-three/fiber + Three.js) */}
      <Scene3D
        timeline={props.scene_timeline}
        beatTimings={beatTimings}
        models3d={props.models_3d}
      />

      {/* Layer 3: Badge Callout, Stiker Judul Miring & Tanda X/Centang (Safe Zone) */}
      <CalloutLayer
        title={props.title}
        activeBeat={activeScriptBeat}
        activeBeatTiming={activeBeatTiming}
        beatIndex={activeBeatIndex}
        totalBeats={props.script.beats.length}
      />

      {/* Layer 4: Subtitle Karaoke Per Kata (Merah / Hijau / Kuning) */}
      <SubtitleLayer
        activeBeat={activeScriptBeat}
        activeBeatTiming={activeBeatTiming}
        allWords={allWords}
      />
    </AbsoluteFill>
  );
};
