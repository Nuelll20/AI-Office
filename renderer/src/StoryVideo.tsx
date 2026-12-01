import React, { useMemo } from "react";
import {
  AbsoluteFill,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Audio } from "@remotion/media";
import { TransitionSeries, linearTiming } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { StoryScene } from "./StoryScene";
import { StorybookScene } from "./StorybookScene";
import { Toon3DScene } from "./toon3d/Toon3DScene";
import type { StoryBundleProps } from "./types";

export const StoryVideo: React.FC<StoryBundleProps> = ({
  title,
  scenes,
  transition_frames,
  render_mode,
  bgm_file,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const tf = Math.max(0, Math.min(12, transition_frames));

  // Bangun peta RMS global per frame untuk auto-ducking BGM lembut saat ada dialog/narasi
  const globalSpeechRms = useMemo(() => {
    const arr = new Float32Array(Math.max(1, durationInFrames));
    let offset = 0;
    for (let i = 0; i < scenes.length; i++) {
      const sc = scenes[i];
      const dur = Math.max(30, sc.duration_frames);
      for (let f = 0; f < sc.rms.length && offset + f < arr.length; f++) {
        if (sc.rms[f] > arr[offset + f]) {
          arr[offset + f] = sc.rms[f];
        }
      }
      offset += dur - (i < scenes.length - 1 ? tf : 0);
    }
    return arr;
  }, [scenes, durationInFrames, tf]);

  // Fade-in lembut hanya di awal video & fade-out lembut hanya di akhir video
  const bookendOpacity = interpolate(
    frame,
    [0, 10, Math.max(11, durationInFrames - 14), durationInFrames],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  if (!scenes.length) {
    return (
      <AbsoluteFill
        style={{
          backgroundColor: "#241b16",
          color: "#f7eddc",
          justifyContent: "center",
          alignItems: "center",
          fontSize: 42,
          fontFamily: "Segoe UI, Arial, sans-serif",
        }}
      >
        Belum ada scene pada render bundle.
      </AbsoluteFill>
    );
  }

  // Volume BGM dinamis: pelan & hangat saat dialog aktif, sedikit naik saat jeda hening
  const bgmVolume = (f: number) => {
    const fadeIn = interpolate(f, [0, Math.round(fps * 1.5)], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
    const fadeOut = interpolate(
      f,
      [Math.max(0, durationInFrames - Math.round(fps * 2.2)), durationInFrames],
      [1, 0],
      { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
    );
    // Cek jendela +-10 frame di sekitar f agar ducking halus (tidak naik-turun kasar)
    let peak = 0;
    const f0 = Math.max(0, f - 10);
    const f1 = Math.min(globalSpeechRms.length - 1, f + 10);
    for (let k = f0; k <= f1; k++) {
      if (globalSpeechRms[k] > peak) peak = globalSpeechRms[k];
    }
    const baseLevel = peak > 0.018 ? 0.24 : 0.44;
    return baseLevel * fadeIn * fadeOut;
  };

  return (
    <AbsoluteFill style={{ backgroundColor: "#14100d" }}>
      {/* Musik latar instrumental kontinu lintas-scene dengan auto-ducking */}
      {bgm_file ? (
        <Audio src={staticFile(bgm_file)} volume={bgmVolume} />
      ) : null}

      <AbsoluteFill style={{ opacity: bookendOpacity }}>
        <TransitionSeries>
          {scenes.map((scene, index) => (
            <React.Fragment key={scene.id}>
              <TransitionSeries.Sequence
                name={`Scene ${scene.id}`}
                durationInFrames={Math.max(30, scene.duration_frames)}
              >
                {render_mode === "toon3d" ? (
                  <Toon3DScene scene={scene} storyTitle={title} />
                ) : render_mode === "storybook" && (scene.shots?.length ?? 0) > 0 ? (
                  <StorybookScene scene={scene} storyTitle={title} />
                ) : (
                  <StoryScene scene={scene} storyTitle={title} />
                )}
              </TransitionSeries.Sequence>
              {tf > 0 && index < scenes.length - 1 ? (
                <TransitionSeries.Transition
                  presentation={fade()}
                  timing={linearTiming({ durationInFrames: tf })}
                />
              ) : null}
            </React.Fragment>
          ))}
        </TransitionSeries>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
