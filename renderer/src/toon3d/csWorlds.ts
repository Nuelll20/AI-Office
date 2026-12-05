/**
 * Pembangun 5 Dunia 3D & Diagram Interaktif Khusus Informatika / Computer Science (Three.js).
 *
 * Gaya D'Mation 3D Low-Poly Toon berpadu visualisasi CS ala Fireship:
 * - coding_lab: meja programmer, monitor kode/error dinamis, papan tulis diagram arsitektur, cangkir kopi
 * - server_room: data center 4 rak server dengan LED berkedip hijau/merah + aliran paket optik
 * - network_highway: Client Laptop <-> Gembok HTTPS / Perisai Firewall <-> Server + paket data bergerak nyata
 * - memory_vault: arsitektur 3D CPU <-> RAM <-> SSD/Database dengan blok data bergerak
 * - algorithm_arena: panggung visualisasi 3D dinamis (Mesin Enkripsi/Hash, Sorting Bars, atau Git Branch)
 */
import * as THREE from "three";
import type { SceneBundle } from "../types";

export type CSWorldKind =
  | "case_opening"
  | "coding_lab"
  | "server_room"
  | "network_highway"
  | "memory_vault"
  | "algorithm_arena";

export type CSAnimatedItem = {
  readonly mesh: THREE.Object3D;
  readonly kind:
    | "packet"
    | "led_blink"
    | "spin_slow"
    | "float_bob"
    | "sort_bar"
    | "pulse_ring";
  readonly basePos: THREE.Vector3;
  readonly phase: number;
  readonly meta?: {
    startX?: number;
    endX?: number;
    speed?: number;
    barIndex?: number;
    baseHeight?: number;
    targetHeight?: number;
    alertMode?: boolean;
  };
};

export type BuiltCSWorld = {
  readonly kind: CSWorldKind;
  readonly accentLight: THREE.PointLight | null;
  readonly sunLight: THREE.DirectionalLight;
  readonly csAnimated: CSAnimatedItem[];
  readonly disposables: Array<{ dispose: () => void }>;
};

function addToonOutline(mesh: THREE.Mesh, color = 0x181424) {
  const edges = new THREE.EdgesGeometry(mesh.geometry, 28);
  const line = new THREE.LineSegments(
    edges,
    new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.72 }),
  );
  mesh.add(line);
}

