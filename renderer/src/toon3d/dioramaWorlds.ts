/**
 * Pembangun dunia 3D Diorama Low-Poly Toon gaya D'Mation Studio (Three.js).
 *
 * Membangun lingkungan 3D nyata dengan bayangan matahari tajam, atap genteng terakota,
 * pohon pisang/kelapa bergaya balok dengan daun silang, ruang rumah kayu + lampu minyak menyala,
 * jalan kampung, ruang kelas sekolah, toko keluarga, terumbu karang bawah laut, hingga kota modern.
 */
import * as THREE from "three";
import type { SceneBundle } from "../types";
import {
  buildCSWorld,
  inferCSWorldKind,
  type BuiltCSWorld,
  type CSWorldKind,
} from "./csWorlds";

export type WorldKind =
  | CSWorldKind
  | "house_interior"
  | "village_yard"
  | "village_lane"
  | "classroom"
  | "shop"
  | "underwater"
  | "city";

export type BuiltWorld = {
  readonly kind: WorldKind;
  readonly lampLight: THREE.PointLight | null;
  readonly lampFlame: THREE.Mesh | null;
  readonly writingPencil: THREE.Object3D | null;
  readonly csWorld: BuiltCSWorld | null;
  readonly sunLight: THREE.DirectionalLight;
  readonly animatedMeshes: Array<{
    mesh: THREE.Object3D;
    kind: "sway" | "bubble" | "cloud" | "bystander";
    basePos: THREE.Vector3;
    phase: number;
  }>;
  readonly disposables: Array<{ dispose: () => void }>;
};

export function inferWorldKind(scene: SceneBundle): WorldKind {
  const csKind = inferCSWorldKind(scene);
  if (csKind) {
    return csKind;
  }
  const combined = `${scene.action} ${scene.beat_id} ${scene.time_label} ${scene.background_file ?? ""}`.toLowerCase();
  if (/\b(toko|warung|etalase|usaha|jualan|bingkai)\b/.test(combined) || (scene.background_file ?? "").toLowerCase().includes("toko")) {
    return "shop";
  }
  if (/\b(sekolah|kelas|bangku|papan tulis|olimpiade|ujian|guru)\b/.test(combined) || (scene.background_file ?? "").toLowerCase().includes("sekolah")) {
    return "classroom";
  }
  if (scene.atmosphere === "bubbles" || /\b(terumbu|karang|laut|bawah air|ikan|samudra)\b/.test(combined)) {
    return "underwater";
  }
  if (scene.is_walking || /\b(jalan|gang|menyusuri|menuju sekolah)\b/.test(combined)) {
    return "village_lane";
  }
  if (scene.is_seated_desk || scene.is_sleeping || scene.is_indoor) {
    return "house_interior";
  }
  if (/\b(kota|gedung|kantor|apartemen)\b/.test(combined)) {
    return "city";
  }
  return "village_yard";
}

