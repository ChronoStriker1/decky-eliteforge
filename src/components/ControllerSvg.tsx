import React, { useMemo } from "react";
import { InputState, RemappableControlKey, RGBColor, rgbToCss } from "../types";

// Body outline traced from "Xbox One Elite Wireless Controller Series 2 (Model 1797)" by mliu92 (CC BY-SA 2.0),
// ported from EliteForge's ControllerArt.swift.
const OUTLINE_POINTS: [number, number][] = [
  [501.9, 46.0], [631.9, 46.0], [637.9, 45.3], [651.9, 40.7], [679.9, 26.7], [687.9, 24.0], [695.7, 22.7], [701.0, 22.7],
  [717.9, 25.1], [743.9, 30.7], [755.9, 34.0], [781.9, 43.1], [793.9, 48.4], [805.9, 55.1], [815.9, 61.8], [827.2, 72.0],
  [840.6, 92.0], [859.2, 112.0], [874.3, 130.0], [880.3, 140.0], [883.0, 146.0], [904.6, 206.0], [919.9, 252.0], [933.7, 298.0],
  [949.4, 356.0], [964.6, 424.0], [968.3, 450.0], [971.9, 482.0], [971.9, 492.0], [973.9, 510.0], [973.9, 538.0], [970.6, 572.0],
  [965.4, 596.0], [961.0, 610.0], [951.4, 630.0], [943.9, 642.0], [931.9, 656.0], [923.9, 663.1], [915.9, 668.9], [907.9, 673.6],
  [891.9, 680.7], [875.9, 685.6], [867.9, 686.7], [859.9, 684.7], [843.9, 673.1], [823.9, 654.0], [802.8, 630.0], [774.6, 594.0],
  [763.9, 582.7], [753.9, 573.8], [739.9, 562.2], [725.9, 553.1], [713.9, 546.9], [699.9, 543.1], [667.9, 540.0], [599.9, 540.0],
  [581.9, 538.0], [418.1, 538.0], [400.1, 540.0], [332.1, 540.0], [300.1, 543.1], [290.1, 545.6], [280.1, 549.8], [260.1, 562.2],
  [246.1, 573.8], [230.8, 588.0], [217.2, 604.0], [197.2, 630.0], [176.1, 654.0], [156.1, 673.1], [140.1, 684.7], [134.1, 686.4],
  [130.1, 686.7], [118.1, 684.0], [108.1, 680.7], [96.1, 675.6], [80.1, 666.2], [68.1, 656.0], [59.2, 646.0], [50.8, 634.0],
  [39.0, 610.0], [34.6, 596.0], [29.4, 572.0], [26.1, 538.0], [26.1, 510.0], [28.1, 492.0], [28.1, 482.0], [31.7, 450.0],
  [35.4, 424.0], [50.6, 356.0], [58.6, 326.0], [80.1, 252.0], [95.4, 206.0], [117.0, 146.0], [119.7, 140.0], [125.7, 130.0],
  [140.8, 112.0], [159.4, 92.0], [172.8, 72.0], [184.1, 61.8], [194.1, 55.1], [206.1, 48.4], [218.1, 43.1], [244.1, 34.0],
  [256.1, 30.7], [282.1, 25.1], [299.0, 22.7], [304.3, 22.7], [312.1, 24.0], [320.1, 26.7], [346.1, 39.8], [354.1, 43.1],
  [362.1, 45.3], [368.1, 46.0], [498.1, 46.0],
];

function buildCatmullRomPath(pts: [number, number][]): string {
  const n = pts.length;
  let d = `M ${pts[0][0].toFixed(1)} ${pts[0][1].toFixed(1)}`;
  for (let i = 0; i < n; i++) {
    const p0 = pts[(i - 1 + n) % n];
    const p1 = pts[i];
    const p2 = pts[(i + 1) % n];
    const p3 = pts[(i + 2) % n];
    const c1x = p1[0] + (p2[0] - p0[0]) / 6;
    const c1y = p1[1] + (p2[1] - p0[1]) / 6;
    const c2x = p2[0] - (p3[0] - p1[0]) / 6;
    const c2y = p2[1] - (p3[1] - p1[1]) / 6;
    d += ` C ${c1x.toFixed(1)} ${c1y.toFixed(1)}, ${c2x.toFixed(1)} ${c2y.toFixed(1)}, ${p2[0].toFixed(1)} ${p2[1].toFixed(1)}`;
  }
  return d + " Z";
}