function makeTechGridTexture(bgHex = "#1a2234", lineHex = "#2d4368", repeat = 10): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 256;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = bgHex;
  ctx.fillRect(0, 0, 256, 256);
  ctx.strokeStyle = lineHex;
  ctx.lineWidth = 4;
  ctx.strokeRect(2, 2, 252, 252);
  ctx.strokeStyle = "rgba(56, 189, 248, 0.16)";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(128, 0);
  ctx.lineTo(128, 256);
  ctx.moveTo(0, 128);
  ctx.lineTo(256, 128);
  ctx.stroke();

  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeat, repeat);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeLabelTexture(
  title: string,
  bgHex: string,
  borderHex: string,
  textHex = "#ffffff",
  subtext = "",
): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 512;
  c.height = 160;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = bgHex;
  ctx.fillRect(0, 0, 512, 160);
  ctx.strokeStyle = borderHex;
  ctx.lineWidth = 10;
  ctx.strokeRect(8, 8, 496, 144);
  ctx.fillStyle = textHex;
  ctx.font = subtext ? "900 42px Arial Black, Segoe UI, sans-serif" : "900 46px Arial Black, Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(title, 256, subtext ? 62 : 82);
  if (subtext) {
    ctx.fillStyle = "#94a3b8";
    ctx.font = "700 26px Consolas, Segoe UI, monospace";
    ctx.fillText(subtext, 256, 118);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeMonitorScreenTexture(sceneText: string): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 512;
  c.height = 320;
  const ctx = c.getContext("2d")!;
  const low = sceneText.toLowerCase();

  ctx.fillStyle = "#0f172a";
  ctx.fillRect(0, 0, 512, 320);

  // Header bar editor/browser
  ctx.fillStyle = "#1e293b";
  ctx.fillRect(0, 0, 512, 42);
  for (const [x, col] of [
    [24, "#ef4444"],
    [48, "#f59e0b"],
    [72, "#22c55e"],
  ] as const) {
    ctx.fillStyle = col;
    ctx.beginPath();
    ctx.arc(x, 21, 8, 0, Math.PI * 2);
    ctx.fill();
  }

  // Tampilkan konten layar yang sinkron dengan topik Informatika di scene!
  if (/(https|gembok|tls|ssl|enkripsi)/.test(low)) {
    ctx.fillStyle = "#064e3b";
    ctx.fillRect(96, 8, 380, 26);
    ctx.fillStyle = "#4ade80";
    ctx.font = "bold 18px Consolas, monospace";
    ctx.fillText("LOCK https://toko-aman.id", 112, 26);

    ctx.fillStyle = "#fbbf24";
    ctx.font = "900 34px Arial Black, sans-serif";
    ctx.fillText("TLS 1.3 ENCRYPTED", 46, 128);
    ctx.fillStyle = "#38bdf8";
    ctx.font = "bold 22px Consolas, monospace";
    ctx.fillText("KEY: #9fA2x!8bQ0z...", 46, 184);
    ctx.fillStyle = "#4ade80";
    ctx.fillText("STATUS: 200 OK (SAFE)", 46, 232);
  } else if (/(404|not found|error|crash|ddos|bug)/.test(low)) {
    ctx.fillStyle = "#ef4444";
    ctx.font = "900 54px Arial Black, sans-serif";
    ctx.fillText("ERROR!", 48, 124);
    ctx.fillStyle = "#fca5a5";
    ctx.font = "bold 24px Consolas, monospace";
    ctx.fillText("Connection refused / Overload", 48, 182);
    ctx.fillStyle = "#fbbf24";
    ctx.fillText("retry_count: 9999...", 48, 232);
  } else if (/(ram|ssd|cpu|memori)/.test(low)) {
    ctx.fillStyle = "#38bdf8";
    ctx.font = "900 32px Arial Black, sans-serif";
    ctx.fillText("CPU -> RAM -> SSD", 48, 118);
    ctx.fillStyle = "#4ade80";
    ctx.font = "bold 22px Consolas, monospace";
    ctx.fillText("RAM  : 0.0001 ms (FAST)", 48, 176);
    ctx.fillStyle = "#fbbf24";
    ctx.fillText("SSD  : 0.1000 ms (SAVED)", 48, 224);
  } else if (/(git|branch|merge|commit)/.test(low)) {
    ctx.fillStyle = "#38bdf8";
    ctx.font = "bold 26px Consolas, monospace";
    ctx.fillText("$ git checkout -b feat", 36, 114);
    ctx.fillStyle = "#4ade80";
    ctx.fillText("$ git commit -m 'fix'", 36, 166);
    ctx.fillStyle = "#fbbf24";
    ctx.fillText("$ git merge main  [OK]", 36, 218);
  } else {
    // Baris kode warna-warni umum
    const lines = [
      ["#c084fc", "def solve(data):"],
      ["#38bdf8", "  result = process(data)"],
      ["#4ade80", "  if result.is_valid():"],
      ["#fbbf24", "    return encrypt(result)"],
      ["#f87171", "  raise ValueError('bug')"],
    ];
    ctx.font = "bold 23px Consolas, monospace";
    lines.forEach(([col, txt], i) => {
      ctx.fillStyle = col;
      ctx.fillText(txt, 36, 98 + i * 42);
    });
  }

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeCaseOpeningTexture(sceneText: string): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 512;
  c.height = 320;
  const ctx = c.getContext("2d")!;
  const low = sceneText.toLowerCase();

  ctx.fillStyle = "#180d14";
  ctx.fillRect(0, 0, 512, 320);

  // Header merah peringatan kasus nyata
  ctx.fillStyle = "#b91c1c";
  ctx.fillRect(0, 0, 512, 52);
  ctx.fillStyle = "#ffffff";
  ctx.font = "900 24px Arial Black, Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";

  if (/(wifi|kafe|bank|password|sandi|http|https|hack|bobol|sadap|login)/.test(low)) {
    ctx.fillText("! KASUS NYATA: WIFI PUBLIK !", 256, 26);

    ctx.textAlign = "left";
    ctx.fillStyle = "#3b1118";
    ctx.fillRect(28, 68, 456, 36);
    ctx.strokeStyle = "#ef4444";
    ctx.lineWidth = 3;
    ctx.strokeRect(28, 68, 456, 36);
    ctx.fillStyle = "#fca5a5";
    ctx.font = "bold 19px Consolas, monospace";
    ctx.fillText("NOT SECURE | http://bank-ku.com", 42, 87);

    ctx.fillStyle = "#fde047";
    ctx.font = "900 36px Arial Black, sans-serif";
    ctx.fillText("AKUN DIBOBOL!", 32, 152);

    ctx.fillStyle = "#f87171";
    ctx.font = "bold 21px Consolas, monospace";
    ctx.fillText("PASS: Bimo#2026 -> TERBACA!", 32, 206);
    ctx.fillStyle = "#e2e8f0";
    ctx.fillText("PENYEBAB: KIRIM DATA POLOS", 32, 248);
  } else if (/(ram|ssd|lemot|lag|freeze|tab|memori)/.test(low)) {
    ctx.fillText("! KASUS NYATA: LAPTOP LEMOT !", 256, 26);
    ctx.textAlign = "left";
    ctx.fillStyle = "#fde047";
    ctx.font = "900 38px Arial Black, sans-serif";
    ctx.fillText("RAM 99% PENUH!", 36, 132);
    ctx.fillStyle = "#f87171";
    ctx.font = "bold 22px Consolas, monospace";
    ctx.fillText("24 TAB BROWSER + IDE AKTIF", 36, 188);
    ctx.fillStyle = "#e2e8f0";
    ctx.fillText("STATUS: NOT RESPONDING...", 36, 236);
  } else if (/(git|branch|merge|commit|timpa|kode hilang)/.test(low)) {
    ctx.fillText("! KASUS NYATA: KODE TIMPA !", 256, 26);
    ctx.textAlign = "left";
    ctx.fillStyle = "#fde047";
    ctx.font = "900 34px Arial Black, sans-serif";
    ctx.fillText("MERGE CONFLICT!", 36, 132);
    ctx.fillStyle = "#f87171";
    ctx.font = "bold 22px Consolas, monospace";
    ctx.fillText("ERROR: push rejected [main]", 36, 188);
    ctx.fillStyle = "#e2e8f0";
    ctx.fillText("FITUR TIM HILANG / BENTROK", 36, 236);
  } else {
    ctx.fillText("! KASUS NYATA: INSIDEN IT !", 256, 26);
    ctx.textAlign = "left";
    ctx.fillStyle = "#fde047";
    ctx.font = "900 38px Arial Black, sans-serif";
    ctx.fillText("SYSTEM ERROR!", 36, 132);
    ctx.fillStyle = "#f87171";
    ctx.font = "bold 22px Consolas, monospace";
    ctx.fillText("STATUS: 503 / FAILED", 36, 188);
    ctx.fillStyle = "#e2e8f0";
    ctx.fillText("KENAPA INI BISA TERJADI?", 36, 236);
  }

  ctx.strokeStyle = "#ef4444";
  ctx.lineWidth = 8;
  ctx.strokeRect(4, 4, 504, 312);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/** Deteksi apakah scene termasuk dunia Informatika/CS, dan pilih diorama 3D CS paling cocok. */
export function inferCSWorldKind(scene: SceneBundle): CSWorldKind | null {
  // Prioritas 1: location_id / background_file eksplisit dari storyboard Bayu (100% akurat!)
  const explicitLoc = `${scene.location_id ?? ""} ${scene.background_file ?? ""}`.toLowerCase();
  const labelLow = (scene.time_label ?? "").toLowerCase();
  if (explicitLoc.includes("case_opening") || /\b(kasus nyata|opening case|studi kasus|insiden)\b/.test(labelLow)) {
    return "case_opening";
  }
  if (explicitLoc.includes("coding_lab") || explicitLoc.includes("coding")) return "coding_lab";
  if (explicitLoc.includes("server_room") || explicitLoc.includes("server")) return "server_room";
  if (explicitLoc.includes("network_highway") || explicitLoc.includes("network") || explicitLoc.includes("cyber")) return "network_highway";
  if (explicitLoc.includes("memory_vault") || explicitLoc.includes("memory")) return "memory_vault";
  if (explicitLoc.includes("algorithm_arena") || explicitLoc.includes("algorithm")) return "algorithm_arena";

  // Prioritas 2: setting visual di deskripsi aksi adegan
  const actionLow = `${scene.action} ${scene.time_label}`.toLowerCase();
  if (/\b(lab coding|studio coding|monitor|laptop|meja programmer|ngoding)\b/.test(actionLow)) return "coding_lab";
  if (/\b(data center|ruang server|rak server|ddos|load balancer|overload)\b/.test(actionLow)) return "server_room";
  if (/\b(arena enkripsi|mesin enkripsi|algoritma|sorting|git|branch|merge|struktur data)\b/.test(actionLow)) return "algorithm_arena";
  if (/\b(memori|memory|ram|ssd|cpu|cache|database)\b/.test(actionLow)) return "memory_vault";
  if (/\b(jalur jaringan|jaringan internet|client.*server|firewall|paket data)\b/.test(actionLow)) return "network_highway";

  // Prioritas 3: fallback dari seluruh teks dialog bila adegan edukasi CS
  const combined = `${actionLow} ${scene.beat_id} ${scene.lines.map((l) => l.text).join(" ")}`.toLowerCase();
  if (/\b(data center|ruang server|rak server|ddos|load balancer|cloud server|overload)\b/.test(combined)) {
    return "server_room";
  }
  if (/\b(https|http|tls|ssl|dns|firewall|paket data|packet|jaringan internet|router|peretas|hacker|sadap|menyadap)\b/.test(combined)) {
    return "network_highway";
  }
  if (/\b(ram|ssd|hdd|cpu|cache|register|memori komputer|database|sql|harddisk|prosesor)\b/.test(combined)) {
    return "memory_vault";
  }
  if (/\b(algoritma|sorting|array|linked list|binary search|big-o|hash|hashing|enkripsi|dekripsi|kunci publik|kunci privat|git|branch|merge|commit|struktur data|tree|graph)\b/.test(combined)) {
    return "algorithm_arena";
  }
  if (/\b(coding|ngoding|programmer|developer|komputer|laptop|monitor|terminal|kode|program|bug|syntax|compiler|informatika|computer science)\b/.test(combined)) {
    return "coding_lab";
  }
  return null;
}

/** Buat 1 rak server 3D lengkap dengan barisan LED berkedip. */
function createServerRack(
  x: number,
  z: number,
  alertMode: boolean,
  csAnimated: CSAnimatedItem[],
): THREE.Group {
  const g = new THREE.Group();
  const body = new THREE.Mesh(
    new THREE.BoxGeometry(1.15, 3.3, 0.85),
    new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.72, metalness: 0.25 }),
  );
  body.position.y = 1.65;
  body.castShadow = true;
  body.receiveShadow = true;
  addToonOutline(body, 0x0b0f19);
  g.add(body);

  // 5 slot blade server + LED berkedip
  for (let i = 0; i < 5; i++) {
    const slotY = 0.55 + i * 0.56;
    const slot = new THREE.Mesh(
      new THREE.BoxGeometry(0.98, 0.36, 0.08),
      new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.65 }),
    );
    slot.position.set(0, slotY, 0.43);
    g.add(slot);

    for (let j = 0; j < 3; j++) {
      const col = alertMode
        ? j === 0
          ? 0xef4444
          : 0xf97316
        : j === 0
          ? 0x22c55e
          : 0x38bdf8;
      const led = new THREE.Mesh(
        new THREE.BoxGeometry(0.11, 0.08, 0.04),
        new THREE.MeshBasicMaterial({ color: col }),
      );
      led.position.set(-0.3 + j * 0.22, slotY, 0.48);
      g.add(led);
      csAnimated.push({
        mesh: led,
        kind: "led_blink",
        basePos: led.position.clone(),
        phase: x * 1.7 + i * 0.9 + j * 1.3,
        meta: { alertMode },
      });
    }
  }
  g.position.set(x, 0, z);
  return g;
}

