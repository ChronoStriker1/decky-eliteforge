import React from "react";
import { getStickDeadZone, StickSettings } from "../types";

interface CurveGraphSvgProps {
  stick: StickSettings;
  size?: number;
}

export const CurveGraphSvg: React.FC<CurveGraphSvgProps> = ({ stick, size = 160 }) => {
  const pad = 14;
  const inner = size - pad * 2;
  const toX = (v: number) => pad + (v / 255) * inner;
  const toY = (v: number) => pad + inner - (v / 255) * inner;

  const dz = getStickDeadZone(stick);
  const dzWidth = (dz / 255) * inner;
  const pts = [
    { x: 0, y: 0 },
    ...stick.curve.points,
    { x: 255, y: 255 },
  ];
  const polyline = pts.map((p) => `${toX(p.x).toFixed(1)},${toY(p.y).toFixed(1)}`).join(" ");

  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      style={{
        background: "rgba(15, 18, 24, 0.85)",
        borderRadius: 8,
        border: "1px solid rgba(255,255,255,0.12)",
        display: "block",
      }}
    >
      {/* Grid */}
      {[0.25, 0.5, 0.75].map((f) => (
        <g key={f}>
          <line
            x1={pad + inner * f}
            y1={pad}
            x2={pad + inner * f}
            y2={pad + inner}
            stroke="rgba(255,255,255,0.08)"
            strokeWidth={1}
          />
          <line
            x1={pad}
            y1={pad + inner * f}
            x2={pad + inner}
            y2={pad + inner * f}
            stroke="rgba(255,255,255,0.08)"
            strokeWidth={1}
          />
        </g>
      ))}

      {/* Dead zone shading */}
      {dz > 0 && (
        <rect
          x={pad}
          y={pad}
          width={dzWidth}
          height={inner}
          fill="rgba(255, 168, 52, 0.16)"
        />
      )}

      {/* Linear diagonal reference */}
      <line
        x1={pad}
        y1={pad + inner}
        x2={pad + inner}
        y2={pad}
        stroke="rgba(255,255,255,0.22)"
        strokeDasharray="4 4"
        strokeWidth={1}
      />

      {/* Curve polyline */}
      <polyline points={polyline} fill="none" stroke="#2ee652" strokeWidth={2.5} strokeLinejoin="round" />

      {/* Control points */}
      {stick.curve.points.map((pt, i) => (
        <circle
          key={i}
          cx={toX(pt.x)}
          cy={toY(pt.y)}
          r={4}
          fill={i === 0 && dz > 0 ? "#ffa834" : "#3b9eff"}
          stroke="#ffffff"
          strokeWidth={1.2}
        />
      ))}

      {/* Border frame */}
      <rect x={pad} y={pad} width={inner} height={inner} fill="none" stroke="rgba(255,255,255,0.2)" strokeWidth={1} />
    </svg>
  );
};
