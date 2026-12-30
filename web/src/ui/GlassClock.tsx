import { useEffect, useMemo, useRef, useState } from 'react'

interface GlassClockProps {
  /** Authoritative backend start timestamp (ISO string), if available. */
  startedAt?: string | null
  /** Fallback authoritative elapsed seconds recorded by backend (for completed/resumed/failed sessions). */
  recordedElapsedSeconds?: number
  /** True only when generation is genuinely running and advancing. */
  running: boolean
  /** True when waiting for a provider retry/cooldown rather than actively running. */
  waiting?: boolean
  /** True when generation has genuinely failed or been interrupted. */
  stopped?: boolean
  /** Completed pipeline stage count (0..totalStages). */
  completedStages: number
  totalStages: number
}

const SIZE = 316
const CX = SIZE / 2
const CY = SIZE / 2
const RING_RADIUS = 132
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS

function formatClockParts(totalSeconds: number): { main: string; hasHours: boolean } {
  const safe = Math.max(0, Math.floor(totalSeconds))
  const hours = Math.floor(safe / 3600)
  const mins = Math.floor((safe % 3600) / 60)
  const secs = safe % 60
  if (hours > 0) {
    return {
      main: `${String(hours)}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`,
      hasHours: true,
    }
  }
  return {
    main: `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`,
    hasHours: false,
  }
}

function RollingDigit({ char }: { char: string }) {
  return (
    <span className="rs2-digit-slot">
      <span key={char} className="rs2-digit-char">
        {char}
      </span>
    </span>
  )
}

