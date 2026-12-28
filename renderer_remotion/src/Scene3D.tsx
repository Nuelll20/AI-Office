import React, { Suspense, useMemo } from "react";
import { useThree } from "@react-three/fiber";
import { useGLTF } from "@react-three/drei";
import { ThreeCanvas } from "@remotion/three";
import { staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import {
  SEMANTIC_COLORS,
  type BeatActionSpec,
  type BeatTimestamp,
  type SceneTimeline,
  type SemanticColor,
  type WorldObjectSpec,
  type WorldOverlaySpec,
} from "./types";

type Vec3 = [number, number, number];

type ComputedObjectState = {
  readonly spec: WorldObjectSpec;
  readonly pos: Vec3;
  readonly scale: Vec3;
  readonly rotation: Vec3;
  readonly visible: boolean;
  readonly pulseColor: string | null;
  readonly pulseIntensity: number;
};

const CAMERA_PRESETS: Record<string, { pos: Vec3; target: Vec3 }> = {
  isometric_front: { pos: [17, 15, 19], target: [0, 1.5, 0] },
  isometric_side: { pos: [-18, 14, 16], target: [0, 1.5, 0] },
  top_down_tilt: { pos: [3, 27, 13], target: [0, 0.5, 0] },
  low_angle_hero: { pos: [13, 8.5, 16], target: [0, 2.2, 0] },
  close_up: { pos: [10, 9.5, 11], target: [0, 1.8, 0] },
};

function easeOutCubic(t: number): number {
  const c = Math.max(0, Math.min(1, t));
  return 1 - Math.pow(1 - c, 3);
}

function easeOutBounce(t: number): number {
  const x = Math.max(0, Math.min(1, t));
  const n1 = 7.5625;
  const d1 = 2.75;
  if (x < 1 / d1) return n1 * x * x;
  if (x < 2 / d1) {
    const u = x - 1.5 / d1;
    return n1 * u * u + 0.75;
  }
  if (x < 2.5 / d1) {
    const u = x - 2.25 / d1;
    return n1 * u * u + 0.9375;
  }
  const u = x - 2.625 / d1;
  return n1 * u * u + 0.984375;
}

function lerpNum(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function lerpVec3(a: Vec3, b: Vec3, t: number): Vec3 {
  return [lerpNum(a[0], b[0], t), lerpNum(a[1], b[1], t), lerpNum(a[2], b[2], t)];
}

function resolveColorHex(c?: string): string {
  if (!c) return "#22C55E";
  if (c in SEMANTIC_COLORS) {
    return SEMANTIC_COLORS[c as SemanticColor].hex;
  }
  return c;
}

/** Hitung posisi & visibilitas kumulatif semua objek di base_world secara deterministik di waktu t. */
function computeWorldStates(
  timeline: SceneTimeline,
  beatTimings: readonly BeatTimestamp[],
  currentTimeSec: number,
): {
  objects: ComputedObjectState[];
  activeAction: BeatActionSpec | null;
  activeBeatLocalSec: number;
  cameraPos: Vec3;
  cameraTarget: Vec3;
} {
  const stateMap = new Map<
    string,
    {
      spec: WorldObjectSpec;
      pos: Vec3;
      scale: Vec3;
      rotation: Vec3;
      visible: boolean;
      pulseColor: string | null;
      pulseIntensity: number;
    }
  >();

  for (const obj of timeline.base_world.objects) {
    stateMap.set(obj.id, {
      spec: obj,
      pos: [obj.pos[0], obj.pos[1], obj.pos[2]],
      scale: obj.scale ? [obj.scale[0], obj.scale[1], obj.scale[2]] : [1, 1, 1],
      rotation: [0, 0, 0],
      visible: obj.visible !== false,
      pulseColor: null,
      pulseIntensity: 0,
    });
  }

  const actionsByBeat = new Map<number, BeatActionSpec>();
  for (const act of timeline.beat_actions) {
    actionsByBeat.set(act.beat_id, act);
  }

  const defaultCamKey = timeline.base_world.camera_preset || "isometric_front";
  let prevCam = CAMERA_PRESETS[defaultCamKey] || CAMERA_PRESETS.isometric_front;
  let curCam = prevCam;
  let camBlend = 1;
  let activeAction: BeatActionSpec | null = null;
  let activeBeatLocalSec = 0;

  for (const bt of beatTimings) {
    if (currentTimeSec < bt.start - 0.001) {
      break;
    }
    const act = actionsByBeat.get(bt.beat_id);
    if (!act) continue;

    const localSec = Math.max(0, currentTimeSec - bt.start);
    const isPastBeat = currentTimeSec > bt.end;
    activeAction = act;
    activeBeatLocalSec = localSec;

    const nextCam = CAMERA_PRESETS[act.camera] || prevCam;
    if (!isPastBeat) {
      curCam = nextCam;
      camBlend = easeOutCubic(localSec / 0.75);
    } else {
      prevCam = nextCam;
      curCam = nextCam;
      camBlend = 1;
    }

    for (const anim of act.animations) {
      const st = stateMap.get(anim.target);
      if (!st) continue;
      const dur = Math.max(0.15, anim.duration_sec || 0.65);
      const p = isPastBeat ? 1 : Math.max(0, Math.min(1, localSec / dur));
      const eased = easeOutCubic(p);

      switch (anim.action) {
        case "show":
          st.visible = true;
          if (!isPastBeat) {
            const s = easeOutBounce(p);
            st.scale = [st.scale[0] * s, st.scale[1] * s, st.scale[2] * s];
          }
          break;
        case "hide":
          if (p >= 0.95) st.visible = false;
          break;
        case "drop_in": {
          st.visible = true;
          const dropOffset = (1 - easeOutBounce(p)) * 7.5;
          st.pos = [st.pos[0], st.pos[1] + dropOffset, st.pos[2]];
          break;
        }
        case "move_to":
          if (anim.to) {
            st.pos = lerpVec3(st.pos, [anim.to[0], anim.to[1], anim.to[2]], eased);
          }
          break;
        case "scale_to":
          if (anim.scale) {
            st.scale = lerpVec3(
              st.scale,
              [anim.scale[0], anim.scale[1], anim.scale[2]],
              eased,
            );
          }
          break;
        case "rotate_to":
          if (anim.rotation) {
            st.rotation = lerpVec3(
              st.rotation,
              [anim.rotation[0], anim.rotation[1], anim.rotation[2]],
              eased,
            );
          }
          break;
        case "highlight_pulse":
          if (!isPastBeat) {
            st.pulseColor = resolveColorHex(anim.color || "danger");
            st.pulseIntensity = 0.28 + 0.25 * Math.sin(localSec * 9);
          }
          break;
        default:
          break;
      }
    }
  }

  return {
    objects: Array.from(stateMap.values()),
    activeAction,
    activeBeatLocalSec,
    cameraPos: lerpVec3(prevCam.pos, curCam.pos, camBlend),
    cameraTarget: lerpVec3(prevCam.target, curCam.target, camBlend),
  };
}

/** Sinkronkan kamera Three.js dengan posisi target deterministik setiap frame. */
const CameraRig: React.FC<{ pos: Vec3; target: Vec3 }> = ({ pos, target }) => {
  const { camera } = useThree();
  camera.position.set(pos[0], pos[1], pos[2]);
  camera.lookAt(target[0], target[1], target[2]);
  return null;
};

/** Loader GLB opsional jika user sudah meletakkan prefab CC0 di assets/models_3d/. */
const GlbPrefab: React.FC<{ file: string }> = ({ file }) => {
  const gltf = useGLTF(staticFile(file));
  const cloned = useMemo(() => gltf.scene.clone(true), [gltf.scene]);
  return <primitive object={cloned} castShadow receiveShadow />;
};

/** Komponen 3D parametrik & low-poly fallback untuk setiap tipe objek di scene_timeline.json. */
const ProceduralObjectMesh: React.FC<{
  state: ComputedObjectState;
  timeSec: number;
}> = ({ state, timeSec }) => {
  const { spec, pulseColor, pulseIntensity } = state;
  const size: Vec3 = spec.size ? [spec.size[0], spec.size[1], spec.size[2]] : [3, 2, 3];
  const baseColor = spec.color || "#F8FAFC";
  const roofColor = spec.roof_color || "#EA580C";
  const emissive = pulseColor || "#000000";
  const emissiveIntensity = pulseColor ? pulseIntensity : 0;

  switch (spec.type) {
    case "parametric_house":
    case "parametric_house_l": {
      const [w, h, d] = size;
      return (
        <group>
          {/* Pondasi tipis */}
          <mesh position={[0, 0.12, 0]} castShadow receiveShadow>
            <boxGeometry args={[w + 0.35, 0.24, d + 0.35]} />
            <meshStandardMaterial color="#94A3B8" roughness={0.85} />
          </mesh>
          {/* Dinding utama */}
          <mesh position={[0, h * 0.5 + 0.24, 0]} castShadow receiveShadow>
            <boxGeometry args={[w, h, d]} />
            <meshStandardMaterial
              color={baseColor}
              roughness={0.78}
              emissive={emissive}
              emissiveIntensity={emissiveIntensity}
            />
          </mesh>
          {/* Atap pelana / limas low-poly */}
          <mesh
            position={[0, h + 1.05, 0]}
            rotation={[0, Math.PI / 4, 0]}
            castShadow
            receiveShadow
          >
            <coneGeometry args={[Math.max(w, d) * 0.74, 1.85, 4]} />
            <meshStandardMaterial color={roofColor} roughness={0.68} />
          </mesh>
          {/* Pintu kayu depan */}
          <mesh position={[0, 1.15, d * 0.5 + 0.04]} castShadow>
            <boxGeometry args={[1.15, 1.9, 0.1]} />
            <meshStandardMaterial color="#92400E" roughness={0.75} />
          </mesh>
          {/* Jendela kiri & kanan */}
          <mesh position={[-w * 0.28, h * 0.55, d * 0.5 + 0.04]}>
            <boxGeometry args={[1.2, 1.1, 0.08]} />
            <meshStandardMaterial color="#38BDF8" roughness={0.25} metalness={0.15} />
          </mesh>
          <mesh position={[w * 0.28, h * 0.55, d * 0.5 + 0.04]}>
            <boxGeometry args={[1.2, 1.1, 0.08]} />
            <meshStandardMaterial color="#38BDF8" roughness={0.25} metalness={0.15} />
          </mesh>
          {/* Jendela sisi samping untuk ventilasi silang */}
          <mesh position={[-w * 0.5 - 0.04, h * 0.55, 0]}>
            <boxGeometry args={[0.08, 1.1, 2.2]} />
            <meshStandardMaterial color="#7DD3FC" roughness={0.25} />
          </mesh>
        </group>
      );
    }

    case "parametric_roof_overhang": {
      const [w, h, d] = size;
      return (
        <mesh position={[0, h * 0.5, 0]} castShadow receiveShadow>
          <boxGeometry args={[w, h, d]} />
          <meshStandardMaterial
            color={spec.color || "#C2410C"}
            roughness={0.65}
            emissive={emissive}
            emissiveIntensity={emissiveIntensity}
          />
        </mesh>
      );
    }

    case "parametric_pool": {
      const [w, h, d] = size;
      return (
        <group>
          <mesh position={[0, h * 0.5, 0]} receiveShadow>
            <boxGeometry args={[w + 0.4, h, d + 0.4]} />
            <meshStandardMaterial color="#CBD5E1" roughness={0.8} />
          </mesh>
          <mesh position={[0, h + 0.02, 0]} receiveShadow>
            <boxGeometry args={[w, 0.08, d]} />
            <meshStandardMaterial
              color={spec.color || "#38BDF8"}
              roughness={0.15}
              metalness={0.2}
            />
          </mesh>
        </group>
      );
    }

    case "prefab_tree_cluster": {
      const trees: Vec3[] = [
        [0, 0, 0],
        [1.4, 0, -0.9],
        [-1.1, 0, 1.1],
      ];
      return (
        <group>
          {trees.map((tp, idx) => {
            const sway = Math.sin(timeSec * 2.2 + idx * 1.4) * 0.04;
            return (
              <group key={idx} position={tp} rotation={[0, 0, sway]}>
                <mesh position={[0, 0.75, 0]} castShadow>
                  <cylinderGeometry args={[0.16, 0.24, 1.5, 6]} />
                  <meshStandardMaterial color="#78350F" roughness={0.9} />
                </mesh>
                <mesh position={[0, 2.05, 0]} castShadow>
                  <dodecahedronGeometry args={[0.95 - idx * 0.1, 0]} />
                  <meshStandardMaterial
                    color={idx % 2 === 0 ? "#22C55E" : "#16A34A"}
                    roughness={0.82}
                  />
                </mesh>
              </group>
            );
          })}
        </group>
      );
    }

    case "prefab_chibi": {
      const bob = Math.abs(Math.sin(timeSec * 3.5)) * 0.12;
      return (
        <group position={[0, bob, 0]}>
          {/* Badan */}
          <mesh position={[0, 0.85, 0]} castShadow>
            <capsuleGeometry args={[0.38, 0.55, 6, 12]} />
            <meshStandardMaterial
              color="#2563EB"
              roughness={0.75}
              emissive={emissive}
              emissiveIntensity={emissiveIntensity}
            />
          </mesh>
          {/* Kepala */}
          <mesh position={[0, 1.75, 0]} castShadow>
            <sphereGeometry args={[0.48, 16, 16]} />
            <meshStandardMaterial color="#FED7AA" roughness={0.8} />
          </mesh>
          {/* Topi kuning host */}
          <mesh position={[0, 2.12, 0]} castShadow>
            <cylinderGeometry args={[0.42, 0.48, 0.26, 12]} />
            <meshStandardMaterial color="#FACC15" roughness={0.65} />
          </mesh>
        </group>
      );
    }

    case "prefab_cloud": {
      const drift = Math.sin(timeSec * 0.6) * 1.1;
      return (
        <group position={[drift, 0, 0]}>
          <mesh position={[0, 0, 0]}>
            <sphereGeometry args={[1.1, 12, 12]} />
            <meshStandardMaterial color="#FFFFFF" roughness={0.95} />
          </mesh>
          <mesh position={[1.0, -0.15, 0.2]}>
            <sphereGeometry args={[0.85, 12, 12]} />
            <meshStandardMaterial color="#F8FAFC" roughness={0.95} />
          </mesh>
          <mesh position={[-0.95, -0.2, -0.1]}>
            <sphereGeometry args={[0.8, 12, 12]} />
            <meshStandardMaterial color="#F8FAFC" roughness={0.95} />
          </mesh>
        </group>
      );
    }

    case "prefab_car": {
      return (
        <group>
          <mesh position={[0, 0.5, 0]} castShadow>
            <boxGeometry args={[1.8, 0.65, 3.2]} />
            <meshStandardMaterial color={spec.color || "#F59E0B"} roughness={0.5} />
          </mesh>
          <mesh position={[0, 1.0, -0.15]} castShadow>
            <boxGeometry args={[1.5, 0.55, 1.6]} />
            <meshStandardMaterial color="#E0F2FE" roughness={0.3} />
          </mesh>
        </group>
      );
    }

    default: {
      const [w, h, d] = size;
      return (
        <mesh position={[0, h * 0.5, 0]} castShadow receiveShadow>
          <boxGeometry args={[w, h, d]} />
          <meshStandardMaterial
            color={baseColor}
            roughness={0.75}
            emissive={emissive}
            emissiveIntensity={emissiveIntensity}
          />
        </mesh>
      );
    }
  }
};

/** Render 3D world-space overlay (tanda X merah, centang hijau, panah angin/matahari, hujan). */
const WorldOverlay3D: React.FC<{
  overlay: WorldOverlaySpec;
  timeSec: number;
  localSec: number;
}> = ({ overlay, timeSec, localSec }) => {
  const pop = easeOutBounce(Math.min(1, localSec / 0.45));
  const color = resolveColorHex(overlay.color);
  const [x, y, z] = overlay.world_pos;
  const floatY = Math.sin(timeSec * 3.5 + x) * 0.16;

  if (overlay.type === "cross_mark") {
    return (
      <group position={[x, y + floatY, z]} scale={[pop, pop, pop]}>
        <mesh rotation={[0, 0, Math.PI / 4]} castShadow>
          <boxGeometry args={[1.6, 0.32, 0.32]} />
          <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.25} />
        </mesh>
        <mesh rotation={[0, 0, -Math.PI / 4]} castShadow>
          <boxGeometry args={[1.6, 0.32, 0.32]} />
          <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.25} />
        </mesh>
      </group>
    );
  }

  if (overlay.type === "check_mark") {
    return (
      <group position={[x, y + floatY, z]} scale={[pop, pop, pop]}>
        <mesh position={[-0.38, -0.12, 0]} rotation={[0, 0, -Math.PI / 4]} castShadow>
          <boxGeometry args={[0.8, 0.3, 0.3]} />
          <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.3} />
        </mesh>
        <mesh position={[0.35, 0.18, 0]} rotation={[0, 0, Math.PI / 4]} castShadow>
          <boxGeometry args={[1.55, 0.3, 0.3]} />
          <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.3} />
        </mesh>
      </group>
    );
  }

  if (overlay.type === "arrow_wind") {
    const glide = ((timeSec * 2.2) % 2.4) - 1.2;
    return (
      <group position={[x + glide, y, z]} rotation={[0, Math.PI / 4, 0]} scale={[pop, pop, pop]}>
        <mesh position={[0, 0, 0]}>
          <cylinderGeometry args={[0.14, 0.14, 2.2, 8]} />
          <meshStandardMaterial color="#38BDF8" emissive="#0284C7" emissiveIntensity={0.35} />
        </mesh>
        <mesh position={[0, 1.3, 0]}>
          <coneGeometry args={[0.38, 0.75, 8]} />
          <meshStandardMaterial color="#38BDF8" emissive="#0284C7" emissiveIntensity={0.35} />
        </mesh>
      </group>
    );
  }

  if (overlay.type === "arrow_sun" || overlay.type === "heat_glow") {
    const pulse = 1 + 0.14 * Math.sin(timeSec * 6.5);
    return (
      <group position={[x, y, z]} scale={[pop * pulse, pop * pulse, pop * pulse]}>
        <mesh>
          <sphereGeometry args={[0.95, 16, 16]} />
          <meshStandardMaterial
            color="#EF4444"
            emissive="#F97316"
            emissiveIntensity={0.75}
            transparent
            opacity={0.72}
          />
        </mesh>
      </group>
    );
  }

  return null;
};

