/**
 * Pelukis karakter 2D cel-shaded gaya D'Mation Studio (resolusi tinggi 512x768)
 * untuk dipasang sebagai karakter berdiri di dunia 3D Three.js dengan bayangan & cahaya nyata.
 *
 * Universal untuk segala tokoh cerita Telegram: anak/dewasa/lansia, pria/wanita,
 * seragam SD/formal/rumah, sanggul/hijab/peci/caping/kacamata/kumis, tas ransel bertambal,
 * hingga tokoh hewan/ikan.
 */
import type { ActorSpec, RGB, SceneActorData } from "../types";

export const CHAR_TEX_W = 512;
export const CHAR_TEX_H = 768;

const OUTLINE = "#1e1828";

function rgbStr(c: RGB, alpha = 1): string {
  const r = Math.max(0, Math.min(255, Math.round(c[0])));
  const g = Math.max(0, Math.min(255, Math.round(c[1])));
  const b = Math.max(0, Math.min(255, Math.round(c[2])));
  return alpha < 1 ? `rgba(${r},${g},${b},${alpha})` : `rgb(${r},${g},${b})`;
}

function shade(c: RGB, factor: number): string {
  return rgbStr([c[0] * factor, c[1] * factor, c[2] * factor]);
}

export type CharacterAnimState = {
  readonly timeSec: number;
  readonly isSpeaking: boolean; // RMS suara aktif -> menggerakkan mulut
  readonly isSpeakerTurn?: boolean; // Giliran pembicara aktif -> gestur & mata stabil (tidak berkedip saat jeda suku kata!)
  readonly mouthOpen: number; // 0..1 dari RMS audio asli
  readonly emotion:
    | "happy"
    | "determined"
    | "sad"
    | "worried"
    | "shocked"
    | "sleep"
    | "proud"
    | "neutral";
  readonly pose: SceneActorData["pose"];
  readonly isWalking: boolean;
  readonly walkPhase: number;
  readonly facingSign: 1 | -1; // +1 hadap kanan, -1 hadap kiri
  readonly hasBackpack: boolean;
  readonly gestureStrength: number; // 0..1 saat bicara/menunjuk
  readonly holdProp?: "pencil" | "letter" | "backpack_front" | "book" | null;
  readonly reactionBadge?: "idea" | "question" | "alert" | null;
};

export function inferEmotionFromText(expr: string, lineEmotion?: string): CharacterAnimState["emotion"] {
  const s = `${expr || ""} ${lineEmotion || ""}`.toLowerCase();
  if (/(tertidur|tidur|lelap|pulas)/.test(s)) return "sleep";
  if (/(menangis haru|berbuah manis|bangga|bersyukur|juara|berhasil|gembira.*haru|haru.*berseri|beasiswa penuh)/.test(s)) return "proud";
  if (/(kaget|terkejut|heran|bingung|pusing)/.test(s)) return "shocked";
  if (/(bahagia|gembira|ceria|senyum|tersenyum|tulus|menenangkan|hangat|berseri|lega|damai|kedamaian|kepuasan)/.test(s)) {
    // Jika ada kombinasi "lelah, haru, dan penuh kasih sayang" (Scene 2 Ibu), prioritaskan haru lembut
    if (/(lelah|maaf|sedih|kecewa)/.test(s)) return "sad";
    return "happy";
  }
  if (/(sedih|kecewa|rendah|lesu|lelah|maaf|murung|haru)/.test(s)) return "sad";
  if (/(ragu|takut|cemas|khawatir|malu|gugup)/.test(s)) return "worried";
  if (/(fokus|tekad|tegap|gigih|pantang|serius|semangat|mantap)/.test(s)) return "determined";
  return "neutral";
}

function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
  const rad = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rad, y);
  ctx.arcTo(x + w, y, x + w, y + h, rad);
  ctx.arcTo(x + w, y + h, x, y + h, rad);
  ctx.arcTo(x, y + h, x, y, rad);
  ctx.arcTo(x, y, x + w, y, rad);
  ctx.closePath();
}