function makeNoiseTexture(
  baseHex: string,
  dotHexA: string,
  dotHexB: string,
  size = 256,
  repeat = 6,
  seed = 17,
): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = size;
  c.height = size;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = baseHex;
  ctx.fillRect(0, 0, size, size);
  let s = seed;
  const rand = () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 0xffffffff;
  };
  for (let i = 0; i < 240; i++) {
    ctx.fillStyle = i % 2 === 0 ? dotHexA : dotHexB;
    ctx.globalAlpha = 0.14 + rand() * 0.16;
    ctx.beginPath();
    ctx.arc(rand() * size, rand() * size, 3 + rand() * 14, 0, Math.PI * 2);
    ctx.fill();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeat, repeat);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeRoofTileTexture(): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 256;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = "#c84f1e";
  ctx.fillRect(0, 0, 256, 256);
  const cols = 8;
  const rows = 8;
  const cw = 256 / cols;
  const rh = 256 / rows;
  for (let r = 0; r < rows; r++) {
    for (let col = 0; col < cols; col++) {
      const x = col * cw;
      const y = r * rh;
      ctx.fillStyle = (r + col) % 2 === 0 ? "#d35924" : "#b84318";
      ctx.beginPath();
      ctx.arc(x + cw * 0.5, y + rh * 0.72, cw * 0.48, 0, Math.PI);
      ctx.fill();
      ctx.strokeStyle = "rgba(40, 18, 12, 0.42)";
      ctx.lineWidth = 2.5;
      ctx.stroke();
    }
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(3, 2);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeWoodPlankTexture(base = "#8f5c34", seam = "#4e2e18"): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 256;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = base;
  ctx.fillRect(0, 0, 256, 256);
  for (let y = 0; y < 256; y += 32) {
    ctx.fillStyle = y % 64 === 0 ? "rgba(255,235,205,0.06)" : "rgba(30,14,6,0.08)";
    ctx.fillRect(0, y, 256, 32);
    ctx.strokeStyle = seam;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(256, y);
    ctx.stroke();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(4, 3);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeSketchbookTexture(): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 192;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = "#faf3e3";
  ctx.fillRect(0, 0, 256, 192);
  // Garis tengah lipatan buku
  ctx.strokeStyle = "#c9bca2";
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.moveTo(128, 0);
  ctx.lineTo(128, 192);
  ctx.stroke();
  // Sketsa gedung tinggi impian dengan pensil abu-abu gelap!
  ctx.strokeStyle = "#3c3b46";
  ctx.lineWidth = 3;
  const towers = [
    [26, 70, 32, 92],
    [66, 38, 36, 124],
    [146, 52, 34, 110],
    [188, 28, 40, 134],
  ];
  for (const [x, y, w, h] of towers) {
    ctx.strokeRect(x, y, w, h);
    for (let wy = y + 12; wy < y + h - 10; wy += 16) {
      ctx.strokeRect(x + 7, wy, w - 14, 8);
    }
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/** Tambahkan outline hitam tipis khas toon-3D pada mesh balok/kotak. */
function addToonOutline(mesh: THREE.Mesh, color = 0x1e1828) {
  const edges = new THREE.EdgesGeometry(mesh.geometry, 28);
  const line = new THREE.LineSegments(
    edges,
    new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.72 }),
  );
  mesh.add(line);
}

/** Bangun rumah kampung khas D'Mation (dinding krem + atap genteng terakota + pintu & jendela gelap). */
function createVillageHouse(
  roofTex: THREE.CanvasTexture,
  wallColor = 0xd7cfbc,
  scale = 1,
): THREE.Group {
  const g = new THREE.Group();
  const body = new THREE.Mesh(
    new THREE.BoxGeometry(4.4, 2.8, 3.6),
    new THREE.MeshStandardMaterial({ color: wallColor, roughness: 0.92 }),
  );
  body.position.y = 1.4;
  body.castShadow = true;
  body.receiveShadow = true;
  addToonOutline(body);
  g.add(body);

  // Atap limas/pelana genteng terakota
  const roof = new THREE.Mesh(
    new THREE.ConeGeometry(3.75, 2.0, 4),
    new THREE.MeshStandardMaterial({ map: roofTex, roughness: 0.85 }),
  );
  roof.position.y = 3.75;
  roof.rotation.y = Math.PI * 0.25;
  roof.castShadow = true;
  roof.receiveShadow = true;
  addToonOutline(roof);
  g.add(roof);

  // Pintu & dua jendela gelap
  const darkMat = new THREE.MeshStandardMaterial({ color: 0x2b1f19, roughness: 0.9 });
  const door = new THREE.Mesh(new THREE.BoxGeometry(0.82, 1.55, 0.12), darkMat);
  door.position.set(0, 0.78, 1.82);
  g.add(door);

  for (const wx of [-1.35, 1.35]) {
    const win = new THREE.Mesh(new THREE.BoxGeometry(0.75, 0.68, 0.12), darkMat);
    win.position.set(wx, 1.58, 1.82);
    g.add(win);
  }

  g.scale.setScalar(scale);
  return g;
}

/** Pohon pisang/kelapa ikonik D'Mation (batang silinder + daun balok hijau menyilang yang bikin bayangan bintang!). */
function createTropicalTree(height = 3.6, trunkColor = 0x5c8529, leafColor = 0x69ab28): THREE.Group {
  const g = new THREE.Group();
  const trunk = new THREE.Mesh(
    new THREE.CylinderGeometry(0.16, 0.22, height, 8),
    new THREE.MeshStandardMaterial({ color: trunkColor, roughness: 0.9 }),
  );
  trunk.position.y = height * 0.5;
  trunk.castShadow = true;
  trunk.receiveShadow = true;
  g.add(trunk);

  const leafMat = new THREE.MeshStandardMaterial({ color: leafColor, roughness: 0.85 });
  const frondCount = 5;
  for (let i = 0; i < frondCount; i++) {
    const angle = (i / frondCount) * Math.PI * 2 + 0.35;
    const pivot = new THREE.Group();
    pivot.position.y = height - 0.08;
    pivot.rotation.y = angle;
    const frond = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.07, 2.2), leafMat);
    frond.position.set(0, 0.12, 1.05);
    frond.rotation.x = 0.28 + (i % 2) * 0.12;
    frond.castShadow = true;
    addToonOutline(frond);
    pivot.add(frond);
    g.add(pivot);
  }
  return g;
}

