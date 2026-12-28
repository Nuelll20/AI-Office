export type SemanticColor = "danger" | "solution" | "highlight" | "neutral";

export type CalloutPosition =
  | "top"
  | "top_left"
  | "left"
  | "center_left"
  | "upper_center";

export type HighlightWord = {
  readonly word: string;
  readonly color: SemanticColor;
};

export type BeatCallout = {
  readonly label: string;
  readonly style: SemanticColor;
  readonly position: CalloutPosition;
};

export type ScriptBeat = {
  readonly beat_id: number;
  readonly type: "hook" | "problem" | "solution" | "payoff" | "cta";
  readonly text: string;
  readonly highlight_words: readonly HighlightWord[];
  readonly callout?: BeatCallout | null;
  readonly sfx_cue: string;
};

export type ExplainerScript = {
  readonly schema?: string;
  readonly title: string;
  readonly target_wps: number;
  readonly beats: readonly ScriptBeat[];
  readonly description?: string;
  readonly hashtags?: readonly string[];
};

export type WorldObjectSpec = {
  readonly id: string;
  readonly type: string;
  readonly pos: readonly [number, number, number];
  readonly size?: readonly [number, number, number];
  readonly scale?: readonly [number, number, number];
  readonly color?: string;
  readonly roof_color?: string;
  readonly visible?: boolean;
};

export type BeatAnimation = {
  readonly target: string;
  readonly action:
    | "drop_in"
    | "move_to"
    | "scale_to"
    | "rotate_to"
    | "morph_to_l"
    | "highlight_pulse"
    | "show"
    | "hide";
  readonly duration_sec: number;
  readonly to?: readonly [number, number, number];
  readonly scale?: readonly [number, number, number];
  readonly rotation?: readonly [number, number, number];
  readonly color?: SemanticColor | string;
};

export type WorldOverlaySpec = {
  readonly type:
    | "cross_mark"
    | "check_mark"
    | "arrow_wind"
    | "arrow_sun"
    | "heat_glow"
    | "rain_zone"
    | "dimension_tag";
  readonly world_pos: readonly [number, number, number];
  readonly color?: SemanticColor | string;
  readonly label?: string;
};

export type BeatActionSpec = {
  readonly beat_id: number;
  readonly camera:
    | "isometric_front"
    | "isometric_side"
    | "top_down_tilt"
    | "low_angle_hero"
    | "close_up";
  readonly atmosphere?: "clear" | "sun_heat" | "rain" | "wind";
  readonly animations: readonly BeatAnimation[];
  readonly overlays: readonly WorldOverlaySpec[];
};

export type SceneTimeline = {
  readonly schema?: string;
  readonly video_id: string;
  readonly aspect?: string;
  readonly fps?: number;
  readonly visual_style?: string;
  readonly base_world: {
    readonly ground_size: readonly [number, number];
    readonly ground_color?: string;
    readonly sky_color?: string;
    readonly camera_preset: string;
    readonly objects: readonly WorldObjectSpec[];
  };
  readonly beat_actions: readonly BeatActionSpec[];
};

export type WordTimestamp = {
  readonly word: string;
  readonly start: number;
  readonly end: number;
  readonly beat_id: number;
};

export type BeatTimestamp = {
  readonly beat_id: number;
  readonly start: number;
  readonly end: number;
  readonly text: string;
  readonly words: readonly WordTimestamp[];
};

export type TimestampsData = {
  readonly video_id: string;
  readonly backend?: string;
  readonly duration_sec: number;
  readonly beats: readonly BeatTimestamp[];
  readonly words: readonly WordTimestamp[];
};

export type SfxFileEntry = {
  readonly file: string;
  readonly volume_db: number;
};

export type ExplainerBundleProps = {
  readonly schema?: string;
  readonly video_id: string;
  readonly title: string;
  readonly fps: number;
  readonly width: number;
  readonly height: number;
  readonly duration_sec: number;
  readonly duration_frames: number;
  readonly ui_palette?: Record<
    string,
    { readonly hex: string; readonly bg: string; readonly border: string }
  >;
  readonly audio_levels_db?: {
    readonly voiceover: number;
    readonly sfx: number;
    readonly bgm: number;
  };
  readonly audio?: {
    readonly voiceover_file?: string | null;
    readonly bgm_file?: string | null;
    readonly sfx_files?: Record<string, SfxFileEntry>;
  };
  readonly models_3d?: Record<string, string>;
  readonly script: ExplainerScript;
  readonly scene_timeline: SceneTimeline;
  readonly timestamps: TimestampsData;
};

export const SEMANTIC_COLORS: Record<
  SemanticColor,
  { readonly hex: string; readonly bg: string; readonly border: string }
> = {
  danger: { hex: "#EF4444", bg: "#DC2626", border: "#FCA5A5" },
  solution: { hex: "#22C55E", bg: "#16A34A", border: "#86EFAC" },
  highlight: { hex: "#FACC15", bg: "#CA8A04", border: "#FEF08A" },
  neutral: { hex: "#F8FAFC", bg: "#1E293B", border: "#CBD5E1" },
};