const BODY_PATH = buildCatmullRomPath(OUTLINE_POINTS);

interface ControllerSvgProps {
  input?: InputState;
  highlighted?: RemappableControlKey | null;
  lightColor?: RGBColor | null;
  brightness?: number;
  activeSlot?: number | null;
  paddleLabels?: { p1?: string; p2?: string; p3?: string; p4?: string };
  maxWidth?: number;
}

const XBOX_GLOW = "#2ee652";
const SELECT_BLUE = "#3b9eff";

export const ControllerSvg: React.FC<ControllerSvgProps> = ({
  input,
  highlighted = null,
  lightColor = null,
  brightness = 100,
  activeSlot = null,
  paddleLabels,
  maxWidth = 360,
}) => {
  const pressedSet = useMemo(() => new Set(input?.buttons ?? []), [input?.buttons]);
  const isPressed = (key: string) => pressedSet.has(key);
  const isSelected = (key: RemappableControlKey) => highlighted === key;

  const ltPull = Math.min(1, (input?.leftTrigger ?? 0) / 1023);
  const rtPull = Math.min(1, (input?.rightTrigger ?? 0) / 1023);
  const lsDx = ((input?.leftStickX ?? 0) / 32768) * 18;
  const lsDy = -((input?.leftStickY ?? 0) / 32768) * 18;
  const rsDx = ((input?.rightStickX ?? 0) / 32768) * 18;
  const rsDy = -((input?.rightStickY ?? 0) / 32768) * 18;
  const slotToShow = input?.activeSlot ?? activeSlot ?? 0;
  const ledCss = rgbToCss(lightColor, brightness);

  const btnStroke = (key: RemappableControlKey, pressed: boolean) =>
    isSelected(key) ? SELECT_BLUE : pressed ? XBOX_GLOW : "rgba(255,255,255,0.22)";
  const btnStrokeW = (key: RemappableControlKey, pressed: boolean) =>
    isSelected(key) ? 5 : pressed ? 3.5 : 1.8;

  const faceButtons: { key: RemappableControlKey; label: string; cx: number; cy: number }[] = [
    { key: "y", label: "Y", cx: 790.5, cy: 150 },
    { key: "x", label: "X", cx: 716.5, cy: 222.5 },
    { key: "b", label: "B", cx: 861.5, cy: 222.5 },
    { key: "a", label: "A", cx: 790.5, cy: 295 },
  ];

  const paddles: { key: RemappableControlKey; id: string; sub?: string; x: number; y: number; left: boolean }[] = [
    { key: "paddleUpperLeft", id: "P3", sub: paddleLabels?.p3, x: 274, y: 568, left: true },
    { key: "paddleLowerLeft", id: "P4", sub: paddleLabels?.p4, x: 274, y: 626, left: true },
    { key: "paddleUpperRight", id: "P1", sub: paddleLabels?.p1, x: 590, y: 568, left: false },
    { key: "paddleLowerRight", id: "P2", sub: paddleLabels?.p2, x: 590, y: 626, left: false },
  ];

  return (
    <svg
      viewBox="0 0 1000 810"
      style={{ width: "100%", maxWidth, height: "auto", display: "block", margin: "0 auto" }}
      aria-label="Xbox Elite Series 2 Controller"
    >
      <defs>
        <linearGradient id="ef-body" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#3c4048" />
          <stop offset="50%" stopColor="#23262c" />
          <stop offset="100%" stopColor="#16181c" />
        </linearGradient>
        <linearGradient id="ef-paddle" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#9aa0aa" />
          <stop offset="100%" stopColor="#4f545e" />
        </linearGradient>
      </defs>

      {/* Triggers */}
      {[
        { key: "leftTrigger" as RemappableControlKey, label: "LT", x: 165, pull: ltPull },
        { key: "rightTrigger" as RemappableControlKey, label: "RT", x: 695, pull: rtPull },
      ].map((t) => {
        const active = t.pull > 0.06;
        return (
          <g key={t.key}>
            <rect
              x={t.x}
              y={14}
              width={140}
              height={42}
              rx={12}
              fill="#1c1f24"
              stroke={btnStroke(t.key, active)}
              strokeWidth={btnStrokeW(t.key, active)}
            />
            {t.pull > 0.01 && (
              <rect
                x={t.x + 3}
                y={17}
                width={Math.max(6, 134 * t.pull)}
                height={36}
                rx={9}
                fill={XBOX_GLOW}
                opacity={0.7}
              />
            )}
            <text x={t.x + 70} y={42} textAnchor="middle" fill="#e6ecf5" fontSize={22} fontWeight={700}>
              {t.label}
            </text>
          </g>
        );
      })}

      {/* Main body translated below triggers */}
      <g transform="translate(0, 64)">
        {/* Back Paddles (hanging cleanly below inner body) */}
        {paddles.map((p) => {
          const pressed = isPressed(p.key);
          const sel = isSelected(p.key);
          return (
            <g key={p.key}>
              <rect
                x={p.x}
                y={p.y}
                width={136}
                height={42}
                rx={14}
                fill={pressed ? XBOX_GLOW : "url(#ef-paddle)"}
                stroke={sel ? SELECT_BLUE : pressed ? XBOX_GLOW : "rgba(255,255,255,0.35)"}
                strokeWidth={sel ? 5 : 2}
              />
              <text
                x={p.x + 68}
                y={p.y + 27}
                textAnchor="middle"
                fill={pressed ? "#09150c" : "#111318"}
                fontSize={19}
                fontWeight={800}
              >
                {p.sub ? `${p.id} · ${p.sub}` : p.id}
              </text>
            </g>
          );
        })}

        {/* Silhouette */}
        <path d={BODY_PATH} fill="url(#ef-body)" stroke="rgba(255,255,255,0.22)" strokeWidth={3} />

        {/* Bumpers */}
        {[
          { key: "leftBumper" as RemappableControlKey, label: "LB", x: 162, y: 36 },
          { key: "rightBumper" as RemappableControlKey, label: "RB", x: 708, y: 36 },
        ].map((b) => {
          const pressed = isPressed(b.key);
          return (
            <g key={b.key}>
              <rect
                x={b.x}
                y={b.y}
                width={130}
                height={34}
                rx={12}
                fill={pressed ? XBOX_GLOW : "#6c727f"}
                stroke={btnStroke(b.key, pressed)}
                strokeWidth={btnStrokeW(b.key, pressed)}
              />
              <text
                x={b.x + 65}
                y={b.y + 24}
                textAnchor="middle"
                fill={pressed ? "#08140b" : "#101216"}
                fontSize={20}
                fontWeight={800}
              >
                {b.label}
              </text>
            </g>
          );
        })}

        {/* Xbox Guide Button */}
        <circle cx={500} cy={107.5} r={50} fill={ledCss} opacity={0.18} />
        <circle
          cx={500}
          cy={107.5}
          r={40}
          fill="#101216"
          stroke={isPressed("guide") ? XBOX_GLOW : ledCss}
          strokeWidth={isPressed("guide") ? 5 : 3.5}
        />
        <text
          x={500}
          y={121}
          textAnchor="middle"
          fill={isPressed("guide") ? XBOX_GLOW : ledCss}
          fontSize={38}
          fontWeight={800}
        >
          X
        </text>

        {/* View / Menu */}
        {[
          { key: "view", label: "⧉", cx: 420, cy: 220 },
          { key: "menu", label: "≡", cx: 580, cy: 220 },
        ].map((b) => {
          const pressed = isPressed(b.key);
          return (
            <g key={b.key}>
              <circle
                cx={b.cx}
                cy={b.cy}
                r={22}
                fill={pressed ? XBOX_GLOW : "#14161b"}
                stroke={pressed ? XBOX_GLOW : "rgba(255,255,255,0.25)"}
                strokeWidth={2}
              />
              <text x={b.cx} y={b.cy + 8} textAnchor="middle" fill={pressed ? "#09150c" : "#cfd6e0"} fontSize={22}>
                {b.label}
              </text>
            </g>
          );
        })}

        {/* Profile button + 3 LEDs */}
        <rect x={473} y={263} width={54} height={22} rx={11} fill="#14161b" stroke="rgba(255,255,255,0.2)" strokeWidth={1.5} />
        {[376, 396, 416].map((y, idx) => {
          const lit = slotToShow > idx;
          return (
            <rect
              key={idx}
              x={486}
              y={y}
              width={28}
              height={8}
              rx={4}
              fill={lit ? "#ffffff" : "#111318"}
              stroke="rgba(255,255,255,0.25)"
              strokeWidth={1.2}
            />
          );
        })}

        {/* Left & Right Sticks */}
        {[
          { key: "leftStick" as RemappableControlKey, cx: 220, cy: 216, dx: lsDx, dy: lsDy, label: "LS" },
          { key: "rightStick" as RemappableControlKey, cx: 656.5, cy: 386.5, dx: rsDx, dy: rsDy, label: "RS" },
        ].map((s) => {
          const pressed = isPressed(s.key);
          return (
            <g key={s.key}>
              <circle cx={s.cx} cy={s.cy} r={80} fill="#111318" stroke="rgba(255,255,255,0.12)" strokeWidth={2} />
              <circle
                cx={s.cx + s.dx}
                cy={s.cy + s.dy}
                r={58}
                fill={pressed ? "rgba(46,230,82,0.35)" : "#282c34"}
                stroke={btnStroke(s.key, pressed)}
                strokeWidth={btnStrokeW(s.key, pressed)}
              />
              <circle cx={s.cx + s.dx} cy={s.cy + s.dy} r={34} fill="#1c1f26" />
              <text x={s.cx + s.dx} y={s.cy + s.dy + 7} textAnchor="middle" fill="#a8b2c2" fontSize={18} fontWeight={700}>
                {s.label}
              </text>
            </g>
          );
        })}

        {/* D-Pad */}
        <circle cx={343.5} cy={386.5} r={80} fill="#12141a" stroke="rgba(255,255,255,0.12)" strokeWidth={2} />
        {[
          { key: "dpadUp" as RemappableControlKey, x: 320, y: 318, w: 47, h: 48 },
          { key: "dpadDown" as RemappableControlKey, x: 320, y: 407, w: 47, h: 48 },
          { key: "dpadLeft" as RemappableControlKey, x: 274, y: 363, w: 48, h: 47 },
          { key: "dpadRight" as RemappableControlKey, x: 365, y: 363, w: 48, h: 47 },
        ].map((d) => {
          const pressed = isPressed(d.key);
          return (
            <rect
              key={d.key}
              x={d.x}
              y={d.y}
              width={d.w}
              height={d.h}
              rx={8}
              fill={pressed ? XBOX_GLOW : "#4c525d"}
              stroke={btnStroke(d.key, pressed)}
              strokeWidth={btnStrokeW(d.key, pressed)}
            />
          );
        })}
        <rect x={320} y={363} width={47} height={47} fill="#4c525d" />

        {/* A B X Y */}
        {faceButtons.map((b) => {
          const pressed = isPressed(b.key);
          return (
            <g key={b.key}>
              <circle
                cx={b.cx}
                cy={b.cy}
                r={34}
                fill={pressed ? XBOX_GLOW : "#14161b"}
                stroke={btnStroke(b.key, pressed)}
                strokeWidth={btnStrokeW(b.key, pressed)}
              />
              <text
                x={b.cx}
                y={b.cy + 12}
                textAnchor="middle"
                fill={pressed ? "#09150c" : "#d9e1ec"}
                fontSize={32}
                fontWeight={700}
              >
                {b.label}
              </text>
            </g>
          );
        })}
      </g>
    </svg>
  );
};