export default function GlassClock({
  startedAt,
  recordedElapsedSeconds = 0,
  running,
  waiting = false,
  stopped = false,
  completedStages,
  totalStages,
}: GlassClockProps) {
  const startMs = useMemo(() => {
    if (!startedAt) return null
    const parsed = Date.parse(startedAt)
    return Number.isFinite(parsed) ? parsed : null
  }, [startedAt])

  const computeElapsed = (r: boolean, s: number | null, rec: number) => {
    if (r && s !== null) {
      return Math.max(rec, (Date.now() - s) / 1000)
    }
    return Math.max(0, rec)
  }

  const lastStartRef = useRef<number | null>(startMs)
  const [elapsed, setElapsed] = useState<number>(() =>
    computeElapsed(running, startMs, recordedElapsedSeconds),
  )

  useEffect(() => {
    const isNewSession = lastStartRef.current !== startMs
    lastStartRef.current = startMs
    const update = () => {
      if (running && startMs !== null) {
        setElapsed(Math.max(recordedElapsedSeconds, (Date.now() - startMs) / 1000))
      } else if (isNewSession) {
        setElapsed(Math.max(0, recordedElapsedSeconds))
      } else {
        // Freeze at the last shown timestamp when paused/stopped (e.g. Gemini 503) —
        // never snap back to 00:00.
        setElapsed((prev) => Math.max(prev, recordedElapsedSeconds))
      }
    }
    update()
    if (!running) return
    const id = window.setInterval(update, 1000)
    const onVis = () => {
      if (!document.hidden) update()
    }
    document.addEventListener('visibilitychange', onVis)
    return () => {
      window.clearInterval(id)
      document.removeEventListener('visibilitychange', onVis)
    }
  }, [running, startMs, recordedElapsedSeconds])

  const progress = Math.max(0, Math.min(1, totalStages > 0 ? completedStages / totalStages : 0))
  const dashOffset = RING_CIRCUMFERENCE * (1 - progress)

  // Glowing endpoint coordinates on the circle (12 o'clock = -90 deg).
  const tipAngleRad = (progress * 360 - 90) * (Math.PI / 180)
  const tipX = CX + RING_RADIUS * Math.cos(tipAngleRad)
  const tipY = CY + RING_RADIUS * Math.sin(tipAngleRad)

  const ticks = useMemo(() => {
    return Array.from({ length: 60 }, (_, idx) => {
      const angle = (idx * 6 - 90) * (Math.PI / 180)
      const isMajor = idx % 5 === 0
      const rOuter = 119
      const rInner = isMajor ? 105 : 111
      return {
        idx,
        isMajor,
        x1: CX + rInner * Math.cos(angle),
        y1: CY + rInner * Math.sin(angle),
        x2: CX + rOuter * Math.cos(angle),
        y2: CY + rOuter * Math.sin(angle),
      }
    })
  }, [])

  const { main, hasHours } = formatClockParts(elapsed)

  return (
    <div
      className={`rs2-clock-wrap${running ? ' is-running' : ''}${waiting ? ' is-waiting' : ''}${stopped ? ' is-stopped' : ''}`}
      role="progressbar"
      aria-label="Generation stage progress"
      aria-valuemin={0}
      aria-valuemax={totalStages}
      aria-valuenow={completedStages}
      aria-valuetext={`${completedStages} of ${totalStages} stages completed`}
    >
      <div className="rs2-clock-glow" aria-hidden="true" />
      <div className="rs2-clock-shadow" aria-hidden="true" />

      <div className="rs2-clock-body">
        <svg
          className="rs2-clock-svg"
          viewBox={`0 0 ${SIZE} ${SIZE}`}
          aria-hidden="true"
        >
          <defs>
            <linearGradient id="rs2-arc-grad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#ff7c6c" />
              <stop offset="48%" stopColor="#f22f78" />
              <stop offset="100%" stopColor="#c90f6f" />
            </linearGradient>
            <linearGradient id="rs2-glass-grad" x1="18%" y1="8%" x2="82%" y2="92%">
              <stop offset="0%" stopColor="rgba(255,255,255,0.92)" />
              <stop offset="52%" stopColor="rgba(255,244,247,0.68)" />
              <stop offset="100%" stopColor="rgba(254,225,235,0.78)" />
            </linearGradient>
            <linearGradient id="rs2-rim-grad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="rgba(255,255,255,0.98)" />
              <stop offset="35%" stopColor="rgba(247,186,208,0.62)" />
              <stop offset="72%" stopColor="rgba(255,255,255,0.9)" />
              <stop offset="100%" stopColor="rgba(235,146,184,0.72)" />
            </linearGradient>
            <filter id="rs2-tip-glow" x="-120%" y="-120%" width="340%" height="340%">
              <feGaussianBlur stdDeviation="5.5" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Outer glass bevel ring */}
          <circle cx={CX} cy={CY} r={148} fill="url(#rs2-glass-grad)" stroke="url(#rs2-rim-grad)" strokeWidth="2.5" />
          {/* Inner recessed track */}
          <circle
            cx={CX}
            cy={CY}
            r={RING_RADIUS}
            fill="none"
            stroke="rgba(232,188,206,0.34)"
            strokeWidth="12"
          />

          {/* Subtle travelling sheen distinct from actual completed stage progress */}
          {running && !waiting && (
            <g className="rs2-clock-sweep">
              <circle
                cx={CX}
                cy={CY}
                r={RING_RADIUS}
                fill="none"
                stroke="rgba(255,255,255,0.78)"
                strokeWidth="6"
                strokeLinecap="round"
                strokeDasharray={`42 ${RING_CIRCUMFERENCE - 42}`}
                transform={`rotate(-90 ${CX} ${CY})`}
              />
            </g>
          )}

          {/* 60 crisp radial clock ticks */}
          <g className="rs2-clock-ticks">
            {ticks.map((t) => (
              <line
                key={t.idx}
                x1={t.x1}
                y1={t.y1}
                x2={t.x2}
                y2={t.y2}
                stroke={t.isMajor ? 'rgba(182, 76, 118, 0.56)' : 'rgba(205, 128, 158, 0.42)'}
                strokeWidth={t.isMajor ? '1.8' : '1.1'}
                strokeLinecap="round"
              />
            ))}
          </g>

          {/* Completed-stage gradient progress arc */}
          <circle
            className="rs2-clock-arc"
            cx={CX}
            cy={CY}
            r={RING_RADIUS}
            fill="none"
            stroke={stopped ? '#c86079' : waiting ? '#e09168' : 'url(#rs2-arc-grad)'}
            strokeWidth="12"
            strokeLinecap="round"
            strokeDasharray={RING_CIRCUMFERENCE}
            strokeDashoffset={dashOffset}
            transform={`rotate(-90 ${CX} ${CY})`}
          />

          {/* Glowing moving endpoint attached accurately to the completed arc */}
          {progress > 0 && (
            <g className={running ? 'rs2-clock-tip is-breathing' : 'rs2-clock-tip'}>
              <circle
                cx={tipX}
                cy={tipY}
                r="9.5"
                fill="rgba(255, 84, 142, 0.36)"
                filter="url(#rs2-tip-glow)"
              />
              <circle cx={tipX} cy={tipY} r="4.8" fill="#ffffff" />
            </g>
          )}

          {/* Soft inner specular arc reflection */}
          <circle
            cx={CX}
            cy={CY}
            r={122}
            fill="none"
            stroke="rgba(255,255,255,0.55)"
            strokeWidth="1.2"
          />
        </svg>

        {/* Central glass sheen highlight */}
        <div className="rs2-clock-gloss" aria-hidden="true" />

        {/* Elapsed digital readout (aria-hidden so screen readers don't announce every second) */}
        <div className="rs2-clock-readout" aria-hidden="true">
          <div className={`rs2-clock-digits${hasHours ? ' is-long' : ''}`}>
            {hasHours && (
              <>
                <RollingDigit char={main.split(':')[0]} />
                <span className={`rs2-clock-colon${running ? ' is-ticking' : ''}`}>:</span>
              </>
            )}
            <RollingDigit char={main.slice(hasHours ? -5 : 0, -4)} />
            <RollingDigit char={main.slice(-4, -3)} />
            <span className={`rs2-clock-colon${running ? ' is-ticking' : ''}`}>:</span>
            <RollingDigit char={main.slice(-2, -1)} />
            <RollingDigit char={main.slice(-1)} />
          </div>
          <span className="rs2-clock-caption">
            {waiting ? 'Waiting to retry' : stopped ? 'Paused' : 'Elapsed time'}
          </span>
        </div>
      </div>
    </div>
  )
}
