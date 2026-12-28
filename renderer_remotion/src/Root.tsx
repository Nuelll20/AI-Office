import React from "react";
import {
  Composition,
  staticFile,
  type CalculateMetadataFunction,
} from "remotion";
import { IsometricExplainer } from "./IsometricExplainer";
import type { ExplainerBundleProps } from "./types";

const DEFAULT_DEMO_BUNDLE: ExplainerBundleProps = {
  video_id: "demo-rumah-l",
  title: "Kenapa Rumah L Lebih Nyaman",
  fps: 30,
  width: 1080,
  height: 1920,
  duration_sec: 12,
  duration_frames: 360,
  audio_levels_db: { voiceover: 0, sfx: -6, bgm: -22 },
  script: {
    title: "Kenapa Rumah L Lebih Nyaman",
    target_wps: 2.4,
    beats: [
      {
        beat_id: 1,
        type: "hook",
        text: "Kalau kamu bangun rumah di tengah tanah, sisanya cuma jadi 4 lajur sempit yang nggak kepakai.",
        highlight_words: [
          { word: "4", color: "danger" },
          { word: "nggak kepakai", color: "danger" },
        ],
        callout: {
          label: "contoh: tanah 15 x 20 m",
          style: "neutral",
          position: "top",
        },
        sfx_cue: "thud_drop",
      },
      {
        beat_id: 2,
        type: "solution",
        text: "Jadi rumahnya kamu geser ke pojok supaya sisa lahannya menyatu jadi taman lega.",
        highlight_words: [
          { word: "geser ke pojok", color: "solution" },
          { word: "taman lega", color: "solution" },
        ],
        callout: { label: "taman lega", style: "solution", position: "left" },
        sfx_cue: "slide_whoosh",
      },
    ],
  },
  scene_timeline: {
    video_id: "demo-rumah-l",
    base_world: {
      ground_size: [15, 20],
      ground_color: "#86EFAC",
      sky_color: "#E0F2FE",
      camera_preset: "isometric_front",
      objects: [
        {
          id: "house_main",
          type: "parametric_house",
          pos: [0, 0, 0],
          size: [7.5, 3.8, 9],
          color: "#F8FAFC",
          roof_color: "#EA580C",
          visible: true,
        },
        {
          id: "trees",
          type: "prefab_tree_cluster",
          pos: [-5, 0, 6],
          visible: true,
        },
      ],
    },
    beat_actions: [
      {
        beat_id: 1,
        camera: "top_down_tilt",
        atmosphere: "clear",
        animations: [{ target: "house_main", action: "drop_in", duration_sec: 0.6 }],
        overlays: [
          { type: "cross_mark", world_pos: [-5.5, 1.2, 0], color: "danger" },
          { type: "cross_mark", world_pos: [5.5, 1.2, 0], color: "danger" },
        ],
      },
      {
        beat_id: 2,
        camera: "isometric_front",
        atmosphere: "wind",
        animations: [
          {
            target: "house_main",
            action: "move_to",
            to: [2.5, 0, -4],
            duration_sec: 0.8,
          },
        ],
        overlays: [
          { type: "check_mark", world_pos: [-2.5, 1.8, 3.5], color: "solution" },
          { type: "arrow_wind", world_pos: [-1.5, 2.2, 1.5], color: "solution" },
        ],
      },
    ],
  },
  timestamps: {
    video_id: "demo-rumah-l",
    duration_sec: 11.4,
    beats: [
      {
        beat_id: 1,
        start: 0,
        end: 6.0,
        text: "Kalau kamu bangun rumah di tengah tanah, sisanya cuma jadi 4 lajur sempit yang nggak kepakai.",
        words: [
          { word: "Kalau", start: 0.0, end: 0.35, beat_id: 1 },
          { word: "kamu", start: 0.35, end: 0.65, beat_id: 1 },
          { word: "bangun", start: 0.65, end: 1.05, beat_id: 1 },
          { word: "rumah", start: 1.05, end: 1.45, beat_id: 1 },
          { word: "di", start: 1.45, end: 1.65, beat_id: 1 },
          { word: "tengah", start: 1.65, end: 2.05, beat_id: 1 },
          { word: "tanah,", start: 2.05, end: 2.55, beat_id: 1 },
          { word: "sisanya", start: 2.55, end: 3.05, beat_id: 1 },
          { word: "cuma", start: 3.05, end: 3.4, beat_id: 1 },
          { word: "jadi", start: 3.4, end: 3.7, beat_id: 1 },
          { word: "4", start: 3.7, end: 4.0, beat_id: 1 },
          { word: "lajur", start: 4.0, end: 4.4, beat_id: 1 },
          { word: "sempit", start: 4.4, end: 4.85, beat_id: 1 },
          { word: "yang", start: 4.85, end: 5.1, beat_id: 1 },
          { word: "nggak", start: 5.1, end: 5.5, beat_id: 1 },
          { word: "kepakai.", start: 5.5, end: 6.0, beat_id: 1 },
        ],
      },
      {
        beat_id: 2,
        start: 6.06,
        end: 11.4,
        text: "Jadi rumahnya kamu geser ke pojok supaya sisa lahannya menyatu jadi taman lega.",
        words: [
          { word: "Jadi", start: 6.06, end: 6.4, beat_id: 2 },
          { word: "rumahnya", start: 6.4, end: 6.9, beat_id: 2 },
          { word: "kamu", start: 6.9, end: 7.25, beat_id: 2 },
          { word: "geser", start: 7.25, end: 7.65, beat_id: 2 },
          { word: "ke", start: 7.65, end: 7.85, beat_id: 2 },
          { word: "pojok", start: 7.85, end: 8.3, beat_id: 2 },
          { word: "supaya", start: 8.3, end: 8.75, beat_id: 2 },
          { word: "sisa", start: 8.75, end: 9.1, beat_id: 2 },
          { word: "lahannya", start: 9.1, end: 9.65, beat_id: 2 },
          { word: "menyatu", start: 9.65, end: 10.15, beat_id: 2 },
          { word: "jadi", start: 10.15, end: 10.5, beat_id: 2 },
          { word: "taman", start: 10.5, end: 10.95, beat_id: 2 },
          { word: "lega.", start: 10.95, end: 11.4, beat_id: 2 },
        ],
      },
    ],
    words: [],
  },
};