/** Bangun anak kampung figuran 3D bergaya D'Mation (dengan kaki, mata, mulut & tangan menunjuk). */
function createBystanderSilhouette(shirtHex: number, x: number, z: number): THREE.Group {
  const g = new THREE.Group();
  const legMat = new THREE.MeshStandardMaterial({ color: 0x252030, roughness: 0.9 });
  for (const lx of [-0.11, 0.11]) {
    const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.56, 6), legMat);
    leg.position.set(lx, 0.28, 0);
    leg.castShadow = true;
    g.add(leg);
  }

  const torso = new THREE.Mesh(
    new THREE.CapsuleGeometry(0.27, 0.42, 6, 12),
    new THREE.MeshStandardMaterial({ color: shirtHex, roughness: 0.85 }),
  );
  torso.position.y = 0.96;
  torso.castShadow = true;
  g.add(torso);

  const head = new THREE.Mesh(
    new THREE.SphereGeometry(0.3, 12, 12),
    new THREE.MeshStandardMaterial({ color: 0xdfa878, roughness: 0.85 }),
  );
  head.position.y = 1.62;
  head.castShadow = true;
  g.add(head);

  const hair = new THREE.Mesh(
    new THREE.SphereGeometry(0.31, 12, 10, 0, Math.PI * 2, 0, Math.PI * 0.55),
    new THREE.MeshStandardMaterial({ color: 0x1e1824, roughness: 0.9 }),
  );
  hair.position.y = 1.65;
  g.add(hair);

  // Mata & mulut kecil di depan kepala agar tidak tampak seperti pion kosong
  const eyeMat = new THREE.MeshBasicMaterial({ color: 0x1b1422 });
  for (const ex of [-0.09, 0.09]) {
    const eye = new THREE.Mesh(new THREE.SphereGeometry(0.032, 6, 6), eyeMat);
    eye.position.set(ex, 1.61, 0.28);
    g.add(eye);
  }
  const mouth = new THREE.Mesh(new THREE.BoxGeometry(0.11, 0.035, 0.03), eyeMat);
  mouth.position.set(0, 1.5, 0.28);
  g.add(mouth);

  // Tangan menunjuk ke arah jalan
  const arm = new THREE.Mesh(
    new THREE.CylinderGeometry(0.04, 0.04, 0.42, 6),
    new THREE.MeshStandardMaterial({ color: shirtHex, roughness: 0.85 }),
  );
  arm.position.set(0.34, 1.06, 0.14);
  arm.rotation.z = -1.15;
  arm.rotation.y = -0.35;
  g.add(arm);

  g.position.set(x, 0, z);
  return g;
}

