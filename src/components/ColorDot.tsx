import React from "react";

export const ColorDot: React.FC<{ size: number; color: string; glow?: number }> = ({
  size,
  color,
  glow,
}) => (
  <span
    style={{
      width: size,
      height: size,
      borderRadius: "50%",
      background: color,
      display: "inline-block",
      boxShadow: glow ? `0 0 ${glow}px ${color}` : undefined,
    }}
  />
);
