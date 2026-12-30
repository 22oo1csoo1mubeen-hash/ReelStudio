import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Calendar, Check, X } from 'lucide-react'
import type { Package } from './types'

const RATING_FIELDS = [
  ['content', 'Content'],
  ['naturalness', 'Naturalness'],
  ['originality', 'Originality'],
  ['background_fit', 'Background fit'],
  ['typography', 'Typography'],
  ['emotional_fit', 'Emotional fit'],
  ['music', 'Music'],
  ['publishability', 'Publishability'],
] as const

const REASON_OPTIONS = [
  ['', 'No reason'],
  ['generic_content', 'Generic content'],
  ['unnatural_writing', 'Unnatural writing'],
  ['repeated_concept', 'Repeated concept'],
  ['unsuitable_background', 'Unsuitable background'],
  ['poor_visual_treatment', 'Poor visual treatment'],
  ['typography_problem', 'Typography problem'],
  ['unsuitable_song', 'Unsuitable song'],
  ['other', 'Other'],
] as const

interface FeedbackModalProps {
  item: Package
  ratings: Record<string, string>
  onRatingsChange: (next: Record<string, string>) => void
  reason: string
  onReasonChange: (next: string) => void
  notes: string
  onNotesChange: (next: string) => void
  onSave: () => void
  onWithdraw: () => void
  onClose: () => void
}

function formatDate(iso?: string): string {
  if (!iso) return 'Today'
  const parsed = Date.parse(iso)
  if (!Number.isFinite(parsed)) return 'Today'
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(new Date(parsed))
}

function formatCategory(cat?: string): string {
  if (!cat) return 'Uncategorized'
  if (cat.toUpperCase() === 'POV') return 'POV'
  return cat.charAt(0).toUpperCase() + cat.slice(1)
}

export default function FeedbackModal({
  item,
  ratings,
  onRatingsChange,
  reason,
  onReasonChange,
  notes,
  onNotesChange,
  onSave,
  onWithdraw,
  onClose,
}: FeedbackModalProps) {
  const [closing, setClosing] = useState(false)
  const dialogRef = useRef<HTMLDivElement>(null)
  const closeBtnRef = useRef<HTMLButtonElement>(null)
  const videoRef = useRef<HTMLVideoElement>(null)
  const closingRef = useRef(false)
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose

  const triggerClose = useCallback(() => {
    if (closingRef.current) return
    closingRef.current = true
    videoRef.current?.pause()
    setClosing(true)
    window.setTimeout(() => onCloseRef.current(), 300)
  }, [])

  useEffect(() => {
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    closeBtnRef.current?.focus()

    const v = videoRef.current
    if (v) {
      v.currentTime = 0
      v.play().catch(() => undefined)
    }

    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        triggerClose()
        return
      }
      if (event.key === 'Tab' && dialogRef.current) {
        const focusables = dialogRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), select:not([disabled]), textarea:not([disabled]), video[controls], [tabindex]:not([tabindex="-1"])',
        )
        if (!focusables.length) return
        const first = focusables[0]
        const last = focusables[focusables.length - 1]
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault()
          last.focus()
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault()
          first.focus()
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = prevOverflow
      if (v) v.pause()
    }
  }, [triggerClose])

  return createPortal(
    <div className={`pr-modal-backdrop${closing ? ' is-closing' : ''}`}>
      <button
        type="button"
        className="pr-modal-scrim"
        aria-label="Close feedback"
        tabIndex={-1}
        onClick={triggerClose}
      />
      <div
        ref={dialogRef}
        className="pr-modal-card pr-fb-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="pr-fb-title"
      >
        <button
          ref={closeBtnRef}
          type="button"
          className="pr-modal-close"
          aria-label="Close feedback"
          onClick={triggerClose}
        >
          <X size={20} strokeWidth={2.2} />
        </button>

        <div className="pr-modal-video-col">
          <div className="pr-modal-video-frame">
            <video
              ref={videoRef}
              src={item.video_url}
              poster={item.preview_url}
              autoPlay
              muted
              loop
              playsInline
              controls
              aria-label={`Reel preview: ${item.text}`}
            />
          </div>
        </div>

        <div className="pr-modal-info pr-fb-info">
          <h2 id="pr-fb-title" className="pr-modal-title">
            <span className="pr-heading-main">Reel</span>
            <span className="pr-heading-accent">feedback</span>
          </h2>

          <div className="pr-modal-meta">
            <Calendar size={15} strokeWidth={2} aria-hidden="true" />
            <span>{formatDate(item.created_at)}</span>
            <span className="pr-modal-sep" aria-hidden="true">
              •
            </span>
            <span>{item.language || 'Language'}</span>
            <span className="pr-modal-sep" aria-hidden="true">
              •
            </span>
            <span>{formatCategory(item.category)}</span>
          </div>

          <div className="pr-modal-divider" aria-hidden="true" />

          <p className="pr-fb-hint">
            Skip leaves a trait unchanged · 1 = needs lots of work · 5 = great. Notes stay private
            on this device.
          </p>

          <div className="pr-fb-grid">
            {RATING_FIELDS.map(([key, label]) => (
              <label key={key} className="pr-fb-field">
                <span>{label}</span>
                <select
                  value={ratings[key] || ''}
                  onChange={(e) => onRatingsChange({ ...ratings, [key]: e.target.value })}
                >
                  <option value="">Skip</option>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>

          <label className="pr-fb-field">
            <span>Reason (optional)</span>
            <select value={reason} onChange={(e) => onReasonChange(e.target.value)}>
              {REASON_OPTIONS.map(([val, label]) => (
                <option key={val || 'none'} value={val}>
                  {label}
                </option>
              ))}
            </select>
          </label>

          <label className="pr-fb-field">
            <span>Private notes</span>
            <textarea
              value={notes}
              maxLength={1000}
              rows={2}
              placeholder="Optional notes on what should improve…"
              onChange={(e) => onNotesChange(e.target.value)}
            />
          </label>

          <div className="pr-fb-actions">
            <button
              type="button"
              className="pr-fb-withdraw"
              onClick={() => {
                onWithdraw()
              }}
            >
              Remove from learning
            </button>
            <button
              type="button"
              className="pr-modal-download-btn pr-fb-save"
              onClick={() => {
                onSave()
                triggerClose()
              }}
            >
              <Check size={18} strokeWidth={2.5} aria-hidden="true" />
              <span>Save private feedback</span>
            </button>
          </div>
        </div>
      </div>
    </div>,
    document.body,
  )
}
