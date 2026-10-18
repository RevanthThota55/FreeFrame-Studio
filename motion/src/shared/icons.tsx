import React from 'react';

type P = {size?: number; color?: string; color2?: string};

export const PinIcon: React.FC<P> = ({size = 200, color = '#FFD23F', color2 = '#0A0F1F'}) => (
  <svg width={size} height={size * 1.25} viewBox="0 0 100 125">
    <path d="M50 4C26 4 8 22 8 46c0 30 42 73 42 73s42-43 42-73C92 22 74 4 50 4z" fill={color} />
    <circle cx="50" cy="46" r="17" fill={color2} />
  </svg>
);

export const CarIcon: React.FC<P> = ({size = 90, color = '#FFD23F', color2 = '#0A0F1F'}) => (
  <svg width={size} height={size * 0.6} viewBox="0 0 100 60">
    <path d="M14 34l9-17c2-4 6-6 10-6h32c4 0 8 2 10 6l9 17c5 1 8 5 8 10v6H6v-6c0-5 3-9 8-10z" fill={color} />
    <path d="M26 31l6-12c1-2 3-3 5-3h26c2 0 4 1 5 3l6 12z" fill={color2} opacity="0.85" />
    <circle cx="27" cy="50" r="9" fill={color2} /><circle cx="27" cy="50" r="4" fill="#9aa3c0" />
    <circle cx="73" cy="50" r="9" fill={color2} /><circle cx="73" cy="50" r="4" fill="#9aa3c0" />
  </svg>
);

export const AutoIcon: React.FC<P> = ({size = 90, color = '#22E3A6', color2 = '#0A0F1F'}) => (
  <svg width={size} height={size * 0.7} viewBox="0 0 100 70">
    <path d="M18 14c0-5 4-8 9-8h34c10 0 18 6 21 15l6 22v13H12V22c0-4 2-7 6-8z" fill={color} />
    <path d="M24 14h30v20H24z" fill={color2} opacity="0.8" />
    <path d="M60 14h3c6 0 11 4 13 10l3 10H60z" fill={color2} opacity="0.8" />
    <rect x="8" y="40" width="84" height="6" rx="3" fill={color2} opacity="0.35" />
    <circle cx="28" cy="58" r="9" fill={color2} /><circle cx="28" cy="58" r="4" fill="#9aa3c0" />
    <circle cx="78" cy="58" r="9" fill={color2} /><circle cx="78" cy="58" r="4" fill="#9aa3c0" />
  </svg>
);

export const BikeIcon: React.FC<P> = ({size = 90, color = '#FF7A59', color2 = '#0A0F1F'}) => (
  <svg width={size} height={size * 0.62} viewBox="0 0 100 62">
    <circle cx="20" cy="44" r="15" fill="none" stroke={color2} strokeWidth="7" />
    <circle cx="80" cy="44" r="15" fill="none" stroke={color2} strokeWidth="7" />
    <path d="M20 44l18-22h22l20 22" fill="none" stroke={color} strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" />
    <path d="M38 22l10 22h12" fill="none" stroke={color} strokeWidth="8" strokeLinecap="round" />
    <path d="M56 10h14l6 12" fill="none" stroke={color2} strokeWidth="7" strokeLinecap="round" />
    <rect x="30" y="12" width="20" height="8" rx="4" fill={color2} />
  </svg>
);

export const RupeeIcon: React.FC<P> = ({size = 70, color = '#0A0F1F'}) => (
  <svg width={size} height={size} viewBox="0 0 100 100">
    <path d="M28 20h46M28 38h46M28 20h16c14 0 22 8 22 18s-8 18-22 18H30l34 30" fill="none" stroke={color} strokeWidth="10" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

export const ShieldIcon: React.FC<P & {fill?: number}> = ({size = 70, color = '#0A0F1F', fill = 1}) => (
  <svg width={size} height={size} viewBox="0 0 100 100">
    <path d="M50 6l36 14v26c0 24-16 40-36 48C30 86 14 70 14 46V20z" fill="none" stroke={color} strokeWidth="9" strokeLinejoin="round" />
    <path d="M33 50l12 12 22-24" fill="none" stroke={color} strokeWidth="10" strokeLinecap="round" strokeLinejoin="round"
      strokeDasharray="60" strokeDashoffset={60 * (1 - fill)} />
  </svg>
);

export const LiveIcon: React.FC<P & {t?: number}> = ({size = 70, color = '#0A0F1F', t = 0}) => (
  <svg width={size} height={size} viewBox="0 0 100 100">
    <circle cx="50" cy="50" r="14" fill={color} />
    <circle cx="50" cy="50" r={22 + (t % 1) * 24} fill="none" stroke={color} strokeWidth="7" opacity={1 - (t % 1)} />
    <circle cx="50" cy="50" r={22 + ((t + 0.5) % 1) * 24} fill="none" stroke={color} strokeWidth="7" opacity={1 - ((t + 0.5) % 1)} />
  </svg>
);

export const CheckBadge: React.FC<P & {p?: number}> = ({size = 64, color = '#22E3A6', color2 = '#0A0F1F', p = 1}) => (
  <svg width={size} height={size} viewBox="0 0 100 100">
    <circle cx="50" cy="50" r="46" fill={color} />
    <path d="M28 52l15 15 30-32" fill="none" stroke={color2} strokeWidth="11" strokeLinecap="round" strokeLinejoin="round"
      strokeDasharray="70" strokeDashoffset={70 * (1 - p)} />
  </svg>
);

export const StarIcon: React.FC<P> = ({size = 34, color = '#FFD23F'}) => (
  <svg width={size} height={size} viewBox="0 0 100 100">
    <path d="M50 6l13 28 30 3-23 20 7 30-27-16-27 16 7-30L7 37l30-3z" fill={color} />
  </svg>
);

export const DownloadIcon: React.FC<P & {bounce?: number}> = ({size = 70, color = '#0A0F1F', bounce = 0}) => (
  <svg width={size} height={size} viewBox="0 0 100 100">
    <g transform={`translate(0 ${bounce})`}>
      <path d="M50 12v50M28 42l22 22 22-22" fill="none" stroke={color} strokeWidth="11" strokeLinecap="round" strokeLinejoin="round" />
    </g>
    <path d="M16 74v12h68V74" fill="none" stroke={color} strokeWidth="11" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);
