import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  ArrowDownToLine,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Heart,
  LoaderCircle,
  Music2,
  X,
} from 'lucide-react'
import FeedbackModal from './FeedbackModal'
import type { Package } from './types'

interface ReelCardV2Props {
  item: Package
  onReview: (item: Package, decision: 'approved' | 'rejected', reason?: string) => void
  onDetailedFeedback: (item: Package, payload: Record<string, unknown>) => void
  onWithdrawFeedback: (item: Package) => void
  onReject: () => void
  onDownload: () => void
  onCopy: (option: Package['music'][number]) => Promise<boolean> | undefined
  onMusic: () => void
  menu: string | null
  setMenu: (value: string | null) => void
  onRegenerate: (component: 'background' | 'transformation' | 'typography' | 'content') => void
  regeneratingLabel?: string | null
  regenDisabled?: boolean
  expanded: boolean
  onExpand: () => void
  onBackgroundReview: () => void
}

function assessmentSummary(value: Record<string, unknown>) {
  const checks = Array.isArray(value.checks)
    ? value.checks.filter((item): item is Record<string, unknown> => typeof item === 'object' && item !== null)
    : []
  if (!checks.length) {
    return { summary: 'Unavailable; no linked assessment was returned.', details: ['Assessment status: unassessed'] }
  }
  const counts = new Map<string, number>()
  for (const check of checks) {
    const status = typeof check.status === 'string' ? check.status : 'not_assessed'
    counts.set(status, (counts.get(status) || 0) + 1)
  }
  const summary = [...counts].map(([status, count]) => `${count} ${status.replaceAll('_', ' ')}`).join(' · ')
  const statuses = ['creative_quality_status', 'technical_validity_status', 'originality_status', 'production_eligibility_status']
    .filter((key) => typeof value[key] === 'string')
    .map((key) => `${key.replaceAll('_', ' ')}: ${String(value[key])}`)
  const missing = Array.isArray(value.missing_evidence) ? value.missing_evidence.map(String) : []
  return { summary, details: [...statuses, ...(missing.length ? [`Missing evidence: ${missing.join(', ')}`] : [])] }
}

function formatCategory(cat?: string): string {
  if (!cat) return 'Uncategorized'
  if (cat.toUpperCase() === 'POV') return 'POV'
  return cat.charAt(0).toUpperCase() + cat.slice(1)
}

