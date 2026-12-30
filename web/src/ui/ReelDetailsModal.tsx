import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ArrowDownToLine, Calendar, Check, ChevronRight, Copy, MessageSquareText, Music2, X } from 'lucide-react'
import CaptionsCreditsModal from './CaptionsCreditsModal'
import type { Package } from './types'

interface ReelDetailsModalProps {
  item: Package
  onClose: () => void
  onCopyText: (text: string) => Promise<boolean>
  onCopyMusic: (option: Package['music'][number]) => Promise<boolean> | undefined
}

function formatDate(iso?: string): string {
  if (!iso) return 'Date unavailable'
  const parsed = Date.parse(iso)
  if (!Number.isFinite(parsed)) return 'Date unavailable'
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

export default function ReelDetailsModal({
  item,
  onClose,
  onCopyText,
  onCopyMusic,
}: ReelDetailsModalProps) {
  const [closing, setClosing] = useState(false)
  const [captionsOpen, setCaptionsOpen] = useState(false)
  const [copiedText, setCopiedText] = useState(false)
  const [copiedTrackIdx, setCopiedTrackIdx] = useState<number | null>(null)
  const dialogRef = useRef<HTMLDivElement>(null)
  const closeBtnRef = useRef<HTMLButtonElement>(null)
  const videoRef = useRef<HTMLVideoElement>(null)
  const closingRef = useRef(false)
  const captionsOpenRef = useRef(false)
  captionsOpenRef.current = captionsOpen
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose

  const namedOptions = item.music
    .filter((entry) => Boolean(entry.track_title?.trim() && entry.artist_name?.trim()))
    .slice(0, 3)
  const directions = item.music.filter(
    (entry) => !entry.track_title?.trim() || !entry.artist_name?.trim(),
  )

  const downloadHref = item.production_eligible
    ? item.export_url
    : item.evaluation_export_url || ''
  const canDownload = Boolean(downloadHref) && !item.media_deleted_reason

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

    // Start selected video cleanly from the beginning
    const v = videoRef.current
    if (v) {
      v.currentTime = 0
      v.play().catch(() => undefined)
    }

    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        if (captionsOpenRef.current) return
        event.preventDefault()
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
      document.body.style.overflow = prevOverflow
      if (v) {
        v.pause()
      }
    }
  }, [triggerClose])

  useEffect(() => {
    if (!copiedText) return
    const t = window.setTimeout(() => setCopiedText(false), 1600)
    return () => window.clearTimeout(t)
  }, [copiedText])

  useEffect(() => {
    if (copiedTrackIdx === null) return
    const t = window.setTimeout(() => setCopiedTrackIdx(null), 1600)
    return () => window.clearTimeout(t)
  }, [copiedTrackIdx])

  return createPortal(
    <div className={`pr-modal-backdrop${closing ? ' is-closing' : ''}`}>
      <button
        type="button"
        className="pr-modal-scrim"
        aria-label="Close reel details"
        tabIndex={-1}
        onClick={triggerClose}
      />
      <div
        ref={dialogRef}
        className="pr-modal-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="pr-modal-title"
      >
        <button
          ref={closeBtnRef}
          type="button"
          className="pr-modal-close"
          aria-label="Close reel details"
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
          <h2 id="pr-modal-title" className="pr-modal-title">
            <span className="pr-heading-main">Reel</span>
            <span className="pr-heading-accent">details</span>
          </h2>

          <div className="pr-modal-meta">
            <Calendar size={16} strokeWidth={2} aria-hidden="true" />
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

          <div className="pr-modal-text-row">
            <p className="pr-modal-text">{item.text || 'Untitled reel'}</p>
            <button
              type="button"
              className={`pr-copy-btn${copiedText ? ' is-copied' : ''}`}
              aria-label={copiedText ? 'Copied reel text' : 'Copy reel text'}
              onClick={() => {
                void onCopyText(item.text || '').then((ok) => {
                  if (ok) setCopiedText(true)
                })
              }}
            >
              {copiedText ? <Check size={17} strokeWidth={2.5} /> : <Copy size={17} />}
            </button>
          </div>

          <div className="pr-modal-divider" aria-hidden="true" />

          <div className="pr-modal-music-head">
            <Music2 size={18} strokeWidth={2.2} aria-hidden="true" />
            <span>Music picks</span>
          </div>

          {namedOptions.length > 0 ? (
            <div className="pr-modal-music-list">
              {namedOptions.map((song, idx) => (
                <div
                  className="pr-modal-music-row"
                  key={song.option_id || `${song.track_title}-${song.artist_name}-${idx}`}
                >
                  <span className="pr-modal-music-icon" aria-hidden="true">
                    <Music2 size={16} strokeWidth={2.2} />
                  </span>
                  <div className="pr-modal-music-meta">
                    <strong>{song.track_title}</strong>
                    <small>{song.artist_name}</small>
                  </div>
                  <button
                    type="button"
                    className={`pr-copy-btn${copiedTrackIdx === idx ? ' is-copied' : ''}`}
                    aria-label={
                      copiedTrackIdx === idx
                        ? `Copied ${song.track_title}`
                        : `Copy ${song.track_title}`
                    }
                    onClick={() => {
                      void Promise.resolve(onCopyMusic(song)).then((ok) => {
                        if (ok !== false) setCopiedTrackIdx(idx)
                      })
                    }}
                  >
                    {copiedTrackIdx === idx ? <Check size={16} strokeWidth={2.5} /> : <Copy size={16} />}
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="pr-modal-disclaimer">
              {directions.length
                ? `No named track matched · ${directions.slice(0, 2).map((d) => d.title || 'Mood direction').join(' · ')}`
                : 'No music recommendation saved for this reel.'}
            </p>
          )}

          <p className="pr-modal-disclaimer">Music suggestions only · Silent video</p>

          <button
            type="button"
            className="rs2-details-row pr-cc-trigger"
            aria-haspopup="dialog"
            aria-expanded={captionsOpen}
            onClick={() => setCaptionsOpen(true)}
          >
            <span className="rs-cc-trigger-label">
              <MessageSquareText size={15} strokeWidth={2.1} aria-hidden="true" />
              <span>Captions and Credits</span>
            </span>
            <ChevronRight size={16} strokeWidth={2.2} aria-hidden="true" />
          </button>

          <div className="pr-modal-download-wrap">
            {canDownload ? (
              <a className="pr-modal-download-btn" href={downloadHref}>
                <ArrowDownToLine size={20} strokeWidth={2.3} aria-hidden="true" />
                <span>Download Reel</span>
              </a>
            ) : (
              <>
                <button type="button" className="pr-modal-download-btn is-disabled" disabled>
                  <ArrowDownToLine size={20} strokeWidth={2.3} aria-hidden="true" />
                  <span>Download unavailable</span>
                </button>
                <p className="pr-modal-unavail">
                  {item.media_deleted_reason || 'Video file is no longer available on disk.'}
                </p>
              </>
            )}
          </div>
        </div>
      </div>
      {captionsOpen && (
        <CaptionsCreditsModal
          item={item}
          nested
          onClose={() => setCaptionsOpen(false)}
        />
      )}
    </div>,
    document.body,
  )
}
