import React from "react";

export default function BrandLogo({ size = 38 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-label="Below Eight ColdTwin logo"
      style={{ flexShrink: 0 }}
    >
      <defs>
        <linearGradient id="ctShield" x1="4" y1="4" x2="44" y2="44" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38bdf8" />
          <stop offset="55%" stopColor="#2563eb" />
          <stop offset="100%" stopColor="#1e3a8a" />
        </linearGradient>
      </defs>
      {/* Cold-chain shield */}
      <rect x="3" y="3" width="42" height="42" rx="11" fill="url(#ctShield)" />
      <rect
        x="4.5"
        y="4.5"
        width="39"
        height="39"
        rx="9.5"
        stroke="rgba(255,255,255,0.28)"
        strokeWidth="1.2"
      />
      {/* Stylized cryo-snowflake / twin nodes */}
      <path
        d="M24 10V38M12 17L36 31M36 17L12 31"
        stroke="rgba(255,255,255,0.32)"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      {/* Central cold-chain vial / thermal core */}
      <circle cx="24" cy="24" r="10.5" fill="#0b1220" stroke="#7dd3fc" strokeWidth="1.8" />
      <text
        x="24"
        y="27.5"
        textAnchor="middle"
        fill="#f8fafc"
        fontSize="10.5"
        fontWeight="800"
        fontFamily="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
      >
        &lt;8°
      </text>
      {/* Safe green indicator dot */}
      <circle cx="37" cy="11" r="4" fill="#22c55e" stroke="#0b1220" strokeWidth="1.5" />
    </svg>
  );
}