/** Partikel hujan 3D deterministik saat atmosphere === "rain". */
const RainParticles3D: React.FC<{ timeSec: number }> = ({ timeSec }) => {
  const drops = useMemo(
    () =>
      Array.from({ length: 42 }, (_, i) => ({
        x: ((i * 3.7) % 14) - 7,
        z: ((i * 5.3) % 16) - 8,
        offset: (i * 0.37) % 1,
      })),
    [],
  );

  return (
    <group>
      {drops.map((d, i) => {
        const y = 9.5 - (((timeSec * 1.9 + d.offset) % 1) * 9.5);
        return (
          <mesh key={i} position={[d.x, y, d.z]}>
            <cylinderGeometry args={[0.04, 0.04, 0.85, 5]} />
            <meshStandardMaterial color="#60A5FA" transparent opacity={0.75} />
          </mesh>
        );
      })}
    </group>
  );
};

export const Scene3D: React.FC<{
  readonly timeline: SceneTimeline;
  readonly beatTimings: readonly BeatTimestamp[];
  readonly models3d?: Record<string, string>;
}> = ({ timeline, beatTimings, models3d }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const timeSec = frame / fps;

  const computed = useMemo(
    () => computeWorldStates(timeline, beatTimings, timeSec),
    [timeline, beatTimings, timeSec],
  );

  const [groundW, groundD] = timeline.base_world.ground_size || [15, 20];
  const skyColor =
    computed.activeAction?.atmosphere === "rain"
      ? "#CBD5E1"
      : computed.activeAction?.atmosphere === "sun_heat"
        ? "#FEF3C7"
        : timeline.base_world.sky_color || "#E0F2FE";

  return (
    <ThreeCanvas
      width={width}
      height={height}
      shadows
      dpr={1}
      camera={{ fov: 36, near: 0.1, far: 150, position: [17, 15, 19] }}
      style={{ position: "absolute", inset: 0 }}
    >
      <color attach="background" args={[skyColor]} />
      <CameraRig pos={computed.cameraPos} target={computed.cameraTarget} />

      {/* Pencahayaan bright daylight + soft shadows sesuai standar Agus */}
      <ambientLight intensity={0.62} />
      <hemisphereLight args={["#FFFFFF", "#94A3B8", 0.55]} />
      <directionalLight
        position={[16, 26, 14]}
        intensity={1.35}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-camera-left={-18}
        shadow-camera-right={18}
        shadow-camera-top={18}
        shadow-camera-bottom={-18}
      />

      {/* Diorama base tanah + pinggiran bevel potongan arsitektur */}
      <group>
        <mesh position={[0, -0.35, 0]} receiveShadow>
          <boxGeometry args={[groundW, 0.7, groundD]} />
          <meshStandardMaterial
            color={timeline.base_world.ground_color || "#86EFAC"}
            roughness={0.9}
          />
        </mesh>
        <mesh position={[0, -0.95, 0]} receiveShadow>
          <boxGeometry args={[groundW + 0.5, 0.5, groundD + 0.5]} />
          <meshStandardMaterial color="#D6D3D1" roughness={0.95} />
        </mesh>
        <gridHelper
          args={[Math.max(groundW, groundD), 15, "#4ADE80", "#BBF7D0"]}
          position={[0, 0.02, 0]}
        />
      </group>

      {/* Semua objek 3D di base_world */}
      {computed.objects.map((objState) => {
        if (!objState.visible) return null;
        const glbFile = models3d?.[objState.spec.type];
        return (
          <group
            key={objState.spec.id}
            position={objState.pos}
            scale={objState.scale}
            rotation={objState.rotation}
          >
            {glbFile ? (
              <Suspense
                fallback={
                  <ProceduralObjectMesh state={objState} timeSec={timeSec} />
                }
              >
                <GlbPrefab file={glbFile} />
              </Suspense>
            ) : (
              <ProceduralObjectMesh state={objState} timeSec={timeSec} />
            )}
          </group>
        );
      })}

      {/* 3D World Overlays (tanda X, centang, panah angin, panas) */}
      {computed.activeAction?.overlays?.map((ov, idx) => (
        <WorldOverlay3D
          key={`${computed.activeAction?.beat_id}-${idx}`}
          overlay={ov}
          timeSec={timeSec}
          localSec={computed.activeBeatLocalSec}
        />
      ))}

      {/* Efek hujan 3D */}
      {computed.activeAction?.atmosphere === "rain" ? (
        <RainParticles3D timeSec={timeSec} />
      ) : null}
    </ThreeCanvas>
  );
};
