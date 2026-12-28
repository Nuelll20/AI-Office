import React from "react";
import { interpolate, Sequence, staticFile, useVideoConfig } from "remotion";
import { Audio } from "@remotion/media";
import type { BeatTimestamp, ExplainerBundleProps, ScriptBeat } from "./types";

function dbToGain(db: number): number {
  return Math.max(0, Math.min(2, Math.pow(10, db / 20)));
}

/** Mixer Audio Blueprint: VO (0 dB) + SFX per beat (-6 dB) + BGM santai (-22 dB). */
export const AudioLayer: React.FC<{
  readonly audio?: ExplainerBundleProps["audio"];
  readonly audioLevelsDb?: ExplainerBundleProps["audio_levels_db"];
  readonly beats: readonly ScriptBeat[];
  readonly beatTimings: readonly BeatTimestamp[];
}> = ({ audio, audioLevelsDb, beats, beatTimings }) => {
  const { fps, durationInFrames } = useVideoConfig();

  const voGain = dbToGain(audioLevelsDb?.voiceover ?? 0);
  const defaultSfxDb = audioLevelsDb?.sfx ?? -6;
  const bgmGain = dbToGain(audioLevelsDb?.bgm ?? -22);

  const beatById = new Map<number, ScriptBeat>();
  for (const b of beats) {
    beatById.set(b.beat_id, b);
  }

  return (
    <>
      {/* 1. Voiceover utama (0 dB) */}
      {audio?.voiceover_file ? (
        <Audio src={staticFile(audio.voiceover_file)} volume={voGain} />
      ) : null}

      {/* 2. SFX presisi tepat di awal setiap beat (-6 dB) */}
      {beatTimings.map((bt) => {
        const beat = beatById.get(bt.beat_id);
        const cue = beat?.sfx_cue;
        const sfxEntry = cue ? audio?.sfx_files?.[cue] : undefined;
        if (!sfxEntry?.file) return null;

        const startFrame = Math.max(0, Math.round(bt.start * fps));
        const sfxGain = dbToGain(sfxEntry.volume_db ?? defaultSfxDb);

        return (
          <Sequence
            key={`sfx-${bt.beat_id}-${cue}`}
            from={startFrame}
            name={`SFX ${cue} (Beat ${bt.beat_id})`}
          >
            <Audio src={staticFile(sfxEntry.file)} volume={sfxGain} />
          </Sequence>
        );
      })}

      {/* 3. BGM santai volume rendah (-22 dB) dengan fade-in & fade-out halus */}
      {audio?.bgm_file ? (
        <Audio
          src={staticFile(audio.bgm_file)}
          loop
          volume={(f) => {
            const fadeIn = interpolate(f, [0, Math.round(fps * 1.0)], [0, 1], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            });
            const fadeOut = interpolate(
              f,
              [
                Math.max(0, durationInFrames - Math.round(fps * 1.5)),
                durationInFrames,
              ],
              [1, 0],
              { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
            );
            return bgmGain * fadeIn * fadeOut;
          }}
        />
      ) : null}
    </>
  );
};