/** Buat gembok emas 3D (untuk HTTPS/Enkripsi) atau perisai Firewall 3D. */
function createSecurityEmblem(isShield: boolean): THREE.Group {
  const g = new THREE.Group();
  if (isShield) {
    const shield = new THREE.Mesh(
      new THREE.CylinderGeometry(0.75, 0.42, 1.25, 6),
      new THREE.MeshStandardMaterial({
        color: 0x0ea5e9,
        emissive: 0x0369a1,
        emissiveIntensity: 0.45,
        roughness: 0.35,
      }),
    );
    shield.scale.set(1.0, 1.0, 0.22);
    shield.castShadow = true;
    addToonOutline(shield);
    g.add(shield);
  } else {
    // Gembok Emas HTTPS ikonik!
    const lockBody = new THREE.Mesh(
      new THREE.BoxGeometry(0.95, 0.82, 0.34),
      new THREE.MeshStandardMaterial({
        color: 0xf5b82e,
        emissive: 0x7c4d00,
        emissiveIntensity: 0.3,
        roughness: 0.35,
      }),
    );
    lockBody.castShadow = true;
    addToonOutline(lockBody);
    g.add(lockBody);

    const shackle = new THREE.Mesh(
      new THREE.TorusGeometry(0.32, 0.09, 10, 18, Math.PI),
      new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.3, metalness: 0.4 }),
    );
    shackle.position.y = 0.4;
    g.add(shackle);

    const keyhole = new THREE.Mesh(
      new THREE.CylinderGeometry(0.11, 0.08, 0.38, 10),
      new THREE.MeshBasicMaterial({ color: 0x1e1828 }),
    );
    keyhole.rotation.x = Math.PI * 0.5;
    keyhole.position.y = -0.02;
    g.add(keyhole);
  }
  return g;
}