function drawFishCharacter(
  ctx: CanvasRenderingContext2D,
  spec: Extract<ActorSpec, { species: "fish" }>,
  state: CharacterAnimState,
) {
  const cx = CHAR_TEX_W * 0.5;
  const cy = CHAR_TEX_H * 0.52 + Math.sin(state.timeSec * 3.2) * 14;
  const tailWag = Math.sin(state.timeSec * 7.5) * 18;

  ctx.save();
  ctx.translate(cx, cy);
  if (state.facingSign < 0) ctx.scale(-1, 1);

  // Sirip ekor
  ctx.fillStyle = rgbStr(spec.fin_color);
  ctx.strokeStyle = OUTLINE;
  ctx.lineWidth = 10;
  ctx.lineJoin = "round";
  ctx.beginPath();
  ctx.moveTo(-95, 0);
  ctx.quadraticCurveTo(-155, -70 + tailWag, -185, -88 + tailWag);
  ctx.quadraticCurveTo(-150, 0 + tailWag * 0.4, -185, 88 + tailWag);
  ctx.quadraticCurveTo(-155, 70 + tailWag, -95, 0);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  // Sirip punggung
  ctx.beginPath();
  ctx.moveTo(-45, -72);
  ctx.quadraticCurveTo(10, -140, 58, -68);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  // Badan ikan bulat lucu bergaya cel-shaded
  const bodyGrad = ctx.createLinearGradient(0, -90, 0, 95);
  bodyGrad.addColorStop(0, rgbStr(spec.body_color));
  bodyGrad.addColorStop(0.65, shade(spec.body_color, 0.88));
  bodyGrad.addColorStop(1, rgbStr(spec.belly_color));
  ctx.fillStyle = bodyGrad;
  ctx.beginPath();
  ctx.ellipse(0, 0, 128, 86, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Mata besar ekspresif + kedipan crisp
  const blinkCycle = state.timeSec % 3.1;
  const isBlinking = blinkCycle > 2.95 || state.emotion === "sleep";
  ctx.fillStyle = "#ffffff";
  ctx.beginPath();
  ctx.arc(54, -18, 28, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  if (isBlinking) {
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 8;
    ctx.beginPath();
    ctx.moveTo(38, -18);
    ctx.lineTo(72, -18);
    ctx.stroke();
  } else {
    ctx.fillStyle = OUTLINE;
    ctx.beginPath();
    ctx.arc(60, -18, 13, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.arc(65, -23, 5, 0, Math.PI * 2);
    ctx.fill();
  }

  // Mulut sinkron RMS audio
  ctx.strokeStyle = OUTLINE;
  ctx.lineWidth = 7;
  if (state.isSpeaking && state.mouthOpen > 0.14) {
    const h = 10 + state.mouthOpen * 24;
    ctx.fillStyle = "#7a2334";
    ctx.beginPath();
    ctx.ellipse(96, 20, 14, h * 0.55, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  } else {
    ctx.beginPath();
    ctx.arc(88, 14, 18, 0.15 * Math.PI, 0.85 * Math.PI);
    ctx.stroke();
  }

  ctx.restore();
}

export function drawDmationCharacter(
  ctx: CanvasRenderingContext2D,
  spec: ActorSpec,
  state: CharacterAnimState,
) {
  ctx.clearRect(0, 0, CHAR_TEX_W, CHAR_TEX_H);

  if (spec.species === "fish") {
    drawFishCharacter(ctx, spec, state);
    return;
  }

  const isChild = spec.age === "child";
  const isFemale = spec.is_female;

  // Proporsi khas D'Mation: isi penuh tinggi kanvas agar tekstur tajam (skala anak vs dewasa diatur oleh 3D planeH!)
  const cx = CHAR_TEX_W * 0.5;
  const scaleMod = 1.08;
  const walkBounce = state.isWalking ? Math.abs(Math.sin(state.walkPhase)) * 14 : 0;
  const talkBounce = state.isSpeaking ? Math.sin(state.timeSec * 14) * state.mouthOpen * 4 : 0;
  const breath = Math.sin(state.timeSec * 2.4) * 3;
  const footY = CHAR_TEX_H - 18;

  ctx.save();
  ctx.translate(cx, footY);
  ctx.scale(scaleMod, scaleMod);
  ctx.translate(0, -walkBounce);

  const legLen = isChild ? 132 : 162;
  const torsoH = isChild ? 196 : 232;
  const torsoW = isChild ? 156 : 176;
  const headR = isChild ? 116 : 114;

  const hipY = -legLen;
  const torsoTopY = hipY - torsoH;
  const headCy = torsoTopY - headR * 0.78 + talkBounce + breath;
  const headTilt =
    state.emotion === "sad" || state.emotion === "worried"
      ? 0.06 * state.facingSign
      : state.isSpeaking
        ? Math.sin(state.timeSec * 5.2) * 0.045
        : state.pose === "sleep"
          ? 0.22
          : Math.sin(state.timeSec * 1.4) * 0.02;

  // 1. TAS RANSEL BIRU BERTAMBAL (di belakang badan jika dipakai)
  if (state.hasBackpack && state.holdProp !== "backpack_front") {
    ctx.save();
    ctx.fillStyle = "#2b63a8";
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 10;
    const bagX = -state.facingSign * 58;
    drawRoundedRect(ctx, bagX - 46, torsoTopY + 18, 92, 134, 24);
    ctx.fill();
    ctx.stroke();
    // Tambalan kain jahitan warna biru muda khas cerita!
    ctx.fillStyle = "#6ea8e0";
    drawRoundedRect(ctx, bagX - 24, torsoTopY + 78, 44, 38, 8);
    ctx.fill();
    ctx.lineWidth = 4;
    ctx.setLineDash([7, 5]);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();
  }

  // 2. KAKI (gaya garis tebal bersih khas D'Mation dengan siklus jalan mulus)
  const stride = state.isWalking ? Math.sin(state.walkPhase) * 34 : 0;
  const liftL = state.isWalking ? Math.max(0, Math.cos(state.walkPhase)) * 18 : 0;
  const liftR = state.isWalking ? Math.max(0, -Math.cos(state.walkPhase)) * 18 : 0;
  const pantsCol = rgbStr(spec.pants_color);
  const legSpread = 34;

  const drawLeg = (side: -1 | 1, dx: number, lift: number) => {
    const startX = side * legSpread;
    const endX = startX + dx;
    const endY = -lift;
    ctx.save();
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 22;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(startX, hipY + 12);
    ctx.lineTo(endX, endY - 8);
    ctx.stroke();

    ctx.strokeStyle = pantsCol;
    ctx.lineWidth = 10;
    ctx.beginPath();
    ctx.moveTo(startX, hipY + 12);
    ctx.lineTo(endX, endY - 12);
    ctx.stroke();

    // Sepatu kecil bundar
    ctx.fillStyle = rgbStr(spec.shoe_color);
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 7;
    ctx.beginPath();
    ctx.ellipse(endX + state.facingSign * 8, endY - 6, 20, 11, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.restore();
  };

  if (state.pose === "write" || state.pose === "sleep") {
    // Duduk di bangku: kaki sedikit ditekuk tenang
    drawLeg(-1, 6, 4);
    drawLeg(1, -6, 4);
  } else {
    drawLeg(-1, stride, liftL);
    drawLeg(1, -stride, liftR);
  }

  // 3. LENGAN BELAKANG (di belakang badan agar rapi)
  const isTurn = state.isSpeakerTurn ?? state.isSpeaking;
  const shirtCol = rgbStr(spec.shirt_color);
  const skinCol = rgbStr(spec.skin);
  const shoulderY = torsoTopY + 46;
  const armWave = state.isWalking
    ? -Math.sin(state.walkPhase) * 32
    : isTurn
      ? Math.sin(state.timeSec * 5.2) * 16 * state.gestureStrength
      : Math.sin(state.timeSec * 2.0) * 5;

  const drawArm = (
    sx: number,
    sy: number,
    ex: number,
    ey: number,
    ctrlX: number,
    ctrlY: number,
    drawHand = true,
  ) => {
    ctx.save();
    ctx.lineCap = "round";
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 26;
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.quadraticCurveTo(ctrlX, ctrlY, ex, ey);
    ctx.stroke();

    ctx.strokeStyle = shirtCol;
    ctx.lineWidth = 13;
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.quadraticCurveTo(ctrlX, ctrlY, ex, ey);
    ctx.stroke();

    if (drawHand) {
      ctx.fillStyle = skinCol;
      ctx.strokeStyle = OUTLINE;
      ctx.lineWidth = 7;
      ctx.beginPath();
      ctx.arc(ex, ey, 16, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
    ctx.restore();
  };

  // Lengan sisi pasif (lewati saat memegang ransel di depan dengan 2 tangan, dan naikkan ke atas meja saat menulis!)
  const backSide = -state.facingSign;
  if (state.holdProp === "backpack_front") {
    // Kedua tangan digambar pada tahap 5 di depan tas ransel
  } else if (state.pose === "write") {
    drawArm(
      backSide * (torsoW * 0.44),
      shoulderY,
      backSide * (torsoW * 0.56),
      shoulderY + 28,
      backSide * (torsoW * 0.68),
      shoulderY + 14,
      false,
    );
  } else {
    drawArm(
      backSide * (torsoW * 0.44),
      shoulderY,
      backSide * (torsoW * 0.48) + armWave * 0.45,
      shoulderY + 96 - Math.abs(armWave) * 0.2,
      backSide * (torsoW * 0.72),
      shoulderY + 52,
    );
  }

  // 4. BADAN KAPSUL KHAS D'MATION (cel-shaded 2 tone + kerah V + kancing putih + rok/celana)
  ctx.save();
  const bodyGrad = ctx.createLinearGradient(-torsoW * 0.5, torsoTopY, torsoW * 0.5, hipY + 30);
  bodyGrad.addColorStop(0, shade(spec.shirt_color, 1.08));
  bodyGrad.addColorStop(0.65, shirtCol);
  bodyGrad.addColorStop(1, shade(spec.shirt_color, 0.82));

  // Bentuk kapsul badan
  ctx.fillStyle = bodyGrad;
  ctx.strokeStyle = OUTLINE;
  ctx.lineWidth = 11;
  drawRoundedRect(ctx, -torsoW * 0.5, torsoTopY, torsoW, torsoH + 14, torsoW * 0.48);
  ctx.fill();
  ctx.stroke();

  // Celana pendek / rok di bagian bawah badan
  ctx.save();
  drawRoundedRect(ctx, -torsoW * 0.5, torsoTopY, torsoW, torsoH + 14, torsoW * 0.48);
  ctx.clip();
  ctx.fillStyle = pantsCol;
  const waistY = hipY - (isFemale ? 58 : 34);
  ctx.fillRect(-torsoW * 0.6, waistY, torsoW * 1.2, 90);
  ctx.strokeStyle = OUTLINE;
  ctx.lineWidth = 7;
  ctx.beginPath();
  ctx.moveTo(-torsoW * 0.55, waistY);
  ctx.lineTo(torsoW * 0.55, waistY);
  ctx.stroke();
  ctx.restore();

  // Ulangi garis luar badan agar tajam
  ctx.strokeStyle = OUTLINE;
  ctx.lineWidth = 11;
  drawRoundedRect(ctx, -torsoW * 0.5, torsoTopY, torsoW, torsoH + 14, torsoW * 0.48);
  ctx.stroke();

  // Kerah V + kancing putih (detail ikonik D'Mation!)
  ctx.strokeStyle = OUTLINE;
  ctx.lineWidth = 7;
  ctx.beginPath();
  ctx.moveTo(-24, torsoTopY + 12);
  ctx.lineTo(0, torsoTopY + 46);
  ctx.lineTo(24, torsoTopY + 12);
  ctx.stroke();

  ctx.fillStyle = "#ffffff";
  for (const by of [torsoTopY + 76, torsoTopY + 114]) {
    ctx.beginPath();
    ctx.arc(0, by, 7, 0, Math.PI * 2);
    ctx.fill();
  }

  // Tali ransel biru di bahu depan (jika membawa ransel)
  if (state.hasBackpack && state.holdProp !== "backpack_front") {
    ctx.strokeStyle = "#2b63a8";
    ctx.lineWidth = 16;
    for (const sx of [-torsoW * 0.3, torsoW * 0.3]) {
      ctx.beginPath();
      ctx.moveTo(sx, torsoTopY + 14);
      ctx.quadraticCurveTo(sx * 1.15, torsoTopY + 78, sx * 0.9, torsoTopY + 132);
      ctx.stroke();
      ctx.strokeStyle = OUTLINE;
      ctx.lineWidth = 4;
      ctx.stroke();
      ctx.strokeStyle = "#2b63a8";
      ctx.lineWidth = 16;
    }
  }
  ctx.restore();

  // 5. LENGAN DEPAN EKSPRESIF (sesuai aksi: menulis di atas meja, menunjuk saat bicara, memegang ransel, berjalan)
  const frontSide = state.facingSign;
  if (state.pose === "write") {
    // Lengan diarahkan ke depan/atas meja agar menyambung ke tangan & pensil 3D di atas buku sketsa (tidak pernah jatuh ke bawah meja!)
    const scribble = Math.sin(state.timeSec * 10) * 10;
    drawArm(
      frontSide * (torsoW * 0.44),
      shoulderY,
      frontSide * (torsoW * 0.62) + scribble * 0.5,
      shoulderY + 26 + Math.cos(state.timeSec * 8) * 4,
      frontSide * (torsoW * 0.72),
      shoulderY + 14,
      false,
    );
  } else if (state.holdProp === "backpack_front") {
    // Memegang tas ransel biru bertambal dengan KEDUA tangan secara stabil sepanjang adegan!
    const bagLift = isTurn ? Math.sin(state.timeSec * 4.5) * 5 - 4 : 0;
    const bagTop = shoulderY + 22 + bagLift;
    ctx.save();
    ctx.fillStyle = "#2b63a8";
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 9;
    drawRoundedRect(ctx, -56, bagTop, 112, 116, 22);
    ctx.fill();
    ctx.stroke();
    // Saku depan & tambalan jahitan rapi
    ctx.fillStyle = "#76b3ea";
    drawRoundedRect(ctx, -28, bagTop + 48, 56, 40, 8);
    ctx.fill();
    ctx.lineWidth = 4;
    ctx.setLineDash([7, 5]);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();
    // Kedua tangan memegang sisi kanan & kiri tas dengan manis
    drawArm(frontSide * (torsoW * 0.44), shoulderY, frontSide * 50, bagTop + 62, frontSide * 84, bagTop + 34);
    drawArm(-frontSide * (torsoW * 0.44), shoulderY, -frontSide * 50, bagTop + 62, -frontSide * 84, bagTop + 34);
  } else if (isTurn && !state.isWalking) {
    // Gestur menunjuk / menjelaskan ekspresif stabil sepanjang giliran bicara (tidak berkedip saat jeda kata!)
    const lift = Math.sin(state.timeSec * 4.8) * 14;
    const hx = frontSide * (torsoW * 0.94);
    const hy = shoulderY + 26 + lift;
    drawArm(frontSide * (torsoW * 0.44), shoulderY, hx, hy, frontSide * (torsoW * 0.72), shoulderY + 28);
  } else if (state.emotion === "proud" || state.pose === "hug") {
    drawArm(frontSide * (torsoW * 0.44), shoulderY, frontSide * 110, shoulderY - 34, frontSide * 88, shoulderY + 12);
  } else {
    drawArm(
      frontSide * (torsoW * 0.44),
      shoulderY,
      frontSide * (torsoW * 0.48) - armWave * 0.55,
      shoulderY + 94 - Math.abs(armWave) * 0.2,
      frontSide * (torsoW * 0.7),
      shoulderY + 48,
    );
  }

  // 6. KEPALA BULAT KHAS D'MATION + RAMBUT + EKSPRESI WAJAH + LIP-SYNC
  ctx.save();
  ctx.translate(0, headCy);
  ctx.rotate(headTilt);

  // Sanggul belakang rambut wanita (di belakang kepala)
  if (spec.hair_style === "bun" || (isFemale && spec.hair_style !== "hijab" && spec.hair_style !== "bob")) {
    ctx.fillStyle = rgbStr(spec.hair_color);
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 10;
    ctx.beginPath();
    ctx.arc(-state.facingSign * (headR * 0.84), 10, 44, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  }

  // Hijab penutup luar (jika tokoh berhijab)
  if (spec.hair_style === "hijab") {
    const hCol = spec.hijab_color ? rgbStr(spec.hijab_color) : "#d9c2a3";
    ctx.fillStyle = hCol;
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 11;
    ctx.beginPath();
    ctx.arc(0, 4, headR + 12, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  }

  // Lingkaran kepala dengan cel-shading hangat (terang kiri atas -> teduh kanan bawah)
  const skinGrad = ctx.createRadialGradient(-headR * 0.28, -headR * 0.25, headR * 0.15, 0, 12, headR * 1.15);
  skinGrad.addColorStop(0, shade(spec.skin, 1.1));
  skinGrad.addColorStop(0.68, skinCol);
  skinGrad.addColorStop(1, shade(spec.skin, 0.8));
  ctx.fillStyle = skinGrad;
  ctx.strokeStyle = OUTLINE;
  ctx.lineWidth = 11;
  ctx.beginPath();
  ctx.arc(0, 0, headR, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Rona pipi hangat halus (membuat ekspresi lebih hidup)
  ctx.fillStyle = "rgba(225, 110, 92, 0.22)";
  ctx.beginPath();
  ctx.ellipse(-52, 18, 20, 11, 0, 0, Math.PI * 2);
  ctx.ellipse(52, 18, 20, 11, 0, 0, Math.PI * 2);
  ctx.fill();

  // Rambut mangkuk / poni rapi khas D'Mation (dipotong bersih dalam batas kepala)
  if (spec.hair_style !== "hijab") {
    ctx.save();
    ctx.beginPath();
    ctx.arc(0, 0, headR + 2, 0, Math.PI * 2);
    ctx.clip();
    ctx.fillStyle = rgbStr(spec.hair_color);
    ctx.beginPath();
    ctx.arc(0, -headR * 0.16, headR * 1.06, Math.PI * 1.02, Math.PI * 1.98);
    // Garis poni sedikit bergelombang khas D'Mation!
    ctx.quadraticCurveTo(headR * 0.45, -headR * 0.22, 0, -headR * 0.36);
    ctx.quadraticCurveTo(-headR * 0.48, -headR * 0.18, -headR * 1.05, -headR * 0.26);
    ctx.closePath();
    ctx.fill();
    // Garis kilap rambut halus
    ctx.strokeStyle = "rgba(255,255,255,0.16)";
    ctx.lineWidth = 8;
    ctx.beginPath();
    ctx.arc(0, -14, headR * 0.78, Math.PI * 1.18, Math.PI * 1.56);
    ctx.stroke();
    ctx.restore();

    // Ulangi outline kepala biar super tajam
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 11;
    ctx.beginPath();
    ctx.arc(0, 0, headR, 0, Math.PI * 2);
    ctx.stroke();
  }

  // Topi / Peci / Caping jika ada di spec
  if (spec.headwear === "peci") {
    ctx.fillStyle = "#1d1b24";
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 9;
    drawRoundedRect(ctx, -headR * 0.72, -headR * 1.14, headR * 1.44, 52, 14);
    ctx.fill();
    ctx.stroke();
  } else if (spec.headwear === "cap") {
    ctx.fillStyle = rgbStr(spec.accent_color);
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 9;
    ctx.beginPath();
    ctx.arc(0, -headR * 0.26, headR * 0.98, Math.PI, Math.PI * 2);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }

  // MATA EKSPRESIF JELAS (TIDAK PERNAH LARI/GAJELAS!)
  const eyeOffsetX = state.facingSign * 10;
  const eyeY = -4;
  const eyeGap = 36;
  const blinkCycle = (state.timeSec + (isChild ? 0.4 : 1.7)) % 3.4;
  const isBlinking = blinkCycle > 3.26;

  ctx.strokeStyle = OUTLINE;
  ctx.fillStyle = OUTLINE;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  const drawEyes = () => {
    const lx = eyeOffsetX - eyeGap;
    const rx = eyeOffsetX + eyeGap;

    if (state.emotion === "sleep") {
      ctx.lineWidth = 9;
      for (const ex of [lx, rx]) {
        ctx.beginPath();
        ctx.arc(ex, eyeY + 4, 16, 0.15 * Math.PI, 0.85 * Math.PI);
        ctx.stroke();
      }
      return;
    }

    if (state.emotion === "happy" || state.emotion === "proud") {
      // Mata > < saat giliran bicara ceria atau ^ ^ hangat (stabil, tidak berkedip tiap suku kata!)
      ctx.lineWidth = 10;
      if (state.emotion === "happy" && isTurn) {
        // > <
        ctx.beginPath();
        ctx.moveTo(lx - 14, eyeY - 12);
        ctx.lineTo(lx + 10, eyeY);
        ctx.lineTo(lx - 14, eyeY + 12);
        ctx.moveTo(rx + 14, eyeY - 12);
        ctx.lineTo(rx - 10, eyeY);
        ctx.lineTo(rx + 14, eyeY + 12);
        ctx.stroke();
      } else {
        // ^ ^ hangat
        for (const ex of [lx, rx]) {
          ctx.beginPath();
          ctx.arc(ex, eyeY + 8, 16, Math.PI * 1.15, Math.PI * 1.85);
          ctx.stroke();
        }
      }
      return;
    }

    if (isBlinking) {
      ctx.lineWidth = 9;
      for (const ex of [lx, rx]) {
        ctx.beginPath();
        ctx.moveTo(ex - 15, eyeY);
        ctx.lineTo(ex + 15, eyeY);
        ctx.stroke();
      }
      return;
    }

    if (state.emotion === "shocked") {
      ctx.lineWidth = 7;
      for (const ex of [lx, rx]) {
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(ex, eyeY, 18, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = OUTLINE;
        ctx.beginPath();
        ctx.arc(ex, eyeY, 7, 0, Math.PI * 2);
        ctx.fill();
      }
      return;
    }

    // Mata bundar tajam ekspresif dengan sorot cahaya jelas + alis sesuai emosi
    for (const ex of [lx, rx]) {
      ctx.fillStyle = OUTLINE;
      ctx.beginPath();
      ctx.ellipse(ex, eyeY, 11, 14, 0, 0, Math.PI * 2);
      ctx.fill();
      // Kilau mata putih konsisten (arah pandang jelas!)
      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.arc(ex + state.facingSign * 3.5, eyeY - 4.5, 4.2, 0, Math.PI * 2);
      ctx.fill();
    }

    // Alis ekspresif
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 8;
    if (state.emotion === "determined") {
      // Alis menukik tegas ke tengah
      ctx.beginPath();
      ctx.moveTo(lx - 18, eyeY - 26);
      ctx.lineTo(lx + 14, eyeY - 19);
      ctx.moveTo(rx + 18, eyeY - 26);
      ctx.lineTo(rx - 14, eyeY - 19);
      ctx.stroke();
    } else if (state.emotion === "sad" || state.emotion === "worried") {
      // Alis melengkung sedih/khawatir ke luar
      ctx.beginPath();
      ctx.moveTo(lx - 18, eyeY - 16);
      ctx.lineTo(lx + 12, eyeY - 26);
      ctx.moveTo(rx + 18, eyeY - 16);
      ctx.lineTo(rx - 12, eyeY - 26);
      ctx.stroke();
    }
  };
  drawEyes();

  // Kacamata jika tokoh berkacamata (misal Pak Dimas)
  if (spec.glasses_style) {
    const lx = eyeOffsetX - eyeGap;
    const rx = eyeOffsetX + eyeGap;
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 7;
    ctx.fillStyle = "rgba(255, 255, 255, 0.16)";
    for (const ex of [lx, rx]) {
      ctx.beginPath();
      ctx.arc(ex, eyeY, 24, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.moveTo(lx + 24, eyeY);
    ctx.lineTo(rx - 24, eyeY);
    ctx.stroke();
  }

  // Kumis tipis jika ada
  if (spec.facial_hair) {
    ctx.strokeStyle = rgbStr(spec.hair_color);
    ctx.lineWidth = 8;
    ctx.beginPath();
    ctx.moveTo(eyeOffsetX - 24, 30);
    ctx.quadraticCurveTo(eyeOffsetX, 20, eyeOffsetX + 24, 30);
    ctx.stroke();
  }

  // Tetes keringat (worried), kilau air mata haru (proud), atau ikon reaksi CS (?, !, bohlam ide)
  if (state.reactionBadge === "idea") {
    // Bohlam ide kuning menyala di kanan-atas kepala!
    ctx.save();
    ctx.translate(headR * 0.88, -headR * 0.72);
    ctx.fillStyle = "#fde047";
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 6;
    ctx.beginPath();
    ctx.arc(0, 0, 22, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#94a3b8";
    ctx.fillRect(-10, 18, 20, 12);
    ctx.strokeRect(-10, 18, 20, 12);
    ctx.strokeStyle = "#fde047";
    ctx.lineWidth = 5;
    for (const [rx, ry] of [[-28, -14], [0, -34], [28, -14]]) {
      ctx.beginPath();
      ctx.moveTo(rx * 0.82, ry * 0.82);
      ctx.lineTo(rx * 1.15, ry * 1.15);
      ctx.stroke();
    }
    ctx.restore();
  } else if (state.reactionBadge === "question") {
    ctx.save();
    ctx.translate(headR * 0.86, -headR * 0.62);
    ctx.fillStyle = "#38bdf8";
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 8;
    ctx.font = "900 58px Arial Black, Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.strokeText("?", 0, 0);
    ctx.fillText("?", 0, 0);
    ctx.restore();
  } else if (state.reactionBadge === "alert") {
    ctx.save();
    ctx.translate(headR * 0.86, -headR * 0.62);
    ctx.fillStyle = "#ef4444";
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 8;
    ctx.font = "900 58px Arial Black, Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.strokeText("!", 0, 0);
    ctx.fillText("!", 0, 0);
    ctx.restore();
  } else if (state.emotion === "worried") {
    ctx.fillStyle = "#8fd4ff";
    ctx.strokeStyle = OUTLINE;
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(headR * 0.68, -44);
    ctx.quadraticCurveTo(headR * 0.84, -18, headR * 0.68, -10);
    ctx.quadraticCurveTo(headR * 0.52, -18, headR * 0.68, -44);
    ctx.fill();
    ctx.stroke();
  } else if (state.emotion === "proud" && !spec.glasses_style) {
    // Kilau bintang hangat kecil di pelipis (tidak pernah tampak seperti air mata di bawah kacamata)
    ctx.fillStyle = "#fde047";
    ctx.beginPath();
    ctx.arc(headR * 0.72, -headR * 0.38, 7, 0, Math.PI * 2);
    ctx.fill();
  }

  // MULUT SINKRON 100% DENGAN AUDIO DUBBING (RMS!)
  const mx = eyeOffsetX;
  const my = 46;
  ctx.strokeStyle = OUTLINE;
  ctx.lineWidth = 8;

  if (state.isSpeaking && state.mouthOpen > 0.08) {
    const openH = Math.max(10, Math.min(40, state.mouthOpen * 44));
    const openW = 22 + state.mouthOpen * 16;
    ctx.fillStyle = "#5c1a27";
    ctx.beginPath();
    if (state.mouthOpen > 0.55) {
      // Mulut terbuka lebar bentuk D ceria/tegas dengan lidah pink khas D'Mation!
      ctx.moveTo(mx - openW, my - 8);
      ctx.lineTo(mx + openW, my - 8);
      ctx.quadraticCurveTo(mx + openW, my + openH, mx, my + openH);
      ctx.quadraticCurveTo(mx - openW, my + openH, mx - openW, my - 8);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      // Gigi atas putih + lidah pink
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(mx - openW * 0.72, my - 4, openW * 1.44, 8);
      ctx.fillStyle = "#ea7c8c";
      ctx.beginPath();
      ctx.ellipse(mx, my + openH * 0.66, openW * 0.52, openH * 0.28, 0, 0, Math.PI * 2);
      ctx.fill();
    } else {
      // Mulut oval bicara natural
      ctx.ellipse(mx, my + 2, openW * 0.78, openH * 0.58, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
  } else {
    // Mulut diam sesuai emosi
    ctx.beginPath();
    if (state.emotion === "sad") {
      ctx.arc(mx, my + 18, 20, Math.PI * 1.18, Math.PI * 1.82);
    } else if (state.emotion === "worried" || state.emotion === "shocked") {
      // Mulut bergelombang ~ khas D'Mation (lihat ref_grid_2.jpg!)
      ctx.moveTo(mx - 24, my + 4);
      ctx.quadraticCurveTo(mx - 12, my - 6, mx, my + 4);
      ctx.quadraticCurveTo(mx + 12, my + 14, mx + 24, my + 4);
    } else if (state.emotion === "sleep") {
      ctx.arc(mx, my + 2, 9, 0, Math.PI * 2);
    } else if (state.emotion === "determined") {
      ctx.moveTo(mx - 22, my + 2);
      ctx.quadraticCurveTo(mx, my + 10, mx + 22, my - 2);
    } else {
      // Senyum hangat bersih
      ctx.arc(mx, my - 4, 24, 0.16 * Math.PI, 0.84 * Math.PI);
    }
    ctx.stroke();
  }

  ctx.restore(); // end head
  ctx.restore(); // end character root
}
