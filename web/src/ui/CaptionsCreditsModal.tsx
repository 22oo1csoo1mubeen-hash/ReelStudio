import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { X } from 'lucide-react'
import CaptionsAndCredits from './CaptionsAndCredits'
import type { CaptionSet, Package } from './types'

interface CaptionsCreditsModalProps {
  item: Package
  onClose: () => void
  onBackgroundReview?: () => void
  onCaptionsUpdated?: (next: CaptionSet) => void
  nested?: boolean
}

function formatCategory(cat?: string): string {
  if (!cat) return 'Uncategorized'
  if (cat.toUpperCase() === 'POV') return 'POV'
  return cat.charAt(0).toUpperCase() + cat.slice(1)
}

export default function CaptionsCreditsModal({
  item,
  onClose,
  onBackgroundReview,
  onCaptionsUpdated,
  nested = false,
}: CaptionsCreditsModalProps) {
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
    if (!nested) {
      document.body.style.overflow = 'hidden'
    }
    closeBtnRef.current?.focus()

    const v = videoRef.current
    if (v) {
      v.currentTime = 0
      v.play().catch(() => undefined)
    }

    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        event.stopImmediatePropagation()
        triggerClose()
        return
      }
      if (event.key === 'Tab' && dialogRef.current) {
        const focusables = dialogRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), a[href], video[controls], [tabindex]:not([tabindex="-1"])',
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
      if (!nested) {
        document.body.style.overflow = prevOverflow
      }
      if (v) v.pause()
    }
  }, [triggerClose, nested])

  return createPortal(
    <div className={`pr-modal-backdrop${closing ? ' is-closing' : ''}${nested ? ' is-nested' : ''}`}>
      <button
        type="button"
        className="pr-modal-scrim"
        aria-label="Close captions and credits"
        tabIndex={-1}
        onClick={triggerClose}
      />
      <div
        ref={dialogRef}
        className="pr-modal-card rs-cc-modal-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby={`cc-modal-title-${item.candidate_id}`}
      >
        <button
          ref={closeBtnRef}
          type="button"
          className="pr-modal-close"
          aria-label="Close captions and credits"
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

        <div className="pr-modal-info">
          <h2 id={`cc-modal-title-${item.candidate_id}`} className="pr-modal-title">
            <span className="pr-heading-main">Captions</span>
            <span className="pr-heading-accent">&amp; credits</span>
          </h2>

          <div className="pr-modal-meta">
            <span>{item.language || 'Language'}</span>
            <span className="pr-modal-sep" aria-hidden="true">
              •
            </span>
            <span>{formatCategory(item.category)}</span>
          </div>

          <div className="pr-modal-divider" aria-hidden="true" />

          <CaptionsAndCredits
            item={item}
            compact
            onBackgroundReview={onBackgroundReview}
            onCaptionsUpdated={onCaptionsUpdated}
          />
        </div>
      </div>
    </div>,
    document.body,
  )
}
