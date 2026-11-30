import React from "react";
import { Composition, staticFile, type CalculateMetadataFunction } from "remotion";
import { StoryVideo } from "./StoryVideo";
import type { StoryBundleProps } from "./types";

const calculateMetadata: CalculateMetadataFunction<StoryBundleProps> = async ({
  props,
}) => {
  let effectiveProps = props;
  if (!effectiveProps.scenes || effectiveProps.scenes.length === 0) {
    try {
      const res = await fetch(staticFile("latest_bundle.json"));
      if (res.ok) {
        const loaded = (await res.json()) as StoryBundleProps;
        if (loaded && Array.isArray(loaded.scenes) && loaded.scenes.length > 0) {
          effectiveProps = loaded;
        }
      }
    } catch {
      // Tetap pakai defaultProps kosong bila belum ada bundle yang diekspor
    }
  }

  const fps = effectiveProps.fps || 30;
  const tf = Math.max(0, Math.min(12, effectiveProps.transition_frames ?? 8));
  const sceneSum = effectiveProps.scenes.reduce(
    (acc, sc) => acc + Math.max(30, sc.duration_frames),
    0,
  );
  const overlap = Math.max(0, effectiveProps.scenes.length - 1) * tf;
  const totalFrames = Math.max(30, sceneSum - overlap);

  return {
    durationInFrames: totalFrames,
    fps,
    width: 1080,
    height: 1920,
    props: effectiveProps,
    defaultOutName: `${effectiveProps.video_id || "story"}-final`,
  };
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="StoryVideo"
      component={StoryVideo}
      durationInFrames={150}
      fps={30}
      width={1080}
      height={1920}
      calculateMetadata={calculateMetadata}
      defaultProps={{
        video_id: "demo",
        title: "AI-Office Story",
        fps: 30,
        transition_frames: 8,
        scenes: [],
      }}
    />
  );
};
