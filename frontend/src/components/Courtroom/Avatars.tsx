import { motion } from 'framer-motion'

interface AvatarProps {
  amplitude: number
  isSpeaking: boolean
}

export function JudgeAvatar({ amplitude, isSpeaking }: AvatarProps) {
  const ringScale = isSpeaking ? 1 + amplitude * 0.28 : 1
  const outerScale = isSpeaking ? 1 + amplitude * 0.48 : 1.02

  return (
    <div className="relative flex flex-col items-center justify-center">
      {/* Live audio-reactive concentric waveform rings */}
      <motion.div
        animate={{
          scale: outerScale,
          opacity: isSpeaking ? 0.3 + amplitude * 0.45 : 0.08,
        }}
        transition={{ duration: 0.09, ease: 'easeOut' }}
        className="pointer-events-none absolute -top-2 h-44 w-44 rounded-full border border-[#C8A253]/60"
      />
      <motion.div
        animate={{
          scale: ringScale,
          opacity: isSpeaking ? 0.45 + amplitude * 0.5 : 0.14,
        }}
        transition={{ duration: 0.08, ease: 'easeOut' }}
        className="pointer-events-none absolute top-1 h-36 w-36 rounded-full border-2 border-[#C8A253] shadow-[0_0_32px_rgba(200,162,83,0.35)]"
      />

      {/* Portrait medallion + stylized Judge SVG */}
      <div className="relative z-10 flex h-36 w-36 items-end justify-center overflow-hidden rounded-full border-2 border-[#C8A253]/80 bg-gradient-to-b from-[#1B2439] via-[#131A2A] to-[#0B0F19] shadow-2xl">
        <svg viewBox="0 0 160 160" className="h-36 w-36" aria-label="Presiding Judge Avatar">
          {/* Subtle courtroom halo backdrop */}
          <defs>
            <radialGradient id="judgeGlow" cx="50%" cy="35%" r="55%">
              <stop offset="0%" stopColor="#C8A253" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#0B0F19" stopOpacity="0" />
            </radialGradient>
          </defs>
          <rect width="160" height="160" fill="url(#judgeGlow)" />

          {/* Shoulders & judicial black robe */}
          <path
            d="M22 160 C26 118, 50 104, 80 104 C110 104, 134 118, 138 160 Z"
            fill="#0F141F"
            stroke="#334155"
            strokeWidth="1.5"
          />
          {/* Crimson judicial sash accent */}
          <path d="M58 106 L80 146 L102 106 L94 104 L80 130 L66 104 Z" fill="#1E293B" />
          {/* Crisp white Indian judicial neckband */}
          <path d="M72 106 L80 120 L88 106 Z" fill="#F3F4F6" />
          <rect x="74" y="114" width="4.5" height="22" rx="1.5" fill="#F3F4F6" />
          <rect x="81.5" y="114" width="4.5" height="22" rx="1.5" fill="#F3F4F6" />

          {/* Neck */}
          <rect x="71" y="90" width="18" height="20" rx="6" fill="#C99A73" />

          {/* Head */}
          <ellipse cx="80" cy="68" rx="24" ry="28" fill="#D5A67E" />

          {/* Distinguished silver-streaked hair */}
          <path
            d="M55 66 C53 42, 66 34, 80 34 C94 34, 107 42, 105 66 C103 52, 95 45, 80 45 C65 45, 57 52, 55 66 Z"
            fill="#64748B"
          />
          <path
            d="M58 55 C62 42, 72 39, 80 39 C88 39, 98 42, 102 55"
            fill="none"
            stroke="#CBD5E1"
            strokeWidth="2"
            strokeLinecap="round"
            opacity="0.7"
          />

          {/* Gold-rimmed spectacles */}
          <circle cx="69" cy="68" r="7.5" fill="none" stroke="#C8A253" strokeWidth="1.8" />
          <circle cx="91" cy="68" r="7.5" fill="none" stroke="#C8A253" strokeWidth="1.8" />
          <line x1="76.5" y1="68" x2="83.5" y2="68" stroke="#C8A253" strokeWidth="1.6" />
          {/* Eyes */}
          <circle cx="69" cy="68.5" r="2" fill="#1E293B" />
          <circle cx="91" cy="68.5" r="2" fill="#1E293B" />

          {/* Brows */}
          <path d="M62 59 Q69 56.5 75 59" fill="none" stroke="#475569" strokeWidth="2.2" strokeLinecap="round" />
          <path d="M85 59 Q91 56.5 98 59" fill="none" stroke="#475569" strokeWidth="2.2" strokeLinecap="round" />

          {/* Nose & composed mouth (subtle speaking animation) */}
          <path d="M80 69 L78 78 L82 78" fill="none" stroke="#A6744F" strokeWidth="1.4" strokeLinecap="round" />
          <motion.ellipse
            cx="80"
            cy="85"
            rx="5.5"
            animate={{ ry: isSpeaking ? 1.5 + amplitude * 2.8 : 1.1 }}
            transition={{ duration: 0.08 }}
            fill="#7C4D35"
          />
        </svg>
      </div>

      {/* Elevated Judicial Bench silhouette */}
      <div className="relative z-20 -mt-3 flex h-8 w-64 items-center justify-center rounded-t-lg border-x border-t border-[#C8A253]/60 bg-gradient-to-b from-[#2A1E15] to-[#17110D] shadow-lg">
        <div className="h-0.5 w-48 rounded-full bg-[#C8A253]/45" />
      </div>
      <div className="z-20 flex h-3 w-72 items-center justify-center rounded-b border border-[#C8A253]/30 bg-[#120D0A]" />
    </div>
  )
}