export default function ReelCardV2({
  item,
  onReview,
  onDetailedFeedback,
  onWithdrawFeedback,
  onReject,
  onDownload,
  onCopy,
  onMusic,
  menu,
  setMenu,
  onRegenerate,
  regeneratingLabel = null,
  regenDisabled = false,
  expanded,
  onExpand,
  onBackgroundReview,
}: ReelCardV2Props) {
  const favKey = `rs_fav:${item.candidate_id}:${item.revision_id}`
  const [favorite, setFavorite] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem(favKey) === '1'
    } catch {
      return false
    }
  })
  const [feedbackOpen, setFeedbackOpen] = useState(false)
  const [ratings, setRatings] = useState<Record<string, string>>({})
  const [feedbackNotes, setFeedbackNotes] = useState('')
  const [feedbackReason, setFeedbackReason] = useState('')
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null)
  const [downloadedOnce, setDownloadedOnce] = useState(false)
  const videoRef = useRef<HTMLVideoElement>(null)
  const feedbackBtnRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const v = videoRef.current
    if (!v || typeof IntersectionObserver === 'undefined') return
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) {
          v.play().catch(() => undefined)
        } else {
          v.pause()
        }
      },
      { threshold: 0.1 },
    )
    obs.observe(v)
    return () => obs.disconnect()
  }, [])

  useEffect(() => {
    if (copiedIdx === null) return
    const timer = window.setTimeout(() => setCopiedIdx(null), 1600)
    return () => window.clearTimeout(timer)
  }, [copiedIdx])

  const namedOptions = item.music
    .filter((entry) => Boolean(entry.track_title?.trim() && entry.artist_name?.trim()))
    .slice(0, 3)
  const directions = item.music.filter((entry) => !entry.track_title?.trim() || !entry.artist_name?.trim())
  const assessment = assessmentSummary(item.quality)
  const review = item.review?.revision_id === item.revision_id ? item.review : undefined
  const reviewLabel = review ? (review.decision === 'approved' ? 'Approved' : 'Rejected') : 'Review required'
  const isRegenerating = Boolean(regeneratingLabel)
  const isLongText = (item.text || '').length > 54

  function toggleFavorite() {
    const next = !favorite
    setFavorite(next)
    try {
      if (next) window.localStorage.setItem(favKey, '1')
      else window.localStorage.removeItem(favKey)
    } catch {
      // Ignore storage quota / private mode issues
    }
  }

  async function handleCopy(song: Package['music'][number], idx: number) {
    const result = await onCopy(song)
    if (result !== false) setCopiedIdx(idx)
  }

  const downloadHref = item.production_eligible ? item.export_url : item.evaluation_export_url
  const downloadLabel = item.production_eligible ? 'Download' : 'Download'
  const downloadTitle = item.production_eligible
    ? 'Download production-eligible silent Reel MP4'
    : 'Download silent preview MP4 (review license in Details & provenance before posting)'

  return (
    <article className={`rs2-card${isRegenerating ? ' is-regenerating' : ''}`}>
      <div className="rs2-video-col">
        <div className="rs2-video-frame">
          <video
            ref={videoRef}
            src={item.video_url}
            poster={item.preview_url}
            autoPlay
            muted
            loop
            controls={!isRegenerating}
            playsInline
            preload="metadata"
            aria-label={`Reel preview: ${item.text}`}
          />
          {isRegenerating && (
            <div className="rs2-regen-overlay" role="status" aria-live="polite">
              <div className="rs2-regen-shimmer" aria-hidden="true" />
              <span className="rs2-regen-ring" aria-hidden="true">
                <LoaderCircle size={28} strokeWidth={2.3} />
              </span>
              <span className="rs2-regen-status">{regeneratingLabel}</span>
              <span className="rs2-regen-sub">This usually takes a few seconds</span>
            </div>
          )}
        </div>
      </div>

      <div className="rs2-detail-col">
        <div className="rs2-meta-row">
          <p className="rs2-meta-label">
            {item.language || 'Language'} · {formatCategory(item.category)}
          </p>
          <button
            type="button"
            className={`rs2-fav-btn${favorite ? ' is-faved' : ''}`}
            aria-pressed={favorite}
            aria-label={favorite ? 'Remove from favorites' : 'Save as favorite'}
            onClick={toggleFavorite}
          >
            <Heart size={18} strokeWidth={2} fill={favorite ? 'currentColor' : 'none'} />
          </button>
        </div>

        <h3 className={`rs2-reel-text${isLongText ? ' is-long' : ''}`}>
          {item.text || 'Untitled reel'}
        </h3>

        <div className="rs2-divider" aria-hidden="true" />

        <div className="rs2-music-head">
          <Music2 size={15} strokeWidth={2.2} aria-hidden="true" />
          <span>Music picks</span>
        </div>

        {namedOptions.length > 0 ? (
          <div className="rs2-music-list">
            {namedOptions.map((song, idx) => (
              <div
                className="rs2-music-row"
                key={song.option_id || `${song.track_title}-${song.artist_name}-${idx}`}
              >
                <span className="rs2-music-icon" aria-hidden="true">
                  <Music2 size={14} strokeWidth={2.2} />
                </span>
                <div className="rs2-music-meta">
                  <strong title={song.track_title || undefined}>{song.track_title}</strong>
                  <small title={song.artist_name || undefined}>{song.artist_name}</small>
                </div>
                <button
                  type="button"
                  className={`rs2-copy-btn${copiedIdx === idx ? ' is-copied' : ''}`}
                  aria-label={copiedIdx === idx ? `Copied ${song.track_title}` : `Copy ${song.track_title}`}
                  onClick={() => void handleCopy(song, idx)}
                >
                  {copiedIdx === idx ? <Check size={15} strokeWidth={2.6} /> : <Copy size={15} />}
                </button>
              </div>
            ))}
          </div>
        ) : (
          <div className="rs2-music-empty">
            {directions.length
              ? `No named song matched · ${directions.slice(0, 2).map((d) => d.title || 'Mood direction').join(' · ')}`
              : 'No music recommendation returned for this reel.'}
          </div>
        )}

        <div className="rs2-card-bottom">
          <div className="rs2-review-row">
            <span
              className={`rs2-review-state${review?.decision === 'approved' ? ' is-approved' : review?.decision === 'rejected' ? ' is-rejected' : ''}`}
            >
              <i className="rs2-review-dot" aria-hidden="true" />
              {reviewLabel}
            </span>
            <button
              ref={feedbackBtnRef}
              type="button"
              className={`rs2-feedback-trigger${feedbackOpen ? ' is-open' : ''}`}
              aria-haspopup="dialog"
              aria-expanded={feedbackOpen}
              onClick={() => setFeedbackOpen(true)}
            >
              <span>Feedback</span>
              <ChevronRight size={15} strokeWidth={2.2} aria-hidden="true" />
            </button>
          </div>

          {feedbackOpen && (
            <FeedbackModal
              item={item}
              ratings={ratings}
              onRatingsChange={setRatings}
              reason={feedbackReason}
              onReasonChange={setFeedbackReason}
              notes={feedbackNotes}
              onNotesChange={setFeedbackNotes}
              onSave={() =>
                onDetailedFeedback(item, {
                  ratings: Object.fromEntries(
                    Object.entries(ratings)
                      .filter(([, value]) => value)
                      .map(([key, value]) => [key, Number(value)]),
                  ),
                  favorite,
                  notes: feedbackNotes,
                  decision: review?.decision,
                  reason_codes: feedbackReason ? [feedbackReason] : [],
                })
              }
              onWithdraw={() => onWithdrawFeedback(item)}
              onClose={() => {
                setFeedbackOpen(false)
                window.setTimeout(() => feedbackBtnRef.current?.focus(), 0)
              }}
            />
          )}

          <div className="rs2-action-grid">
            <button
              type="button"
              className={`rs2-btn rs2-btn--approve${review?.decision === 'rejected' ? ' is-blocked' : ''}`}
              disabled={
                isRegenerating || review?.decision === 'approved' || review?.decision === 'rejected'
              }
              title={
                review?.decision === 'rejected'
                  ? 'Already rejected — cannot approve'
                  : review?.decision === 'approved'
                    ? 'Already approved'
                    : undefined
              }
              onClick={() => onReview(item, 'approved')}
            >
              <Check size={16} strokeWidth={2.5} aria-hidden="true" />
              <span>{review?.decision === 'approved' ? 'Approved' : 'Approve'}</span>
            </button>

            <div className="rs2-regen-wrap">
              <button
                type="button"
                className={`rs2-btn rs2-btn--outline${isRegenerating ? ' is-loading' : ''}`}
                disabled={regenDisabled || isRegenerating}
                aria-expanded={!regenDisabled && menu === item.candidate_id}
                onClick={() => {
                  if (regenDisabled || isRegenerating) return
                  setMenu(menu === item.candidate_id ? null : item.candidate_id)
                }}
              >
                {isRegenerating ? (
                  <>
                    <LoaderCircle className="rs2-btn-spin" size={14} strokeWidth={2.4} aria-hidden="true" />
                    <span>Updating…</span>
                  </>
                ) : (
                  <>
                    <span>Regenerate</span>
                    <ChevronDown size={15} strokeWidth={2.2} aria-hidden="true" />
                  </>
                )}
              </button>
              {!regenDisabled && !isRegenerating && menu === item.candidate_id && (
                <div className="rs2-regen-menu">
                  <button type="button" onClick={() => void onMusic()}>
                    Music recommendation
                    <small>Fresh live discovery · no re-render</small>
                  </button>
                  <button type="button" onClick={() => onRegenerate('background')}>
                    Change background
                    <small>Fresh asset + transform</small>
                  </button>
                  <button type="button" onClick={() => onRegenerate('transformation')}>
                    Change transformation
                    <small>New filmic recipe</small>
                  </button>
                  <button type="button" onClick={() => onRegenerate('typography')}>
                    Typography &amp; placement
                    <small>Font, size, position</small>
                  </button>
                  <button type="button" onClick={() => onRegenerate('content')}>
                    Change content
                    <small>Fresh line · 1 Gemini call</small>
                  </button>
                </div>
              )}
            </div>

            <button
              type="button"
              className={`rs2-btn rs2-btn--outline${review?.decision === 'approved' ? ' is-blocked' : ''}`}
              disabled={
                isRegenerating || review?.decision === 'approved' || review?.decision === 'rejected'
              }
              title={
                review?.decision === 'approved'
                  ? 'Already approved — cannot reject'
                  : review?.decision === 'rejected'
                    ? 'Already rejected'
                    : undefined
              }
              onClick={onReject}
            >
              <X size={15} strokeWidth={2.3} aria-hidden="true" />
              <span>{review?.decision === 'rejected' ? 'Rejected' : 'Reject'}</span>
            </button>

            <a
              className={`rs2-btn rs2-btn--download${downloadedOnce ? ' is-downloaded' : item.production_eligible || review?.decision === 'approved' ? ' is-eligible' : ''}`}
              href={downloadHref}
              title={
                review?.decision === 'approved'
                  ? `${downloadTitle} — moves reel to Previous reels`
                  : downloadTitle
              }
              onClick={() => {
                setDownloadedOnce(true)
                onDownload()
              }}
            >
              <ArrowDownToLine size={15} strokeWidth={2.2} aria-hidden="true" />
              <span>{downloadedOnce ? 'Downloaded' : downloadLabel}</span>
            </a>
          </div>

          <button
            type="button"
            className="rs2-details-row"
            aria-expanded={expanded}
            onClick={onExpand}
          >
            <span>{expanded ? 'Hide details' : 'Details & provenance'}</span>
            <ChevronDown size={16} strokeWidth={2.2} aria-hidden="true" />
          </button>
        </div>
      </div>

      {expanded &&
        createPortal(
          <div className="details-backdrop">
            <section
              className="details-dialog"
              role="dialog"
              aria-modal="true"
              aria-labelledby={`details-title-${item.candidate_id}`}
            >
              <button
                type="button"
                className="modal-close"
                onClick={onExpand}
                aria-label="Close details"
              >
                <X />
              </button>
              <p className="eyebrow">Saved Reel · provenance</p>
              <h3 id={`details-title-${item.candidate_id}`}>Details and provenance</h3>
              <div className="reel-details">
                <div>
                  <strong>Background</strong>
                  <span>
                    {item.background.asset_id || 'Asset ID unavailable'} ·{' '}
                    {item.background.provider || 'Provider unavailable'}
                  </span>
                  <span>Creator: {item.background.creator || 'Not recorded'}</span>
                  <span>Authorization: {item.background.authorization_status || 'Not established'}</span>
                  <span>License: {item.background.license || 'Not recorded'}</span>
                  {item.background.source_url && (
                    <a href={item.background.source_url} target="_blank" rel="noreferrer">
                      Original source ↗
                    </a>
                  )}
                  {item.background.license_url && (
                    <a href={item.background.license_url} target="_blank" rel="noreferrer">
                      License reference ↗
                    </a>
                  )}
                  <button type="button" className="text-button" onClick={onBackgroundReview}>
                    Review this asset
                  </button>
                </div>
                {item.transformation_lineage && (
                  <div>
                    <strong>Transformation lineage</strong>
                    <span>
                      Source: {item.transformation_lineage.source_asset_id || 'Not recorded'} ·{' '}
                      {item.transformation_lineage.source_sha256 || 'source hash not recorded'}
                    </span>
                    <span>
                      Derived render: {item.transformation_lineage.derived_render_sha256 || 'Not recorded'}
                    </span>
                    <span>
                      Modification permissions:{' '}
                      {item.transformation_lineage.modification_permission_status || 'Not established'}
                    </span>
                    <span>
                      Treatment basis:{' '}
                      {String(item.transformation_lineage.treatment?.selection_basis || 'Not recorded')}
                    </span>
                  </div>
                )}
                <div>
                  <strong>Assessment and selection</strong>
                  <span>Selection: {item.selection_status || 'Not recorded'}</span>
                  <span>Production eligible: {item.production_eligible ? 'Yes' : 'No'}</span>
                  <span>Quality evidence: {assessment.summary}</span>
                  {assessment.details.map((line) => (
                    <span key={line}>{line}</span>
                  ))}
                  {item.originality && (
                    <span>
                      Originality evidence: {String(item.originality.decision || 'not assessed')};{' '}
                      {String(item.originality.comparison_count ?? 0)} local comparisons,{' '}
                      {String(item.originality.signal_count ?? 0)} similarity signals. This heuristic
                      does not prove global uniqueness.
                    </span>
                  )}
                  <span>Warnings: {item.warnings.length ? item.warnings.join(' · ') : 'None recorded'}</span>
                  <span>Publication: no publication confirmation recorded</span>
                  <span>Music is recommendation metadata only; no audio is embedded.</span>
                </div>
              </div>
            </section>
          </div>,
          document.body,
        )}
    </article>
  )
}
