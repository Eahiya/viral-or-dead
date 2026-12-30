/*
 * The demo reel, drawn from code so that no video file is needed. The measurements in demo.json come
 * from running the real analysis on a video of these scenes with a computer voice.
 * The colours belong to the picture, not to the design of the app.
 */
export const DEMO_WIDTH = 720;
export const DEMO_HEIGHT = 1280;
const W = DEMO_WIDTH;
const H = DEMO_HEIGHT;

type Pen = CanvasRenderingContext2D;

function sky(pen: Pen, colours: [string, string, string]) {
  const fill = pen.createLinearGradient(0, 0, 0, H);
  fill.addColorStop(0, colours[0]);
  fill.addColorStop(0.55, colours[1]);
  fill.addColorStop(1, colours[2]);
  pen.fillStyle = fill;
  pen.fillRect(0, 0, W, H);
}

function sun(pen: Pen, x: number, y: number, radius: number, glow: string) {
  const fill = pen.createRadialGradient(x, y, radius * 0.2, x, y, radius * 4);
  fill.addColorStop(0, glow);
  fill.addColorStop(1, `${glow}00`);
  pen.fillStyle = fill;
  pen.fillRect(0, 0, W, H);
  pen.fillStyle = "#fff3d6";
  pen.beginPath();
  pen.arc(x, y, radius, 0, Math.PI * 2);
  pen.fill();
}

function hills(pen: Pen, base: number, size: number, seed: number, shift: number, colour: string) {
  const height = (x: number) =>
    size *
    (Math.sin(x * 0.006 + seed) +
      0.5 * Math.sin(x * 0.017 + seed * 2.3) +
      0.25 * Math.sin(x * 0.041 + seed * 5));
  pen.fillStyle = colour;
  pen.beginPath();
  pen.moveTo(0, H);
  for (let x = 0; x <= W; x += 4) pen.lineTo(x, base - height(x + shift));
  pen.lineTo(W, H);
  pen.fill();
}

function runner(pen: Pen, x: number, y: number, scale: number, time: number, colour: string) {
  const step = time * 9;
  const line = (width: number, ...points: [number, number][]) => {
    pen.lineWidth = width;
    pen.beginPath();
    points.forEach(([px, py], i) => (i === 0 ? pen.moveTo(px, py) : pen.lineTo(px, py)));
    pen.stroke();
  };
  pen.save();
  pen.translate(x, y - Math.abs(Math.sin(step)) * 8 * scale);
  pen.scale(scale, scale);
  pen.strokeStyle = pen.fillStyle = colour;
  pen.lineCap = pen.lineJoin = "round";
  pen.beginPath();
  pen.arc(16, -150, 17, 0, Math.PI * 2);
  pen.fill();
  line(26, [10, -118], [-4, -66]);
  for (const phase of [0, Math.PI]) {
    const thigh = Math.sin(step + phase) * 0.95;
    const bend = thigh - Math.max(0, Math.cos(step + phase)) * 1.3;
    const knee: [number, number] = [-4 + Math.sin(thigh) * 42, -62 + Math.cos(thigh) * 42];
    line(15, [-4, -62], knee, [knee[0] + Math.sin(bend) * 42, knee[1] + Math.cos(bend) * 42]);
    const arm = Math.sin(step + phase + Math.PI) * 0.9;
    const elbow: [number, number] = [8 + Math.sin(arm) * 32, -108 + Math.cos(arm) * 32];
    const hand = arm + 1.4;
    line(11, [8, -110], elbow, [elbow[0] + Math.sin(hand) * 28, elbow[1] + Math.cos(hand) * 28]);
  }
  pen.restore();
}

function words(pen: Pen, font: string, y: number, ...lines: string[]) {
  pen.font = `900 80px ${font}`;
  pen.textAlign = "center";
  pen.lineJoin = "round";
  pen.lineWidth = 16;
  pen.strokeStyle = "#000";
  pen.fillStyle = "#fff";
  lines.forEach((line, i) => {
    pen.strokeText(line, W / 2, y + i * 98, W - 40);
    pen.fillText(line, W / 2, y + i * 98, W - 40);
  });
}

/** One moment of the reel. The scene changes match the cuts in demo.json. */
export function drawDemo(pen: Pen, time: number, font: string) {
  if (time < 4) {
    sky(pen, ["#0b1026", "#26305a", "#6d4a63"]);
    pen.fillStyle = "#cfd6ff";
    for (let i = 0; i < 70; i++) pen.fillRect((i * 263) % W, (i * 149) % 600, 2, 2);
    hills(pen, 820, 60, 1, 0, "#1a2143");
    hills(pen, 950, 70, 4, 0, "#10152d");
    hills(pen, 1080, 50, 7, 0, "#080b18");
  } else if (time < 8) {
    const t = time - 4;
    sky(pen, ["#28305f", "#c0607a", "#ffb36b"]);
    sun(pen, 500, 700 - t * 22, 62, "#ffcf8a");
    hills(pen, 820, 60, 1, t * 40, "#7a4a70");
    hills(pen, 950, 70, 4, t * 120, "#44305a");
    hills(pen, 1080, 40, 7, t * 300, "#1b1630");
    runner(pen, 300, 1075, 1.5, t, "#0c0a16");
    if (time > 4.4) words(pen, font, 330, "STOP WAITING");
  } else if (time < 11) {
    const t = time - 8;
    sky(pen, ["#0f2a3a", "#2f7f8a", "#f2d08a"]);
    sun(pen, 200, 480, 50, "#ffe9b0");
    hills(pen, 760, 80, 11, t * 60, "#2b6470");
    hills(pen, 900, 60, 14, t * 160, "#174450");
    pen.fillStyle = "#0a1f28";
    pen.fillRect(0, 1010, W, 300);
    pen.fillStyle = "#f2d08a";
    for (let i = 0; i < 9; i++) {
      pen.fillRect(((((i * 130 - t * 620) % 1170) + 1170) % 1170) - 130, 1130, 72, 10);
    }
    runner(pen, 380, 1080, 1.9, t, "#05141a");
    words(pen, font, 300, "START BEFORE", "YOU ARE READY");
  } else if (time < 17) {
    sky(pen, ["#161616", "#3a3532", "#54443a"]);
    hills(pen, 980, 40, 21, 0, "#23201e");
    hills(pen, 1100, 30, 24, 0, "#121110");
    pen.fillStyle = "#0a0a0a";
    pen.fillRect(340, 820, 40, 170);
    pen.beginPath();
    pen.arc(360, 795, 28, 0, Math.PI * 2);
    pen.fill();
  } else {
    const t = time - 17;
    sky(pen, ["#3b1c4a", "#e0566a", "#ffd27a"]);
    sun(pen, 360, 620 - t * 30, 90 + t * 8, "#ffe2a0");
    hills(pen, 900, 70, 31, t * 80, "#7d2f55");
    hills(pen, 1040, 60, 35, t * 200, "#2c1230");
    runner(pen, 360, 1040, 1.7, t, "#12060f");
    words(pen, font, 320, "DAY ONE");
  }
}