const calculateMetadata: CalculateMetadataFunction<ExplainerBundleProps> = async ({
  props,
}) => {
  let effectiveProps = props;
  if (!effectiveProps?.script?.beats?.length || effectiveProps.video_id === "demo-rumah-l") {
    try {
      const res = await fetch(staticFile("latest_explainer_bundle.json"));
      if (res.ok) {
        const loaded = (await res.json()) as ExplainerBundleProps;
        if (loaded?.script?.beats?.length) {
          effectiveProps = loaded;
        }
      }
    } catch {
      // Pakai DEFAULT_DEMO_BUNDLE bila belum ada bundle terbaru
    }
  }

  const fps = effectiveProps.fps || 30;
  const durationFrames = Math.max(
    90,
    effectiveProps.duration_frames ||
      Math.ceil(((effectiveProps.timestamps?.duration_sec || 10) + 0.6) * fps),
  );

  return {
    durationInFrames: durationFrames,
    fps,
    width: effectiveProps.width || 1080,
    height: effectiveProps.height || 1920,
    props: effectiveProps,
    defaultOutName: `${effectiveProps.video_id || "explainer"}-final`,
  };
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="IsometricExplainer"
      component={IsometricExplainer}
      durationInFrames={360}
      fps={30}
      width={1080}
      height={1920}
      calculateMetadata={calculateMetadata}
      defaultProps={DEFAULT_DEMO_BUNDLE}
    />
  );
};