export function AdvocateAvatar({ amplitude, isSpeaking }: AvatarProps) {
  const ringScale = isSpeaking ? 1 + amplitude * 0.25 : 1
  const outerScale = isSpeaking ? 1 + amplitude * 0.42 : 1.02

  return (
    <div className="relative flex flex-col items-center justify-center">
      {/* Audio-reactive cool-steel/gold rings */}
      <motion.div
        animate={{
          scale: outerScale,
          opacity: isSpeaking ? 0.28 + amplitude * 0.4 : 0.07,
        }}
        transition={{ duration: 0.09, ease: 'easeOut' }}
        className="pointer-events-none absolute -top-2 h-40 w-40 rounded-full border border-[#60A5FA]/50"
      />
      <motion.div
        animate={{
          scale: ringScale,
          opacity: isSpeaking ? 0.42 + amplitude * 0.48 : 0.14,
        }}
        transition={{ duration: 0.08, ease: 'easeOut' }}
        className="pointer-events-none absolute top-1 h-32 w-32 rounded-full border-2 border-[#93C5FD]/80 shadow-[0_0_28px_rgba(96,165,250,0.3)]"
      />

      <div className="relative z-10 flex h-32 w-32 items-end justify-center overflow-hidden rounded-full border-2 border-[#94A3B8]/60 bg-gradient-to-b from-[#172033] via-[#131A2A] to-[#0B0F19] shadow-2xl">
        <svg viewBox="0 0 160 160" className="h-32 w-32" aria-label="Opposing Advocate Avatar">
          <defs>
            <radialGradient id="advGlow" cx="50%" cy="35%" r="55%">
              <stop offset="0%" stopColor="#60A5FA" stopOpacity="0.18" />
              <stop offset="100%" stopColor="#0B0F19" stopOpacity="0" />
            </radialGradient>
          </defs>
          <rect width="160" height="160" fill="url(#advGlow)" />

          {/* Formal black advocate coat & bandhgala collar */}
          <path
            d="M28 160 C32 120, 54 106, 80 106 C106 106, 128 120, 132 160 Z"
            fill="#111827"
            stroke="#475569"
            strokeWidth="1.5"
          />
          {/* White advocate bands */}
          <path d="M71 106 L80 120 L89 106 Z" fill="#F3F4F6" />
          <rect x="74.5" y="114" width="4" height="20" rx="1.2" fill="#F3F4F6" />
          <rect x="81.5" y="114" width="4" height="20" rx="1.2" fill="#F3F4F6" />

          {/* Neck */}
          <rect x="72" y="90" width="16" height="18" rx="5" fill="#C4936C" />

          {/* Head */}
          <ellipse cx="80" cy="69" rx="22" ry="26" fill="#CF9E76" />

          {/* Crisp dark hair */}
          <path
            d="M56 67 C55 43, 66 36, 81 36 C95 36, 105 44, 104 67 C101 51, 92 46, 80 46 C68 46, 59 52, 56 67 Z"
            fill="#1E293B"
          />

          {/* Eyes & sharp brows */}
          <circle cx="70" cy="69" r="2.2" fill="#0F172A" />
          <circle cx="90" cy="69" r="2.2" fill="#0F172A" />
          <path d="M63 61 L75 62" stroke="#1E293B" strokeWidth="2.2" strokeLinecap="round" />
          <path d="M85 62 L97 61" stroke="#1E293B" strokeWidth="2.2" strokeLinecap="round" />

          {/* Nose & animated speaking mouth */}
          <path d="M80 70 L78.5 78 L81.5 78" fill="none" stroke="#9F6F4B" strokeWidth="1.3" strokeLinecap="round" />
          <motion.ellipse
            cx="80"
            cy="85"
            rx="5"
            animate={{ ry: isSpeaking ? 1.5 + amplitude * 2.6 : 1.0 }}
            transition={{ duration: 0.08 }}
            fill="#6E4431"
          />
        </svg>
      </div>

      {/* Counsel table edge */}
      <div className="relative z-20 -mt-2 h-5 w-52 rounded-t border-x border-t border-[#94A3B8]/40 bg-gradient-to-b from-[#1E293B] to-[#0F172A] shadow-lg" />
    </div>
  )
}