export function buildCSWorld(
  threeScene: THREE.Scene,
  sceneBundle: SceneBundle,
  kind: CSWorldKind,
): BuiltCSWorld {
  const disposables: Array<{ dispose: () => void }> = [];
  const csAnimated: CSAnimatedItem[] = [];
  const combined = `${sceneBundle.action} ${sceneBundle.lines.map((l) => l.text).join(" ")}`.toLowerCase();
  const isAlert =
    kind === "case_opening" ||
    /\b(ddos|serangan|hacker|peretas|sadap|menyadap|crash|error|bahaya|bocor|overload|404|dibobol|bobol)\b/.test(combined);

  const bgHex =
    kind === "case_opening"
      ? 0x24121b
      : kind === "coding_lab"
        ? 0x162033
        : kind === "algorithm_arena"
          ? 0x141d2e
          : isAlert
            ? 0x22131c
            : 0x0f1a2d;

  threeScene.background = new THREE.Color(bgHex);
  threeScene.fog = new THREE.Fog(bgHex, 14, 42);

  // Pencahayaan studio tech yang terang, bersih, & modern agar karakter 2D tetap cerah terbaca!
  const hemi = new THREE.HemisphereLight(0xdbeafe, 0x334155, 1.15);
  threeScene.add(hemi);

  const sunLight = new THREE.DirectionalLight(0xfff5e6, 1.65);
  sunLight.position.set(7, 12, 9);
  sunLight.castShadow = true;
  sunLight.shadow.mapSize.width = 1024;
  sunLight.shadow.mapSize.height = 1024;
  sunLight.shadow.camera.near = 1;
  sunLight.shadow.camera.far = 36;
  const d = 12;
  sunLight.shadow.camera.left = -d;
  sunLight.shadow.camera.right = d;
  sunLight.shadow.camera.top = d;
  sunLight.shadow.camera.bottom = -d;
  sunLight.shadow.bias = -0.0008;
  threeScene.add(sunLight);

  const accentHex = isAlert ? 0xf87171 : 0x38bdf8;
  const accentLight = new THREE.PointLight(accentHex, 6.0, 18, 1.4);
  accentLight.position.set(0, 3.6, 2.2);
  threeScene.add(accentLight);

  // Lantai grid tech bercahaya halus (ciri khas CS 3D studio!)
  const gridTex = makeTechGridTexture(
    kind === "coding_lab" ? "#212b3d" : "#152033",
    isAlert ? "#5c2738" : "#274166",
    10,
  );
  disposables.push(gridTex);
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(36, 36),
    new THREE.MeshStandardMaterial({ map: gridTex, roughness: 0.82 }),
  );
  floor.rotation.x = -Math.PI * 0.5;
  floor.receiveShadow = true;
  threeScene.add(floor);

  if (kind === "case_opening") {
    // Panggung OPENING CASE: dinding gelap dramatis + strip neon merah-amber + layar insiden nyata + beacon darurat!
    const backWall = new THREE.Mesh(
      new THREE.BoxGeometry(16, 8.5, 0.35),
      new THREE.MeshStandardMaterial({ color: 0x2a1622, roughness: 0.88 }),
    );
    backWall.position.set(0, 4.25, -3.8);
    backWall.receiveShadow = true;
    threeScene.add(backWall);

    const neon = new THREE.Mesh(
      new THREE.BoxGeometry(10, 0.1, 0.08),
      new THREE.MeshBasicMaterial({ color: 0xef4444 }),
    );
    neon.position.set(0, 4.78, -3.58);
    threeScene.add(neon);

    // Layar Insiden Kasus Nyata 3D di tengah atas (100% muat di 9:16 & tepat di atas 2 tokoh!)
    const caseTex = makeCaseOpeningTexture(combined);
    disposables.push(caseTex);
    const frame = new THREE.Mesh(
      new THREE.BoxGeometry(2.96, 1.82, 0.18),
      new THREE.MeshStandardMaterial({ color: 0x450a0a, roughness: 0.45 }),
    );
    frame.position.set(0, 3.58, -3.52);
    addToonOutline(frame);
    threeScene.add(frame);

    const screen = new THREE.Mesh(
      new THREE.PlaneGeometry(2.74, 1.62),
      new THREE.MeshBasicMaterial({ map: caseTex }),
    );
    screen.position.set(0, 3.58, -3.41);
    threeScene.add(screen);

    // Lampu sirine / warning beacon merah menyala di puncak monitor insiden
    const beacon = new THREE.Mesh(
      new THREE.CylinderGeometry(0.14, 0.18, 0.24, 12),
      new THREE.MeshStandardMaterial({
        color: 0xef4444,
        emissive: 0xdc2626,
        emissiveIntensity: 0.95,
      }),
    );
    beacon.position.set(0, 4.62, -3.48);
    addToonOutline(beacon);
    threeScene.add(beacon);
    csAnimated.push({
      mesh: beacon,
      kind: "led_blink",
      basePos: beacon.position.clone(),
      phase: 0,
      meta: { alertMode: true },
    });

    // Meja kafe / kerja hangat di belakang + cangkir kopi + kubus data merah bocor melesat
    const desk = new THREE.Mesh(
      new THREE.BoxGeometry(2.7, 0.12, 1.0),
      new THREE.MeshStandardMaterial({ color: 0x854d27, roughness: 0.85 }),
    );
    desk.position.set(0, 1.0, -2.55);
    desk.castShadow = true;
    addToonOutline(desk);
    threeScene.add(desk);

    for (let i = 0; i < 3; i++) {
      const leak = new THREE.Mesh(
        new THREE.BoxGeometry(0.24, 0.24, 0.24),
        new THREE.MeshStandardMaterial({
          color: 0xf87171,
          emissive: 0xef4444,
          emissiveIntensity: 0.65,
        }),
      );
      leak.position.set(-1.35, 2.55, -3.1);
      addToonOutline(leak);
      threeScene.add(leak);
      csAnimated.push({
        mesh: leak,
        kind: "packet",
        basePos: leak.position.clone(),
        phase: i * 0.33,
        meta: { startX: -1.45, endX: 1.45, speed: 0.72 },
      });
    }
  } else if (kind === "coding_lab") {
    // Dinding studio modern + strip neon + papan tulis + meja dev dengan monitor kode menyala
    const backWall = new THREE.Mesh(
      new THREE.BoxGeometry(16, 8.5, 0.35),
      new THREE.MeshStandardMaterial({ color: 0x243147, roughness: 0.88 }),
    );
    backWall.position.set(0, 4.25, -3.8);
    backWall.receiveShadow = true;
    threeScene.add(backWall);

    // Strip LED neon cyan di dinding belakang
    const neon = new THREE.Mesh(
      new THREE.BoxGeometry(10, 0.09, 0.08),
      new THREE.MeshBasicMaterial({ color: isAlert ? 0xf87171 : 0x38bdf8 }),
    );
    neon.position.set(0, 4.72, -3.58);
    threeScene.add(neon);

    // Monitor kode raksasa di dinding tengah atas (100% muat di bingkai 9:16 & tepat di atas kepala 2 tokoh!)
    const screenTex = makeMonitorScreenTexture(combined);
    disposables.push(screenTex);
    const frame = new THREE.Mesh(
      new THREE.BoxGeometry(2.88, 1.75, 0.16),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.5 }),
    );
    frame.position.set(0, 3.62, -3.55);
    addToonOutline(frame);
    threeScene.add(frame);

    const screen = new THREE.Mesh(
      new THREE.PlaneGeometry(2.68, 1.56),
      new THREE.MeshBasicMaterial({ map: screenTex }),
    );
    screen.position.set(0, 3.62, -3.45);
    threeScene.add(screen);

    // Meja kerja dev kecil di sisi latar dengan laptop & cangkir kopi
    const desk = new THREE.Mesh(
      new THREE.BoxGeometry(2.6, 0.12, 1.0),
      new THREE.MeshStandardMaterial({ color: 0x7c5030, roughness: 0.85 }),
    );
    desk.position.set(0, 1.0, -2.55);
    desk.castShadow = true;
    addToonOutline(desk);
    threeScene.add(desk);

    const mug = new THREE.Mesh(
      new THREE.CylinderGeometry(0.11, 0.1, 0.22, 10),
      new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.6 }),
    );
    mug.position.set(0.9, 1.17, -2.45);
    addToonOutline(mug);
    threeScene.add(mug);
  } else if (kind === "server_room") {
    // 4 Rak server 3D di belakang + papan label DATA CENTER + paket data melesat di jalur optik!
    for (const [rx, rz] of [
      [-2.25, -3.2],
      [-0.78, -3.5],
      [0.78, -3.5],
      [2.25, -3.2],
    ]) {
      threeScene.add(createServerRack(rx, rz, isAlert, csAnimated));
    }

    const bannerTex = makeLabelTexture(
      isAlert ? "SERVER OVERLOAD!" : "DATA CENTER",
      isAlert ? "#450a0a" : "#0c243b",
      isAlert ? "#ef4444" : "#38bdf8",
      isAlert ? "#fca5a5" : "#e0f2fe",
      isAlert ? "TRAFFIC SPIKE DETECTED" : "99.99% UPTIME",
    );
    disposables.push(bannerTex);
    const banner = new THREE.Mesh(
      new THREE.BoxGeometry(2.65, 0.76, 0.12),
      new THREE.MeshStandardMaterial({ map: bannerTex, roughness: 0.6 }),
    );
    banner.position.set(0, 4.05, -3.45);
    addToonOutline(banner);
    threeScene.add(banner);

    // Kabel serat optik bercahaya & 4 paket data meluncur cepat di latar
    const cable = new THREE.Mesh(
      new THREE.BoxGeometry(6.8, 0.08, 0.14),
      new THREE.MeshBasicMaterial({ color: isAlert ? 0xf87171 : 0x38bdf8 }),
    );
    cable.position.set(0, 0.05, -2.0);
    threeScene.add(cable);

    for (let i = 0; i < 4; i++) {
      const pkt = new THREE.Mesh(
        new THREE.BoxGeometry(0.28, 0.28, 0.28),
        new THREE.MeshStandardMaterial({
          color: isAlert ? 0xef4444 : 0x38bdf8,
          emissive: isAlert ? 0x991b1b : 0x0284c7,
          emissiveIntensity: 0.65,
        }),
      );
      pkt.position.set(-3.0 + i * 1.6, 0.26, -2.0);
      addToonOutline(pkt);
      threeScene.add(pkt);
      csAnimated.push({
        mesh: pkt,
        kind: "packet",
        basePos: pkt.position.clone(),
        phase: i * 0.25,
        meta: { startX: -3.2, endX: 3.2, speed: isAlert ? 0.85 : 0.42 },
      });
    }
  } else if (kind === "network_highway") {
    // Visualisasi 3D Client (kiri) <-> Gembok HTTPS / Peringatan HTTP / Firewall (tengah) <-> Server (kanan)!
    const isFirewall = /\b(firewall|ddos|perisai|blokir)\b/.test(combined);
    const isPlainHttpDanger = /\b(http biasa|tanpa enkripsi|terbuka|polos|kartu pos|disadap|rawan)\b/.test(combined);
    const isEncrypted = /\b(https|gembok|tls|ssl|enkripsi|aman|terkunci)\b/.test(combined) && !isPlainHttpDanger;

    const railY = 3.2;
    const railZ = -3.15;

    // Jalur kabel bercahaya Client <-> Server (kompak agar 100% muat di bingkai 9:16!)
    const bridge = new THREE.Mesh(
      new THREE.BoxGeometry(3.6, 0.1, 0.14),
      new THREE.MeshBasicMaterial({ color: isPlainHttpDanger || isAlert ? 0xf87171 : isEncrypted ? 0x4ade80 : 0x38bdf8 }),
    );
    bridge.position.set(0, railY, railZ);
    threeScene.add(bridge);

    // Label CLIENT (kiri) & SERVER (kanan)
    const clientTex = makeLabelTexture("CLIENT", "#1e3a5f", "#38bdf8", "#e0f2fe", "Browser");
    const serverTex = makeLabelTexture("SERVER", "#14532d", "#4ade80", "#dcfce7", "Cloud");
    disposables.push(clientTex, serverTex);

    const clientBox = new THREE.Mesh(
      new THREE.BoxGeometry(1.06, 0.78, 0.32),
      new THREE.MeshStandardMaterial({ map: clientTex, roughness: 0.6 }),
    );
    clientBox.position.set(-1.26, railY + 0.6, railZ);
    addToonOutline(clientBox);
    threeScene.add(clientBox);

    const serverBox = new THREE.Mesh(
      new THREE.BoxGeometry(1.06, 0.78, 0.32),
      new THREE.MeshStandardMaterial({ map: serverTex, roughness: 0.6 }),
    );
    serverBox.position.set(1.26, railY + 0.6, railZ);
    addToonOutline(serverBox);
    threeScene.add(serverBox);

    if (isPlainHttpDanger && !isFirewall) {
      // Tanda bahaya merah HTTP POLOS (kontras dramatis dengan Gembok Emas HTTPS!)
      const warnTex = makeLabelTexture("HTTP!", "#450a0a", "#ef4444", "#fecaca", "NO LOCK");
      disposables.push(warnTex);
      const warnBox = new THREE.Mesh(
        new THREE.BoxGeometry(1.0, 0.76, 0.24),
        new THREE.MeshStandardMaterial({ map: warnTex, roughness: 0.45 }),
      );
      warnBox.position.set(0, railY + 0.62, railZ + 0.18);
      addToonOutline(warnBox);
      threeScene.add(warnBox);
      csAnimated.push({
        mesh: warnBox,
        kind: "float_bob",
        basePos: warnBox.position.clone(),
        phase: 0,
      });
    } else {
      // Gembok Emas HTTPS / Perisai Firewall berputar pelan di tengah!
      const emblem = createSecurityEmblem(isFirewall);
      emblem.position.set(0, railY + 0.56, railZ + 0.18);
      emblem.scale.setScalar(0.76);
      threeScene.add(emblem);
      csAnimated.push({
        mesh: emblem,
        kind: "spin_slow",
        basePos: emblem.position.clone(),
        phase: 0,
      });
    }

    // Paket data 3D melesat bolak-balik di jalur jaringan!
    const pktCount = isPlainHttpDanger || isAlert ? 4 : 3;
    for (let i = 0; i < pktCount; i++) {
      const col = isPlainHttpDanger || isAlert ? 0xef4444 : isEncrypted ? 0xfbbf24 : 0x38bdf8;
      const pkt = new THREE.Mesh(
        new THREE.BoxGeometry(0.28, 0.24, 0.24),
        new THREE.MeshStandardMaterial({
          color: col,
          emissive: col,
          emissiveIntensity: 0.45,
          roughness: 0.4,
        }),
      );
      pkt.position.set(-1.35, railY + 0.2, railZ + 0.16);
      addToonOutline(pkt);
      threeScene.add(pkt);
      csAnimated.push({
        mesh: pkt,
        kind: "packet",
        basePos: pkt.position.clone(),
        phase: i / pktCount,
        meta: {
          startX: -1.35,
          endX: isAlert && isFirewall ? -0.25 : 1.35,
          speed: isPlainHttpDanger || isAlert ? 0.78 : 0.46,
        },
      });
    }
  } else if (kind === "memory_vault") {
    // 3 Pilar Arsitektur Komputer: CPU (emas) <-> RAM (hijau) <-> SSD/DB (biru) di latar!
    const stageY = 3.15;
    const stageZ = -3.2;

    const bus = new THREE.Mesh(
      new THREE.BoxGeometry(4.4, 0.12, 0.18),
      new THREE.MeshBasicMaterial({ color: 0x38bdf8 }),
    );
    bus.position.set(0, stageY - 0.35, stageZ);
    threeScene.add(bus);

    const cpuTex = makeLabelTexture("CPU", "#451a03", "#f59e0b", "#fef3c7", "Prosesor");
    const ramTex = makeLabelTexture("RAM", "#052e16", "#22c55e", "#dcfce7", "Cepat");
    const ssdTex = makeLabelTexture("SSD / DB", "#172554", "#3b82f6", "#dbeafe", "Permanen");
    disposables.push(cpuTex, ramTex, ssdTex);

    for (const [x, tex, h] of [
      [-1.55, cpuTex, 0.95],
      [0, ramTex, 1.05],
      [1.55, ssdTex, 0.95],
    ] as const) {
      const box = new THREE.Mesh(
        new THREE.BoxGeometry(1.22, h, 0.45),
        new THREE.MeshStandardMaterial({ map: tex, roughness: 0.55 }),
      );
      box.position.set(x, stageY + 0.35, stageZ);
      addToonOutline(box);
      threeScene.add(box);
      csAnimated.push({
        mesh: box,
        kind: "float_bob",
        basePos: box.position.clone(),
        phase: x * 1.4,
      });
    }

    // Blok data meluncur cepat antara CPU, RAM, & SSD
    for (let i = 0; i < 3; i++) {
      const blk = new THREE.Mesh(
        new THREE.BoxGeometry(0.28, 0.28, 0.28),
        new THREE.MeshStandardMaterial({ color: 0xfbbf24, emissive: 0xd97706, emissiveIntensity: 0.55 }),
      );
      blk.position.set(-1.5, stageY - 0.12, stageZ + 0.18);
      addToonOutline(blk);
      threeScene.add(blk);
      csAnimated.push({
        mesh: blk,
        kind: "packet",
        basePos: blk.position.clone(),
        phase: i * 0.33,
        meta: { startX: -1.6, endX: 1.6, speed: 0.65 },
      });
    }
  } else {
    // algorithm_arena: Otomatis pilih visualisasi 3D (Hash/Enkripsi, Git Branch, atau Sorting Bars!)
    const stageZ = -3.2;
    const isHashOrEncrypt = /\b(hash|hashing|enkripsi|dekripsi|kunci|sandi|password|cipher|tls|https)\b/.test(combined);
    const isGit = /\b(git|branch|merge|commit|repo)\b/.test(combined);

    if (isHashOrEncrypt) {
      // Mesin Hash / Enkripsi 3D di tengah atas!
      const machineTex = makeLabelTexture("ENKRIPSI / HASH", "#1e1b4b", "#a78bfa", "#ede9fe", "Plain -> Cipher");
      disposables.push(machineTex);
      const core = new THREE.Mesh(
        new THREE.BoxGeometry(2.1, 1.05, 0.55),
        new THREE.MeshStandardMaterial({ map: machineTex, roughness: 0.45 }),
      );
      core.position.set(0, 3.55, stageZ);
      addToonOutline(core);
      threeScene.add(core);

      const ring = new THREE.Mesh(
        new THREE.TorusGeometry(0.95, 0.06, 10, 24),
        new THREE.MeshBasicMaterial({ color: 0xfbbf24 }),
      );
      ring.position.set(0, 3.55, stageZ + 0.15);
      threeScene.add(ring);
      csAnimated.push({ mesh: ring, kind: "spin_slow", basePos: ring.position.clone(), phase: 0 });

      for (let i = 0; i < 3; i++) {
        const cube = new THREE.Mesh(
          new THREE.BoxGeometry(0.32, 0.32, 0.32),
          new THREE.MeshStandardMaterial({
            color: i % 2 === 0 ? 0x38bdf8 : 0xfbbf24,
            emissive: i % 2 === 0 ? 0x0284c7 : 0xb45309,
            emissiveIntensity: 0.5,
          }),
        );
        cube.position.set(-1.9, 3.55, stageZ + 0.25);
        addToonOutline(cube);
        threeScene.add(cube);
        csAnimated.push({
          mesh: cube,
          kind: "packet",
          basePos: cube.position.clone(),
          phase: i * 0.33,
          meta: { startX: -1.9, endX: 1.9, speed: 0.42 },
        });
      }
    } else if (isGit) {
      // Visualisasi Git Branch 3D (main biru + feat kuning)
      const mainRail = new THREE.Mesh(
        new THREE.BoxGeometry(4.2, 0.1, 0.1),
        new THREE.MeshBasicMaterial({ color: 0x38bdf8 }),
      );
      mainRail.position.set(0, 3.2, stageZ);
      threeScene.add(mainRail);

      const featRail = new THREE.Mesh(
        new THREE.BoxGeometry(2.2, 0.1, 0.1),
        new THREE.MeshBasicMaterial({ color: 0xfbbf24 }),
      );
      featRail.position.set(0, 4.05, stageZ);
      threeScene.add(featRail);

      for (const [cx, cy, col] of [
        [-1.7, 3.2, 0x38bdf8],
        [-0.6, 3.2, 0x38bdf8],
        [0.6, 3.2, 0x38bdf8],
        [1.7, 3.2, 0x4ade80],
        [-0.5, 4.05, 0xfbbf24],
        [0.6, 4.05, 0xfbbf24],
      ] as const) {
        const node = new THREE.Mesh(
          new THREE.SphereGeometry(0.24, 14, 14),
          new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.35 }),
        );
        node.position.set(cx, cy, stageZ + 0.08);
        threeScene.add(node);
        csAnimated.push({ mesh: node, kind: "float_bob", basePos: node.position.clone(), phase: cx * 2 });
      }
    } else {
      // 6 Balok Sorting Bars 3D yang bergerak naik-turun & tersortir!
      const barColors = [0xf43f5e, 0xf97316, 0xeab308, 0x22c55e, 0x38bdf8, 0xa855f7];
      const unsortedH = [1.45, 0.55, 1.85, 0.85, 1.2, 0.42];
      const sortedH = [0.45, 0.72, 1.0, 1.28, 1.56, 1.85];

      const base = new THREE.Mesh(
        new THREE.BoxGeometry(3.8, 0.14, 0.7),
        new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.7 }),
      );
      base.position.set(0, 2.55, stageZ);
      addToonOutline(base);
      threeScene.add(base);

      for (let i = 0; i < 6; i++) {
        const bar = new THREE.Mesh(
          new THREE.BoxGeometry(0.42, 1.0, 0.42),
          new THREE.MeshStandardMaterial({ color: barColors[i], roughness: 0.5 }),
        );
        const bx = -1.45 + i * 0.58;
        bar.position.set(bx, 2.62 + unsortedH[i] * 0.5, stageZ);
        addToonOutline(bar);
        threeScene.add(bar);
        csAnimated.push({
          mesh: bar,
          kind: "sort_bar",
          basePos: new THREE.Vector3(bx, 2.62, stageZ),
          phase: i * 0.5,
          meta: { barIndex: i, baseHeight: unsortedH[i], targetHeight: sortedH[i] },
        });
      }
    }
  }

  return {
    kind,
    accentLight,
    sunLight,
    csAnimated,
    disposables,
  };
}

