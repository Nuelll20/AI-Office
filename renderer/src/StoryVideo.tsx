import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { TransitionSeries, linearTiming } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { StoryScene } from "./StoryScene";
import type { StoryBundleProps } from "./types";

export const StoryVideo: React.FC<StoryBundleProps> = ({
  scenes,
  transition_frames,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();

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

  const tf = Math.max(0, Math.min(12, transition_frames));

  return (
    <AbsoluteFill style={{ backgroundColor: "#14100d" }}>
      <AbsoluteFill style={{ opacity: bookendOpacity }}>
        <TransitionSeries>
          {scenes.map((scene, index) => (
            <React.Fragment key={scene.id}>
              <TransitionSeries.Sequence
                name={`Scene ${scene.id}`}
                durationInFrames={Math.max(30, scene.duration_frames)}
              >
                <StoryScene scene={scene} />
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