export function buildDioramaWorld(
  threeScene: THREE.Scene,
  sceneBundle: SceneBundle,
): BuiltWorld {
  const kind = inferWorldKind(sceneBundle);
  if (
    kind === "case_opening" ||
    kind === "coding_lab" ||
    kind === "server_room" ||
    kind === "network_highway" ||
    kind === "memory_vault" ||
    kind === "algorithm_arena"
  ) {
    const csWorld = buildCSWorld(threeScene, sceneBundle, kind);
    return {
      kind,
      lampLight: csWorld.accentLight,
      lampFlame: null,
      writingPencil: null,
      csWorld,
      sunLight: csWorld.sunLight,
      animatedMeshes: [],
      disposables: csWorld.disposables,
    };
  }
  const lighting = sceneBundle.lighting_mode;
  const disposables: Array<{ dispose: () => void }> = [];
  const animatedMeshes: BuiltWorld["animatedMeshes"] = [];

  // Warna langit & kabut lembut sesuai waktu adegan
  const skyColors: Record<string, number> = {
    day: 0x9cd1f2,
    warm: 0xeec48c,
    dusk: 0xd98762,
    night: 0x151e36,
    dark: 0x0e1324,
  };
  const bgHex =
    kind === "underwater"
      ? 0x17698c
      : kind === "house_interior" || kind === "classroom" || kind === "shop"
        ? lighting === "night" || lighting === "dark"
          ? 0x1c1412
          : 0x3b2a1e
        : skyColors[lighting] ?? 0x9cd1f2;

  threeScene.background = new THREE.Color(bgHex);
  threeScene.fog = new THREE.Fog(bgHex, kind === "underwater" ? 10 : 18, kind === "underwater" ? 34 : 52);

  // Pencahayaan utama (hangat lembut + bayangan directional tajam ala D'Mation!)
  const isNight = lighting === "night" || lighting === "dark";
  const hemi = new THREE.HemisphereLight(
    kind === "underwater" ? 0x8be4ff : isNight ? 0x8aa8e6 : 0xfff5dc,
    kind === "underwater" ? 0x10445c : isNight ? 0x5c422c : 0x5a3e24,
    isNight ? 0.95 : 1.02,
  );
  threeScene.add(hemi);

  const sunLight = new THREE.DirectionalLight(
    isNight ? 0xb4ccf5 : lighting === "dusk" ? 0xffa66b : 0xfff0cc,
    isNight ? 1.05 : 1.8,
  );
  sunLight.position.set(9, 13, 8);
  sunLight.castShadow = true;
  sunLight.shadow.mapSize.width = 1024;
  sunLight.shadow.mapSize.height = 1024;
  sunLight.shadow.camera.near = 1;
  sunLight.shadow.camera.far = 42;
  const d = 14;
  sunLight.shadow.camera.left = -d;
  sunLight.shadow.camera.right = d;
  sunLight.shadow.camera.top = d;
  sunLight.shadow.camera.bottom = -d;
  sunLight.shadow.bias = -0.0008;
  threeScene.add(sunLight);

  let lampLight: THREE.PointLight | null = null;
  let lampFlame: THREE.Mesh | null = null;
  let writingPencil: THREE.Object3D | null = null;

  const roofTex = makeRoofTileTexture();
  const dirtTex = makeNoiseTexture("#9b6e35", "#7f5524", "#b78849", 256, 8, 11);
  const grassTex = makeNoiseTexture("#5ba226", "#46861b", "#78be3b", 256, 8, 29);
  const woodTex = makeWoodPlankTexture("#8f5d36", "#503019");
  disposables.push(roofTex, dirtTex, grassTex, woodTex);

  if (kind === "house_interior") {
    // Ruang rumah kayu hangat (lantai kayu, dinding papan, jendela cahaya, meja belajar + buku sketsa + lampu minyak!)
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(18, 18),
      new THREE.MeshStandardMaterial({ map: woodTex, roughness: 0.9 }),
    );
    floor.rotation.x = -Math.PI * 0.5;
    floor.receiveShadow = true;
    threeScene.add(floor);

    const wallMat = new THREE.MeshStandardMaterial({ map: woodTex, color: 0xc29268, roughness: 0.92 });
    const backWall = new THREE.Mesh(new THREE.BoxGeometry(16, 8, 0.35), wallMat);
    backWall.position.set(0, 4, -3.8);
    backWall.receiveShadow = true;
    threeScene.add(backWall);

    const leftWall = new THREE.Mesh(new THREE.BoxGeometry(0.35, 8, 14), wallMat);
    leftWall.position.set(-5.8, 4, 1);
    leftWall.receiveShadow = true;
    threeScene.add(leftWall);

    // Jendela bercahaya di dinding belakang
    const winGlow = new THREE.Mesh(
      new THREE.PlaneGeometry(2.4, 2.2),
      new THREE.MeshBasicMaterial({ color: isNight ? 0x2f4d87 : 0xffe4a8 }),
    );
    winGlow.position.set(-2.2, 3.1, -3.58);
    threeScene.add(winGlow);

    const frameMat = new THREE.MeshStandardMaterial({ color: 0x4b2c18, roughness: 0.9 });
    for (const bar of [
      [0, 1.12, 2.55, 0.14],
      [0, -1.12, 2.55, 0.14],
      [-1.22, 0, 0.14, 2.38],
      [1.22, 0, 0.14, 2.38],
      [0, 0, 0.1, 2.25],
      [0, 0, 2.4, 0.1],
    ]) {
      const m = new THREE.Mesh(new THREE.BoxGeometry(bar[2], bar[3], 0.14), frameMat);
      m.position.set(-2.2 + bar[0], 3.1 + bar[1], -3.54);
      threeScene.add(m);
    }

    // Meja belajar kayu di depan (tinggi & jarak pas agar tangan & pensil menulis TEPAT di atas buku sketsa!)
    if (sceneBundle.is_seated_desk || sceneBundle.is_sleeping) {
      const deskH = 0.88;
      const deskZ = 0.42;
      const deskTop = new THREE.Mesh(
        new THREE.BoxGeometry(3.3, 0.14, 1.18),
        new THREE.MeshStandardMaterial({ color: 0x855028, roughness: 0.85 }),
      );
      deskTop.position.set(0, deskH, deskZ);
      deskTop.castShadow = true;
      deskTop.receiveShadow = true;
      addToonOutline(deskTop);
      threeScene.add(deskTop);

      for (const lx of [-1.42, 1.42]) {
        for (const lz of [deskZ - 0.46, deskZ + 0.46]) {
          const leg = new THREE.Mesh(
            new THREE.BoxGeometry(0.14, deskH, 0.14),
            new THREE.MeshStandardMaterial({ color: 0x5c3419, roughness: 0.9 }),
          );
          leg.position.set(lx, deskH * 0.5, lz);
          leg.castShadow = true;
          threeScene.add(leg);
        }
      }

      // Buku sketsa terbuka di atas meja tepat di depan tokoh!
      const sketchTex = makeSketchbookTexture();
      disposables.push(sketchTex);
      const book = new THREE.Mesh(
        new THREE.BoxGeometry(0.96, 0.05, 0.68),
        new THREE.MeshStandardMaterial({ map: sketchTex, roughness: 0.8 }),
      );
      book.position.set(-0.1, deskH + 0.1, deskZ + 0.02);
      book.rotation.y = 0.06;
      addToonOutline(book);
      threeScene.add(book);

      // Tangan + pensil 3D nyata yang menggambar langsung DI ATAS halaman buku sketsa (khusus aksi menulis/menggambar!)
      const hasWriter = sceneBundle.actors.some((a) => a.pose === "write");
      if (hasWriter && !sceneBundle.is_sleeping) {
        const penGroup = new THREE.Group();
        const shaft = new THREE.Mesh(
          new THREE.CylinderGeometry(0.032, 0.032, 0.48, 8),
          new THREE.MeshStandardMaterial({ color: 0xf2bc33, roughness: 0.6 }),
        );
        shaft.position.y = 0.28;
        shaft.castShadow = true;
        penGroup.add(shaft);

        const tip = new THREE.Mesh(
          new THREE.ConeGeometry(0.032, 0.09, 8),
          new THREE.MeshStandardMaterial({ color: 0x2c2530, roughness: 0.8 }),
        );
        tip.rotation.x = Math.PI;
        tip.position.y = 0.03;
        penGroup.add(tip);

        // Tangan bulat cel-shaded yang memegang pensil di atas kertas
        const hand = new THREE.Mesh(
          new THREE.SphereGeometry(0.095, 10, 10),
          new THREE.MeshStandardMaterial({ color: 0xe6b58a, roughness: 0.85 }),
        );
        hand.position.set(0.03, 0.16, -0.04);
        hand.castShadow = true;
        penGroup.add(hand);

        penGroup.position.set(0.08, deskH + 0.13, deskZ + 0.02);
        penGroup.rotation.z = -0.42;
        penGroup.rotation.x = 0.22;
        threeScene.add(penGroup);
        writingPencil = penGroup;
      }
    }

    // Lampu minyak / lentera mungil manis ala D'Mation (kaca semprong + api hangat di dalam!)
    const lampBase = new THREE.Mesh(
      new THREE.CylinderGeometry(0.14, 0.2, 0.24, 10),
      new THREE.MeshStandardMaterial({ color: 0xc28a3a, roughness: 0.55 }),
    );
    const lampX = sceneBundle.is_seated_desk || sceneBundle.is_sleeping ? 1.08 : 1.7;
    const lampY = sceneBundle.is_seated_desk || sceneBundle.is_sleeping ? 1.06 : 1.35;
    const lampZ = sceneBundle.is_seated_desk || sceneBundle.is_sleeping ? 0.48 : -1.2;
    lampBase.position.set(lampX, lampY, lampZ);
    addToonOutline(lampBase);
    threeScene.add(lampBase);

    const lampGlass = new THREE.Mesh(
      new THREE.CylinderGeometry(0.11, 0.13, 0.34, 10),
      new THREE.MeshStandardMaterial({ color: 0xfff0cc, transparent: true, opacity: 0.36, roughness: 0.2 }),
    );
    lampGlass.position.set(lampX, lampY + 0.28, lampZ);
    threeScene.add(lampGlass);

    lampFlame = new THREE.Mesh(
      new THREE.ConeGeometry(0.065, 0.19, 8),
      new THREE.MeshBasicMaterial({ color: 0xffc83d }),
    );
    lampFlame.position.set(lampX, lampY + 0.24, lampZ);
    threeScene.add(lampFlame);

    lampLight = new THREE.PointLight(0xffa742, isNight ? 6.5 : 3.4, 12, 1.5);
    lampLight.position.set(lampX, lampY + 0.42, lampZ + 0.25);
    threeScene.add(lampLight);
  } else if (kind === "classroom") {
    // Ruang kelas sekolah desa hangat
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(22, 22),
      new THREE.MeshStandardMaterial({ color: 0xc2a988, roughness: 0.9 }),
    );
    floor.rotation.x = -Math.PI * 0.5;
    floor.receiveShadow = true;
    threeScene.add(floor);

    const wall = new THREE.Mesh(
      new THREE.BoxGeometry(20, 8, 0.4),
      new THREE.MeshStandardMaterial({ color: 0xe6decb, roughness: 0.92 }),
    );
    wall.position.set(0, 4, -4.4);
    wall.receiveShadow = true;
    threeScene.add(wall);

    // Papan tulis hijau dengan bingkai kayu
    const board = new THREE.Mesh(
      new THREE.BoxGeometry(5.8, 2.3, 0.14),
      new THREE.MeshStandardMaterial({ color: 0x264d36, roughness: 0.9 }),
    );
    board.position.set(0, 3.2, -4.15);
    addToonOutline(board);
    threeScene.add(board);

    // Deretan bangku kayu sekolah
    for (const dx of [-2.4, 0, 2.4]) {
      const desk = new THREE.Mesh(
        new THREE.BoxGeometry(1.7, 0.14, 1.0),
        new THREE.MeshStandardMaterial({ color: 0x9b683b, roughness: 0.85 }),
      );
      desk.position.set(dx, 1.12, -1.6);
      desk.castShadow = true;
      desk.receiveShadow = true;
      addToonOutline(desk);
      threeScene.add(desk);
    }
  } else if (kind === "shop") {
    // Toko usaha keluarga yang JELAS & HANGAT: papan nama TOKO, piagam beasiswa berbingkai emas,
    // rak etalase penuh buku & alat tulis, meja kasir/etalase depan, jendela ke jalan kampung, & lampu gantung!
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(20, 20),
      new THREE.MeshStandardMaterial({ map: woodTex, color: 0xdfb98e, roughness: 0.85 }),
    );
    floor.rotation.x = -Math.PI * 0.5;
    floor.receiveShadow = true;
    threeScene.add(floor);

    const backWall = new THREE.Mesh(
      new THREE.BoxGeometry(18, 9, 0.4),
      new THREE.MeshStandardMaterial({ color: 0xf7e7c8, roughness: 0.9 }),
    );
    backWall.position.set(0, 4.5, -4.0);
    backWall.receiveShadow = true;
    threeScene.add(backWall);

    const leftWall = new THREE.Mesh(
      new THREE.BoxGeometry(0.4, 9, 14),
      new THREE.MeshStandardMaterial({ color: 0xefdcb8, roughness: 0.92 }),
    );
    leftWall.position.set(-5.2, 4.5, 1.0);
    threeScene.add(leftWall);

    // Papan nama toko yang tegas & pas penuh di bingkai vertikal 9:16 ("TOKO BUKU & ALAT TULIS")
    const signCanvas = document.createElement("canvas");
    signCanvas.width = 512;
    signCanvas.height = 128;
    const sctx = signCanvas.getContext("2d")!;
    sctx.fillStyle = "#2b6049";
    sctx.fillRect(0, 0, 512, 128);
    sctx.strokeStyle = "#f2c14e";
    sctx.lineWidth = 10;
    sctx.strokeRect(8, 8, 496, 112);
    sctx.fillStyle = "#fff7dc";
    sctx.font = "900 28px Arial Black, Segoe UI, sans-serif";
    sctx.textAlign = "center";
    sctx.textBaseline = "middle";
    sctx.fillText("TOKO BUKU & ALAT TULIS", 256, 66);
    const signTex = new THREE.CanvasTexture(signCanvas);
    signTex.colorSpace = THREE.SRGBColorSpace;
    disposables.push(signTex);

    const signboard = new THREE.Mesh(
      new THREE.BoxGeometry(3.3, 0.78, 0.14),
      new THREE.MeshStandardMaterial({ map: signTex, roughness: 0.7 }),
    );
    signboard.position.set(0, 4.15, -3.72);
    addToonOutline(signboard);
    threeScene.add(signboard);

    // Piagam Beasiswa berbingkai emas di dinding tengah (sesuai aksi Scene 11!)
    const certCanvas = document.createElement("canvas");
    certCanvas.width = 256;
    certCanvas.height = 192;
    const cctx = certCanvas.getContext("2d")!;
    cctx.fillStyle = "#fff8e6";
    cctx.fillRect(0, 0, 256, 192);
    cctx.strokeStyle = "#d9a226";
    cctx.lineWidth = 14;
    cctx.strokeRect(7, 7, 242, 178);
    cctx.fillStyle = "#2b2019";
    cctx.font = "bold 26px Segoe UI, Arial, sans-serif";
    cctx.textAlign = "center";
    cctx.fillText("BEASISWA", 128, 62);
    cctx.fillStyle = "#c94f1e";
    cctx.beginPath();
    cctx.arc(128, 128, 22, 0, Math.PI * 2);
    cctx.fill();
    const certTex = new THREE.CanvasTexture(certCanvas);
    certTex.colorSpace = THREE.SRGBColorSpace;
    disposables.push(certTex);

    const certFrame = new THREE.Mesh(
      new THREE.BoxGeometry(1.06, 0.8, 0.1),
      new THREE.MeshStandardMaterial({ map: certTex, roughness: 0.65 }),
    );
    certFrame.position.set(0, 3.05, -3.74);
    addToonOutline(certFrame);
    threeScene.add(certFrame);

    // Dua rak etalase kayu di kiri & kanan dinding berisi buku & kotak alat tulis warna-warni
    const colors = [0xd94b3b, 0x3b84c7, 0xebad34, 0x4ca65c, 0x9a59b5, 0xe87b35];
    for (const sideX of [-1.62, 1.62]) {
      const shelfBack = new THREE.Mesh(
        new THREE.BoxGeometry(1.65, 3.0, 0.14),
        new THREE.MeshStandardMaterial({ color: 0x7a4924, roughness: 0.88 }),
      );
      shelfBack.position.set(sideX, 1.75, -3.72);
      addToonOutline(shelfBack);
      threeScene.add(shelfBack);

      for (let shelf = 0; shelf < 3; shelf++) {
        const plank = new THREE.Mesh(
          new THREE.BoxGeometry(1.7, 0.11, 0.56),
          new THREE.MeshStandardMaterial({ color: 0x965d30, roughness: 0.85 }),
        );
        plank.position.set(sideX, 0.95 + shelf * 0.88, -3.48);
        plank.castShadow = true;
        addToonOutline(plank);
        threeScene.add(plank);

        for (let b = 0; b < 4; b++) {
          const book = new THREE.Mesh(
            new THREE.BoxGeometry(0.32, 0.52 + ((b + shelf) % 2) * 0.08, 0.32),
            new THREE.MeshStandardMaterial({ color: colors[(b + shelf * 2) % colors.length], roughness: 0.78 }),
          );
          book.position.set(sideX - 0.56 + b * 0.37, 1.28 + shelf * 0.88, -3.48);
          addToonOutline(book);
          threeScene.add(book);
        }
      }
    }

    // Meja etalase / kasir kayu berkaca di depan bawah + tumpukan buku & wadah pensil!
    const counter = new THREE.Mesh(
      new THREE.BoxGeometry(4.2, 0.82, 0.92),
      new THREE.MeshStandardMaterial({ color: 0x8f582c, roughness: 0.82 }),
    );
    counter.position.set(0, 0.41, 1.15);
    counter.castShadow = true;
    counter.receiveShadow = true;
    addToonOutline(counter);
    threeScene.add(counter);

    const glassCase = new THREE.Mesh(
      new THREE.BoxGeometry(2.2, 0.34, 0.78),
      new THREE.MeshStandardMaterial({ color: 0xdff5ff, transparent: true, opacity: 0.42, roughness: 0.2 }),
    );
    glassCase.position.set(-0.75, 0.99, 1.15);
    addToonOutline(glassCase);
    threeScene.add(glassCase);

    // Tumpukan buku tulis warna-warni di atas etalase
    for (let s = 0; s < 3; s++) {
      const nb = new THREE.Mesh(
        new THREE.BoxGeometry(0.56, 0.08, 0.42),
        new THREE.MeshStandardMaterial({ color: colors[s], roughness: 0.78 }),
      );
      nb.position.set(1.1, 0.86 + s * 0.085, 1.12);
      nb.rotation.y = s * 0.14;
      addToonOutline(nb);
      threeScene.add(nb);
    }

    // Lampu gantung toko yang hangat
    const shopLamp = new THREE.PointLight(0xffd796, 5.5, 16, 1.4);
    shopLamp.position.set(0, 4.2, 0.8);
    threeScene.add(shopLamp);
  } else if (kind === "underwater") {
    // Dunia bawah laut terumbu karang 3D universal
    const sand = new THREE.Mesh(
      new THREE.PlaneGeometry(40, 40),
      new THREE.MeshStandardMaterial({ color: 0xc9b47a, roughness: 0.95 }),
    );
    sand.rotation.x = -Math.PI * 0.5;
    sand.receiveShadow = true;
    threeScene.add(sand);

    const coralColors = [0xe86c5c, 0xf29f3d, 0xd45b9e, 0x49ba96];
    for (let i = 0; i < 12; i++) {
      const coral = new THREE.Mesh(
        new THREE.CylinderGeometry(0.22, 0.42, 1.4 + (i % 4) * 0.6, 7),
        new THREE.MeshStandardMaterial({ color: coralColors[i % coralColors.length], roughness: 0.8 }),
      );
      coral.position.set(-7 + i * 1.3, 0.7, -3.5 - (i % 3) * 2.2);
      coral.castShadow = true;
      addToonOutline(coral);
      threeScene.add(coral);
    }

    for (let i = 0; i < 18; i++) {
      const bub = new THREE.Mesh(
        new THREE.SphereGeometry(0.12 + (i % 3) * 0.06, 10, 10),
        new THREE.MeshStandardMaterial({ color: 0xcdf5ff, transparent: true, opacity: 0.55 }),
      );
      bub.position.set(-4.5 + (i * 1.17) % 9, (i * 0.6) % 6, -1.5 - (i % 3));
      threeScene.add(bub);
      animatedMeshes.push({ mesh: bub, kind: "bubble", basePos: bub.position.clone(), phase: i * 0.7 });
    }
  } else {
    // Dunia luar kampung Indonesia khas D'Mation (village_yard / village_lane / city)
    const grass = new THREE.Mesh(
      new THREE.PlaneGeometry(80, 80),
      new THREE.MeshStandardMaterial({ map: grassTex, roughness: 0.96 }),
    );
    grass.rotation.x = -Math.PI * 0.5;
    grass.position.y = -0.04;
    grass.receiveShadow = true;
    threeScene.add(grass);

    // Halaman/jalan tanah hangat tempat karakter berdiri & bayangan jatuh tajam!
    const dirt = new THREE.Mesh(
      new THREE.PlaneGeometry(kind === "village_lane" ? 6.2 : 16, kind === "village_lane" ? 60 : 18),
      new THREE.MeshStandardMaterial({ map: dirtTex, roughness: 0.95 }),
    );
    dirt.rotation.x = -Math.PI * 0.5;
    dirt.receiveShadow = true;
    threeScene.add(dirt);

    // Gunung & perbukitan hijau di cakrawala (persis seperti ref_char_closeup.jpg!)
    const mountain = new THREE.Mesh(
      new THREE.ConeGeometry(13, 12, 4),
      new THREE.MeshStandardMaterial({ color: 0x8bb6c9, roughness: 1.0 }),
    );
    mountain.position.set(2, 5.2, -28);
    mountain.rotation.y = 0.5;
    threeScene.add(mountain);

    for (const [hx, hz, hr] of [
      [-10, -20, 7.5],
      [11, -21, 8.2],
    ]) {
      const hill = new THREE.Mesh(
        new THREE.SphereGeometry(hr, 12, 10),
        new THREE.MeshStandardMaterial({ color: 0x568d30, roughness: 0.95 }),
      );
      hill.scale.set(1.6, 0.55, 0.9);
      hill.position.set(hx, 0, hz);
      threeScene.add(hill);
    }

    if (kind === "village_lane") {
      // Barisan rumah kampung terakota di kiri & kanan jalan
      for (const z of [-14, -7, 0, 7]) {
        const hL = createVillageHouse(roofTex, 0xd8cfbc, 0.95);
        hL.position.set(-6.2, 0, z);
        hL.rotation.y = Math.PI * 0.5;
        threeScene.add(hL);

        const hR = createVillageHouse(roofTex, 0xe0d2b8, 0.92);
        hR.position.set(6.2, 0, z - 2.5);
        hR.rotation.y = -Math.PI * 0.5;
        threeScene.add(hR);
      }

      // Pohon pisang/kelapa pinggir jalan yang melempar bayangan bintang panjang!
      for (const [tx, tz, th] of [
        [-3.9, -9, 3.8],
        [4.0, -5, 4.2],
        [-4.1, 2.5, 3.5],
        [3.9, 5.5, 4.0],
      ]) {
        const tree = createTropicalTree(th);
        tree.position.set(tx, 0, tz);
        threeScene.add(tree);
        animatedMeshes.push({ mesh: tree, kind: "sway", basePos: tree.position.clone(), phase: tx + tz });
      }

      // Jika narasi/aksi menyebut ejekan/teman kampung, tampilkan 2 anak kampung figuran di latar belakang!
      const allLinesText = sceneBundle.lines.map((l) => l.text).join(" ").toLowerCase();
      if (/(ejek|tertawa|mengejek|usang|teman)/.test(`${sceneBundle.action.toLowerCase()} ${allLinesText}`)) {
        const kid1 = createBystanderSilhouette(0xc9553d, -2.0, -4.4);
        const kid2 = createBystanderSilhouette(0x4b87c4, -1.25, -4.8);
        threeScene.add(kid1, kid2);
        animatedMeshes.push(
          { mesh: kid1, kind: "bystander", basePos: kid1.position.clone(), phase: 0.4 },
          { mesh: kid2, kind: "bystander", basePos: kid2.position.clone(), phase: 1.9 },
        );
      }
    } else {
      // Halaman rumah kampung hangat (village_yard)
      const mainHouse = createVillageHouse(roofTex, 0xd9d1be, 1.15);
      mainHouse.position.set(-0.6, 0, -5.8);
      threeScene.add(mainHouse);

      const sideHouse = createVillageHouse(roofTex, 0xe3d6be, 0.95);
      sideHouse.position.set(6.8, 0, -4.2);
      sideHouse.rotation.y = -0.35;
      threeScene.add(sideHouse);

      // Bangku kayu, ember biru, & lampu teras hangat (agar adegan malam tetap terang hangat & jelas!)
      const bench = new THREE.Mesh(
        new THREE.BoxGeometry(2.1, 0.14, 0.72),
        new THREE.MeshStandardMaterial({ color: 0xd49c3d, roughness: 0.85 }),
      );
      bench.position.set(-3.1, 0.62, -1.2);
      bench.castShadow = true;
      addToonOutline(bench);
      threeScene.add(bench);

      const bucket = new THREE.Mesh(
        new THREE.CylinderGeometry(0.28, 0.22, 0.48, 10),
        new THREE.MeshStandardMaterial({ color: 0x2c74b3, roughness: 0.75 }),
      );
      bucket.position.set(2.3, 0.24, -1.6);
      bucket.castShadow = true;
      addToonOutline(bucket);
      threeScene.add(bucket);

      if (isNight || lighting === "dusk" || sceneBundle.atmosphere === "lamp") {
        // Lentera teras rumah bercahaya hangat yang menerangi wajah Ibu & Raka dengan indah!
        const lantern = new THREE.Mesh(
          new THREE.CylinderGeometry(0.16, 0.14, 0.34, 8),
          new THREE.MeshBasicMaterial({ color: 0xffd773 }),
        );
        lantern.position.set(0.0, 2.55, -3.7);
        threeScene.add(lantern);

        lampFlame = lantern;
        lampLight = new THREE.PointLight(0xffb85c, 9.5, 18, 1.25);
        lampLight.position.set(0.0, 2.35, 2.1);
        threeScene.add(lampLight);
      }

      // Pohon pisang/kelapa di sekeliling halaman
      for (const [tx, tz, th] of [
        [-4.2, -3.0, 3.8],
        [4.4, -2.6, 4.4],
        [-3.4, 3.2, 3.3],
        [3.6, 3.6, 3.9],
      ]) {
        const tree = createTropicalTree(th);
        tree.position.set(tx, 0, tz);
        threeScene.add(tree);
        animatedMeshes.push({ mesh: tree, kind: "sway", basePos: tree.position.clone(), phase: tx });
      }
    }

    // Awan putih bergaya toon di langit
    if (!isNight) {
      for (const [cx, cy, cz] of [
        [-6, 10.5, -20],
        [5, 11.8, -22],
      ]) {
        const cloud = new THREE.Mesh(
          new THREE.SphereGeometry(2.2, 10, 8),
          new THREE.MeshBasicMaterial({ color: 0xffffff }),
        );
        cloud.scale.set(2.1, 0.72, 0.8);
        cloud.position.set(cx, cy, cz);
        threeScene.add(cloud);
        animatedMeshes.push({ mesh: cloud, kind: "cloud", basePos: cloud.position.clone(), phase: cx });
      }
    }
  }

  return {
    kind,
    lampLight,
    lampFlame,
    writingPencil,
    csWorld: null,
    sunLight,
    animatedMeshes,
    disposables,
  };
}
