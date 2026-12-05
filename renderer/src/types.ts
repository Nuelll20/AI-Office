export type RGB = [number, number, number];

export type ActorSpec =
  | {
      readonly species: "fish";
      readonly character_id: string;
      readonly state_id: string;
      readonly name: string;
      readonly body_color: RGB;
      readonly belly_color: RGB;
      readonly fin_color: RGB;
    }
  | {
      readonly species: "humanoid";
      readonly character_id: string;
      readonly state_id: string;
      readonly name: string;
      readonly age: "child" | "adult" | "elder";
      readonly is_female: boolean;
      readonly face_shape: "round" | "oval" | "square" | "chubby";
      readonly body_build: "slim" | "regular" | "sturdy";
      readonly skin: RGB;
      readonly nose_style: "button" | "small" | "long";
      readonly eye_style: "wide" | "classic" | "gentle";
      readonly hair_color: RGB;
      readonly hair_style:
        | "messy"
        | "neat"
        | "side_part"
        | "curly"
        | "bun"
        | "bob"
        | "ponytail"
        | "balding"
        | "hijab";
      readonly hijab_color: RGB | null;
      readonly headwear: "peci" | "cap" | "headband" | null;
      readonly facial_hair: "mustache_thin" | "mustache_thick" | "goatee" | null;
      readonly glasses_style: "round" | "square" | null;
      readonly outfit_style: "uniform" | "formal" | "home";
      readonly outfit_layer: "vest" | "apron" | "scarf" | "stripe" | null;
      readonly accent_color: RGB;
      readonly shirt_color: RGB;
      readonly pants_color: RGB;
      readonly shorts: boolean;
      readonly shoe_color: RGB;
      readonly socks: boolean;
    };

export type SceneActorData = {
  readonly asset_id: string;
  readonly character_id: string;
  readonly name: string;
  readonly spec: ActorSpec;
  readonly x: number;
  readonly y: number;
  readonly scale: number;
  readonly facing: "left" | "right";
  readonly expression: string;
  readonly pose:
    | "idle"
    | "write"
    | "walk"
    | "hold"
    | "sleep"
    | "hug"
    | "sad";
  readonly has_backpack?: boolean;
};

export type ScenePropData = {
  readonly asset_id: string;
  readonly name: string;
  readonly file: string | null;
  readonly x: number;
  readonly y: number;
  readonly scale: number;
};

export type LineTiming = {
  readonly index: number;
  readonly speaker: string | null;
  readonly speaker_label: string;
  readonly text: string;
  readonly emotion?: string;
  readonly start: number;
  readonly end: number;
};

export type SubtitleCue = {
  readonly start: number;
  readonly end: number;
  readonly speaker_label: string;
  readonly text: string;
};

export type StorybookShot = {
  readonly shot_id: string;
  readonly file: string;
  readonly video_file?: string | null;
  readonly start_frame: number;
  readonly duration_frames: number;
  readonly camera_preset:
    | "slow_push_in"
    | "slow_pull_out"
    | "pan_right"
    | "pan_left"
    | "gentle_drift";
  readonly framing: string;
};

export type AtmosphereKind =
  | "rain"
  | "lamp"
  | "sunbeams"
  | "bubbles"
  | "celebration"
  | "none";

export type SceneBundle = {
  readonly id: number;
  readonly beat_id: string;
  readonly location_id?: string;
  readonly time_label: string;
  readonly action: string;
  readonly shot: "wide" | "medium" | "close_up" | "detail";
  readonly camera_motion: "static" | "push_in" | "pan_left" | "pan_right";
  readonly lighting_mode: "warm" | "day" | "night" | "dark" | "dusk";
  readonly atmosphere?: AtmosphereKind;
  readonly is_indoor: boolean;
  readonly is_seated_desk: boolean;
  readonly show_notebook_insert: boolean;
  readonly is_walking: boolean;
  readonly is_sleeping: boolean;
  readonly background_file: string | null;
  readonly background_is_interior?: boolean;
  readonly shots?: readonly StorybookShot[];
  readonly audio_file: string | null;
  readonly duration_sec: number;
  readonly duration_frames: number;
  readonly rms: readonly number[];
  readonly actors: readonly SceneActorData[];
  readonly props: readonly ScenePropData[];
  readonly lines: readonly LineTiming[];
  readonly subtitles: readonly SubtitleCue[];
};

export type StoryBundleProps = {
  readonly video_id: string;
  readonly title: string;
  readonly fps: number;
  readonly transition_frames: number;
  readonly render_mode?: "toon3d" | "storybook" | "rig";
  readonly bgm_file?: string | null;
  readonly scenes: readonly SceneBundle[];
};