/** Animasi deterministik per-frame untuk semua objek 3D Informatika (paket data, LED, sorting bars, gembok). */
export function animateCSWorld(csWorld: BuiltCSWorld, timeSec: number, progress: number) {
  for (const item of csWorld.csAnimated) {
    if (item.kind === "packet") {
      const s = item.meta?.startX ?? -2.0;
      const e = item.meta?.endX ?? 2.0;
      const spd = item.meta?.speed ?? 0.45;
      const u = (timeSec * spd + item.phase) % 1.0;
      item.mesh.position.x = s + (e - s) * u;
      item.mesh.position.y = item.basePos.y + Math.sin(u * Math.PI * 2) * 0.06;
      item.mesh.rotation.y = timeSec * 2.2 + item.phase * 4;
    } else if (item.kind === "led_blink") {
      const freq = item.meta?.alertMode ? 8.5 : 3.2;
      const on = Math.sin(timeSec * freq + item.phase * 3.1) > -0.15;
      item.mesh.visible = on;
    } else if (item.kind === "spin_slow") {
      item.mesh.rotation.y = Math.sin(timeSec * 1.3 + item.phase) * 0.45;
      item.mesh.position.y = item.basePos.y + Math.sin(timeSec * 2.2) * 0.08;
    } else if (item.kind === "float_bob") {
      item.mesh.position.y = item.basePos.y + Math.sin(timeSec * 2.0 + item.phase) * 0.09;
    } else if (item.kind === "sort_bar") {
      const h0 = item.meta?.baseHeight ?? 0.8;
      const h1 = item.meta?.targetHeight ?? 1.4;
      const smoothP = Math.max(0, Math.min(1, progress * 1.15));
      const eased = smoothP * smoothP * (3 - 2 * smoothP);
      const h = h0 + (h1 - h0) * eased + Math.sin(timeSec * 3 + item.phase) * 0.04;
      item.mesh.scale.y = Math.max(0.15, h);
      item.mesh.position.y = item.basePos.y + h * 0.5;
    }
  }
}
