import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertCircle, ArrowUp, Check, Play, X } from 'lucide-react'
import { getProviderBudget, getState, markDownloaded, regenerateComponent, regenerateMusic, resumeRun, reviewBackground, startRun, submitFeedback, submitReview, withdrawFeedback } from './api'
import HeroSection from './HeroSection'
import PreviousReelsSection from './PreviousReelsSection'
import ReelsSection from './ReelsSection'
import type { Package, ProviderBudget, State } from './types'

const CATEGORIES = ['humor', 'friendship', 'life', 'nostalgia', 'motivation', 'heartbreak', 'romance', 'POV', 'shayari']
const FORMATS = ['one_liner', 'short_expression', 'multiline', 'POV', 'shayari', 'dialogue', 'observation', 'question']
const TONES = ['warm', 'playful', 'reflective', 'romantic', 'melancholic', 'nostalgic', 'wistful', 'hopeful', 'bold', 'witty', 'tender', 'bittersweet', 'determined', 'calm']
const MODES = ['static_photo', 'animated_photo', 'moving_footage']

export default function App() {
  const [data, setData] = useState<State | null>(null)
  const [budget, setBudget] = useState<ProviderBudget | undefined>()
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [loading, setLoading] = useState(true)
  const [mode, setMode] = useState<'automatic' | 'custom'>('automatic')
  const [quantity, setQuantity] = useState(2)
  const [preferences, setPreferences] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [rejecting, setRejecting] = useState('')
  const [reason, setReason] = useState('')
  const [rejectReasonCode, setRejectReasonCode] = useState('')
  const [rejectRatings, setRejectRatings] = useState<Record<string, string>>({})
  const [dateFilter, setDateFilter] = useState('all')
  const [expanded, setExpanded] = useState<string | null>(null)
  const [menu, setMenu] = useState<string | null>(null)
  const [backgroundReview, setBackgroundReview] = useState<Package | null>(null)
  const [rightsConfirmed, setRightsConfirmed] = useState(false)
  const [regenBusy, setRegenBusy] = useState(false)
  const [regenTarget, setRegenTarget] = useState<{ candidateId: string; label: string } | null>(null)
  const [typoItem, setTypoItem] = useState<Package | null>(null)
  const [typoFont, setTypoFont] = useState('auto')
  const [typoSize, setTypoSize] = useState('auto')
  const [typoAlign, setTypoAlign] = useState('auto')
  const [typoAnchor, setTypoAnchor] = useState('auto')
  const [bootSplash, setBootSplash] = useState(true)
  const [bootSplashExit, setBootSplashExit] = useState(false)
  const [downloadedRevs, setDownloadedRevs] = useState<string[]>(() => {
    try {
      const raw = window.localStorage.getItem('rs_downloaded_revs')
      const parsed: unknown = raw ? JSON.parse(raw) : []
      return Array.isArray(parsed) ? parsed.filter((v): v is string => typeof v === 'string') : []
    } catch {
      return []
    }
  })
  const downloadedSet = useMemo(() => new Set(downloadedRevs), [downloadedRevs])
  const cooldownActive = Number(budget?.cooldown_seconds_remaining || 0) > 0

  const refresh = useCallback(async () => {
    try {
      const next = await getState(100)
      setData(next)
      setBudget(next.provider_budget)
      if (Array.isArray(next.downloaded_revisions)) {
        const serverRevs = next.downloaded_revisions
        const serverSet = new Set(serverRevs)
        let localOnly: string[] = []
        try {
          const raw = window.localStorage.getItem('rs_downloaded_revs')
          const parsed: unknown = raw ? JSON.parse(raw) : []
          if (Array.isArray(parsed)) {
            localOnly = parsed.filter((v): v is string => typeof v === 'string' && !serverSet.has(v))
          }
        } catch {
          localOnly = []
        }
        if (localOnly.length > 0) {
          const merged = [...new Set([...serverRevs, ...localOnly])]
          setDownloadedRevs(merged)
          void markDownloaded({ keys: localOnly }).catch(() => undefined)
        } else {
          setDownloadedRevs(serverRevs)
          try {
            window.localStorage.setItem('rs_downloaded_revs', JSON.stringify(serverRevs))
          } catch {
            // Ignore storage quota errors
          }
        }
      }
      if (next.preferences) {
        const saved = next.preferences
        setQuantity(Number(saved.quantity || 2))
        setMode(saved.mode === 'custom' ? 'custom' : 'automatic')
        setPreferences(Object.fromEntries(Object.entries(saved).filter(([key, value]) => key !== 'quantity' && key !== 'mode' && typeof value === 'string')) as Record<string, string>)
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not connect to the local ReelStudio service.')
    } finally { setLoading(false) }
  }, [])

  useEffect(() => { void refresh() }, [refresh])
  useEffect(() => {
    if (loading) return
    const fade = window.setTimeout(() => setBootSplashExit(true), 240)
    const remove = window.setTimeout(() => setBootSplash(false), 680)
    return () => {
      window.clearTimeout(fade)
      window.clearTimeout(remove)
    }
  }, [loading])
  const appEntered = !loading && bootSplashExit
  useEffect(() => {
    if (loading) return
    const timer = window.setInterval(() => {
      if (data?.active_session_id) void refresh()
      else void getProviderBudget().then(setBudget).catch(() => undefined)
    }, data?.active_session_id ? 1500 : cooldownActive ? 1000 : 30000)
    return () => window.clearInterval(timer)
  }, [cooldownActive, data?.active_session_id, loading, refresh])
  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(''), 4200)
    return () => window.clearTimeout(timer)
  }, [notice])
  useEffect(() => {
    if (!error) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setError('')
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [error])

  const sessions = data?.sessions || []
  const latest = sessions[0]
  const active = sessions.find((session) => session.session_id === data?.active_session_id)
  const resumable =
    latest && (latest.status === 'interrupted' || latest.status === 'failed') ? latest : undefined
  const progressSession = active || resumable
  void progressSession
  const sessionPackages = latest?.packages || []
  const sessionLatestRevisions = useMemo(() => {
    const latestByCandidate = new Map<string, Package>()
    for (const item of sessionPackages) latestByCandidate.set(item.candidate_id, item)
    return [...latestByCandidate.values()]
  }, [sessionPackages])
  const todayPackages = useMemo(
    () =>
      sessionLatestRevisions.filter((item) => {
        const decision = item.review?.revision_id === item.revision_id ? item.review.decision : undefined
        if (decision === 'rejected') return false
        if (decision === 'approved' && downloadedSet.has(`${item.candidate_id}:${item.revision_id}`)) return false
        return true
      }),
    [downloadedSet, sessionLatestRevisions],
  )
  const pendingReviewCount = useMemo(() => todayPackages.filter(
    (item) => !(item.review?.revision_id === item.revision_id && (item.review.decision === 'approved' || item.review.decision === 'rejected')),
  ).length, [todayPackages])
  const history = useMemo(() => (data?.packages || []).filter((item) => {
    if (!(item.review?.revision_id === item.revision_id && item.review.decision === 'approved')) return false
    if (latest && item.session_id === latest.session_id) {
      if (!sessionLatestRevisions.some((rev) => rev.candidate_id === item.candidate_id && rev.revision_id === item.revision_id)) {
        return false
      }
      if (!downloadedSet.has(`${item.candidate_id}:${item.revision_id}`)) return false
    }
    if (dateFilter !== 'all') {
      const when = item.created_at ? Date.parse(item.created_at) : Number.NaN
      const cutoff = Date.now() - 30 * 24 * 60 * 60 * 1000
      if (dateFilter === 'recent' && (!Number.isFinite(when) || when < cutoff)) return false
      if (dateFilter === 'older' && Number.isFinite(when) && when >= cutoff) return false
    }
    return true
  }), [data?.packages, dateFilter, downloadedSet, latest, sessionLatestRevisions])

  async function generate() {
    if (busy || active || cooldownActive || pendingReviewCount > 0 || !data?.ready) return
    setBusy(true)
    try {
      const requestId = crypto.randomUUID().replaceAll('-', '')
      const started = await startRun({ request_id: requestId, quantity, offline_evaluation: false, preferences: mode === 'custom' ? preferences : {} })
      setNotice(started.duplicate ? 'This request already has a saved session.' : 'Fresh generation started. Progress is read from the new session.')
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Run could not start.') }
    finally { setBusy(false) }
  }

  async function review(item: Package, decision: 'approved' | 'rejected', text = '') {
    try {
      await submitReview({ candidate_id: item.candidate_id, revision_id: item.revision_id, decision, reason: text })
      setNotice(
        decision === 'approved'
          ? 'Approved — click Download to save the MP4 and move it to Previous reels.'
          : 'Rejected and removed from Today’s reels. Video file deleted from disk; memory kept.',
      )
      setRejecting('')
      setReason('')
      setRejectReasonCode('')
      setRejectRatings({})
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Review was not saved.') }
  }

  function handleDownload(item: Package) {
    const decision = item.review?.revision_id === item.revision_id ? item.review.decision : undefined
    if (decision !== 'approved') return
    const revKey = `${item.candidate_id}:${item.revision_id}`
    if (!downloadedSet.has(revKey)) {
      const next = [...downloadedRevs, revKey]
      try {
        window.localStorage.setItem('rs_downloaded_revs', JSON.stringify(next))
      } catch {
        // Ignore storage quota errors
      }
      void markDownloaded({ candidate_id: item.candidate_id, revision_id: item.revision_id }).catch(
        () => undefined,
      )
      // Defer state removal briefly so the browser finishes initiating the attachment download.
      window.setTimeout(() => setDownloadedRevs(next), 80)
    }
    setNotice('Downloading reel — moved to Previous reels.')
  }

  async function saveDetailedFeedback(item: Package, payload: Record<string, unknown>) {
    try {
      await submitFeedback({ candidate_id: item.candidate_id, revision_id: item.revision_id, ...payload })
      setNotice('Your private feedback was saved locally. Rights and production eligibility are unchanged.')
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Feedback was not saved.') }
  }

  async function withdrawItemFeedback(item: Package) {
    if (!window.confirm('Remove this revision’s feedback from preference learning? Its local history will be preserved.')) return
    try {
      await withdrawFeedback(item.candidate_id, item.revision_id)
      setNotice('This revision’s feedback no longer affects learned preferences; its history remains saved.')
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Feedback could not be withdrawn.') }
  }

  async function copySong(option: Package['music'][number]): Promise<boolean> {
    const line = [option.track_title, option.artist_name].filter(Boolean).join(' — ')
    if (!line) { setNotice('No named song is saved for this package.'); return false }
    try { await navigator.clipboard.writeText(line); setNotice('Song and artist copied for manual Instagram search.'); return true }
    catch { setNotice(line); return false }
  }

  async function copyText(text: string): Promise<boolean> {
    if (!text) return false
    try { await navigator.clipboard.writeText(text); setNotice('Reel text copied.'); return true }
    catch { setNotice('Could not copy automatically — please copy manually.'); return false }
  }

  async function musicAgain(item: Package) {
    if (regenBusy) return
    setMenu(null)
    setRegenBusy(true)
    setRegenTarget({ candidateId: item.candidate_id, label: 'Finding fresh music…' })
    setError('')
    try {
      await regenerateMusic(item.candidate_id, item.revision_id)
      setNotice('A local music-only revision was saved. The silent MP4 was reused; music is not embedded.')
      await refresh()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Music recommendation could not be revised.')
    } finally {
      setRegenBusy(false)
      setRegenTarget(null)
    }
  }

  async function decideBackground(status: 'accepted' | 'rejected') {
    if (!backgroundReview) return
    try {
      await reviewBackground(backgroundReview.candidate_id, backgroundReview.revision_id, status, rightsConfirmed)
      setNotice(status === 'accepted' ? 'Asset review saved. Existing evaluation package remains blocked from production.' : 'Asset rejection saved in the local background library.')
      setBackgroundReview(null)
      setRightsConfirmed(false)
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Background review was not saved.') }
  }

  async function runRegeneration(
    component: 'background' | 'transformation' | 'typography' | 'content',
    item: Package,
    options: Record<string, unknown> = {},
  ) {
    if (regenBusy) return
    setMenu(null)
    if (component === 'typography' && Object.keys(options).length === 0) {
      setTypoItem(item)
      setTypoFont('auto')
      setTypoSize('auto')
      setTypoAlign('auto')
      setTypoAnchor('auto')
      return
    }
    setRegenBusy(true)
    setError('')
    const shortLabels: Record<string, string> = {
      background: 'Finding a new background…',
      transformation: 'Applying a new look…',
      typography: 'Updating typography…',
      content: 'Writing a fresh line…',
    }
    const labels: Record<string, string> = {
      background: 'Discovering a fresh background and re-rendering…',
      transformation: 'Applying a new creative transformation and re-rendering…',
      typography: 'Updating typography and re-rendering…',
      content: 'Writing a fresh line and re-rendering…',
    }
    setRegenTarget({ candidateId: item.candidate_id, label: shortLabels[component] })
    setNotice(labels[component])
    try {
      await regenerateComponent(component, item.candidate_id, item.revision_id, options)
      setTypoItem(null)
      setNotice(`Saved a new ${component} revision for this reel. Please review and approve or reject it.`)
      await refresh()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : `Could not regenerate ${component}.`)
    } finally {
      setRegenBusy(false)
      setRegenTarget(null)
    }
  }

  return <>
    {bootSplash && <div className={`reloading-screen${bootSplashExit ? ' is-leaving' : ''}`} role="status" aria-live="polite">
      <div className="reload-lockup"><span className="brand-mark"><Play size={21} fill="currentColor" /></span><span>ReelStudio</span></div>
      <span className="reload-caption">Your studio is waking up</span>
      <span className="reload-progress" aria-hidden="true"><i /></span>
    </div>}
    <div className={`rs-app-shell${appEntered ? ' is-entered' : ''}`}>
    <HeroSection
      mode={mode}
      onModeChange={setMode}
      quantity={quantity}
      onQuantityChange={setQuantity}
      minQuantity={1}
      maxQuantity={2}
      preferences={preferences}
      onPreferenceChange={(key, value) => setPreferences((prior) => ({ ...prior, [key]: value }))}
      categories={CATEGORIES}
      formats={FORMATS}
      tones={TONES}
      backgroundModes={MODES}
      loading={loading}
      engineReady={Boolean(data?.ready)}
      busy={busy}
      active={Boolean(active)}
      cooldownActive={cooldownActive}
      cooldownLabel={formatCooldown(Math.ceil(Number(budget?.cooldown_seconds_remaining || 0)))}
      pendingReviewCount={pendingReviewCount}
      onGenerate={() => void generate()}
      entered={appEntered}
    />
    <ReelsSection
      loading={loading}
      starting={busy}
      latest={latest}
      active={active}
      resumable={resumable}
      todayPackages={todayPackages}
      reviewedAll={sessionLatestRevisions.length > 0}
      budget={budget}
      cooldownLabel={formatCooldown(Math.ceil(Number(budget?.cooldown_seconds_remaining || 0)))}
      cooldownSeconds={Math.max(0, Math.ceil(Number(budget?.cooldown_seconds_remaining || 0)))}
      onResume={(session) => {
        void resumeRun(session.session_id, session.generation_mode !== 'saved_candidate_evaluation')
          .then(refresh)
          .catch((cause) => setError(cause instanceof Error ? cause.message : 'Resume failed.'))
      }}
      onReview={review}
      onDetailedFeedback={saveDetailedFeedback}
      onWithdrawFeedback={withdrawItemFeedback}
      onReject={(item) => { setRejecting(item.candidate_id); setReason('') }}
      onDownload={handleDownload}
      onCopy={copySong}
      onMusic={(item) => void musicAgain(item)}
      menu={menu}
      setMenu={setMenu}
      onRegenerate={(component, item) => void runRegeneration(component, item)}
      regenTarget={regenTarget}
      expanded={expanded}
      onExpand={(cid) => setExpanded(expanded === cid ? null : cid)}
      onBackgroundReview={(item) => { setBackgroundReview(item); setRightsConfirmed(false) }}
    />
    <PreviousReelsSection
      items={history}
      dateFilter={dateFilter}
      onDateFilterChange={setDateFilter}
      onCopyMusic={copySong}
      onCopyText={copyText}
    />
    <footer className="rs-footer">
      <div className="rs-footer-ornament" aria-hidden="true">
        <span className="rs-footer-line" />
        <span className="rs-footer-diamond" />
        <span className="rs-footer-line" />
      </div>
      <div className="rs-footer-inner">
        <div className="rs-footer-brand">
          <span className="rs-footer-mark" aria-hidden="true">
            <Play size={13} fill="currentColor" strokeWidth={0} />
          </span>
          <span className="rs-footer-wordmark">
            <span className="rs-footer-word-main">Reel</span>
            <span className="rs-footer-word-accent">Studio</span>
          </span>
        </div>

        <p className="rs-footer-copy">
          Original stories crafted for your feed — always fresh, always yours.
          {history.length > 0 && (
            <span className="rs-footer-count">
              {' '}· {history.length} saved {history.length === 1 ? 'reel' : 'reels'}
            </span>
          )}
        </p>

        <button
          type="button"
          className="rs-footer-top-btn"
          onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
        >
          <span>Back to top</span>
          <ArrowUp size={14} strokeWidth={2.3} aria-hidden="true" />
        </button>
      </div>
    </footer>
    </div>

    <main className="page-shell page-shell--modals">
      {notice && (
        <div className="rs-toast-stack" role="status" aria-live="polite">
          <div className="rs-toast-pill">
            <Check size={16} strokeWidth={2.5} aria-hidden="true" />
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice('')} aria-label="Dismiss notice">
              <X size={15} />
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="rs-alert-backdrop" role="presentation">
          <button
            type="button"
            className="rs-alert-scrim"
            aria-label="Dismiss warning"
            onClick={() => setError('')}
          />
          <section className="rs-alert-dialog" role="alertdialog" aria-modal="true" aria-labelledby="rs-alert-title">
            <button type="button" className="rs-alert-close" onClick={() => setError('')} aria-label="Close warning">
              <X size={18} />
            </button>
            <div className="rs-alert-icon" aria-hidden="true">
              <AlertCircle size={24} strokeWidth={2.2} />
            </div>
            <h3 id="rs-alert-title">Action needed</h3>
            <p className="rs-alert-message">{error}</p>
            <div className="rs-alert-actions">
              <button type="button" className="rs-alert-btn" onClick={() => setError('')}>
                Got it
              </button>
            </div>
          </section>
        </div>
      )}

      {rejecting && <div className="modal-backdrop" role="presentation"><section className="modal-card reject-modal" role="dialog" aria-modal="true" aria-labelledby="reject-title"><button type="button" className="modal-close" onClick={() => { setRejecting(''); setRejectReasonCode(''); setRejectRatings({}) }} aria-label="Close"><X /></button><p className="eyebrow">Reject &amp; detailed feedback</p><h3 id="reject-title">Why are you rejecting this reel?</h3><p>Rate any spec (Skip leaves it unchanged; 1 = needs a lot of work, 5 = great). Safe aggregate note cues stay private on this device; raw notes are never sent to Gemini.</p><div className="feedback-fields">{[['content', 'Content'], ['naturalness', 'Naturalness'], ['originality', 'Originality'], ['background_fit', 'Background fit'], ['typography', 'Typography'], ['emotional_fit', 'Emotional fit'], ['music', 'Music'], ['publishability', 'Willingness to publish']].map(([key, label]) => <label key={key}>{label}<select value={rejectRatings[key] || ''} onChange={(event) => setRejectRatings({ ...rejectRatings, [key]: event.target.value })}><option value="">Skip</option>{[1, 2, 3, 4, 5].map((value) => <option key={value} value={value}>{value}</option>)}</select></label>)}</div><label>Main reason<select value={rejectReasonCode} onChange={(e) => setRejectReasonCode(e.target.value)}><option value="">Select reason (optional)</option><option value="generic_content">Generic content</option><option value="unnatural_writing">Unnatural writing</option><option value="repeated_concept">Repeated concept</option><option value="unsuitable_background">Unsuitable background</option><option value="poor_visual_treatment">Poor visual treatment</option><option value="typography_problem">Typography problem</option><option value="unsuitable_song">Unsuitable song</option><option value="other">Other</option></select></label><label>Notes (optional)<textarea value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} placeholder="What should change?" /></label><div className="modal-actions"><button type="button" className="secondary-button" onClick={() => { setRejecting(''); setRejectReasonCode(''); setRejectRatings({}) }}>Keep reviewing</button><button type="button" className="danger-button" onClick={async () => { const item = todayPackages.find((x) => x.candidate_id === rejecting); if (!item) return; const cleanRatings = Object.fromEntries(Object.entries(rejectRatings).filter(([, value]) => value).map(([key, value]) => [key, Number(value)])); await review(item, 'rejected', rejectReasonCode || reason); if (Object.keys(cleanRatings).length || reason.trim() || rejectReasonCode) { try { await submitFeedback({ candidate_id: item.candidate_id, revision_id: item.revision_id, ratings: cleanRatings, favorite: false, notes: reason, decision: 'rejected', reason_codes: rejectReasonCode ? [rejectReasonCode] : [] }) } catch { /* review already saved */ } } }}>Submit rejection</button></div></section></div>}
      {typoItem && <div className="modal-backdrop" role="presentation"><section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="typo-title"><button type="button" className="modal-close" onClick={() => setTypoItem(null)} aria-label="Close"><X /></button><p className="eyebrow">Typography regeneration</p><h3 id="typo-title">Adjust font, size &amp; placement</h3><div className="settings-grid"><label>Font<select value={typoFont} onChange={(e) => setTypoFont(e.target.value)}><option value="auto">Auto (next font)</option><option value="Cormorant Garamond">Cormorant Garamond</option><option value="Inter">Inter</option><option value="Caveat">Caveat</option></select></label><label>Size (px)<select value={typoSize} onChange={(e) => setTypoSize(e.target.value)}><option value="auto">Keep current</option>{[48, 54, 60, 66, 72, 78, 84, 92, 100].map((s) => <option key={s} value={s}>{s} px</option>)}</select></label><label>Alignment<select value={typoAlign} onChange={(e) => setTypoAlign(e.target.value)}><option value="auto">Keep current</option><option value="center">Center</option><option value="left">Left</option><option value="right">Right</option></select></label><label>Placement<select value={typoAnchor} onChange={(e) => setTypoAnchor(e.target.value)}><option value="auto">Keep current</option><option value="top">Top</option><option value="middle">Middle</option><option value="bottom">Bottom</option></select></label></div><div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setTypoItem(null)}>Cancel</button><button type="button" className="primary-button" disabled={regenBusy} onClick={() => void runRegeneration('typography', typoItem, { font_family: typoFont, target_size_px: typoSize, alignment: typoAlign, preferred_anchor: typoAnchor })}>{regenBusy ? 'Rendering…' : 'Apply & re-render'}</button></div></section></div>}
      {backgroundReview && <div className="modal-backdrop" role="presentation"><section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="background-title"><button type="button" className="modal-close" onClick={() => setBackgroundReview(null)} aria-label="Close"><X /></button><p className="eyebrow">Asset-level review</p><h3 id="background-title">Background provenance</h3><p>This decision records review for this source asset in the local library. Visual approval alone is not rights clearance, and it cannot convert an existing evaluation package into a production output.</p><div className="provenance-box"><strong>{backgroundReview.background.asset_id || 'Asset identity unavailable'}</strong><span>Provider: {backgroundReview.background.provider || 'Not recorded'}</span><span>Creator: {backgroundReview.background.creator || 'Not recorded'}</span><span>License: {backgroundReview.background.license || 'Not recorded'}</span>{backgroundReview.background.source_url && <a href={backgroundReview.background.source_url} target="_blank" rel="noreferrer">Open source listing ↗</a>}{backgroundReview.background.license_url && <a href={backgroundReview.background.license_url} target="_blank" rel="noreferrer">Review license terms ↗</a>}</div><label className="rights-check"><input type="checkbox" checked={rightsConfirmed} onChange={(e) => setRightsConfirmed(e.target.checked)} /><span>I reviewed the listed license and applicable third-party rights, and authorize this asset for potential production use where the backend eligibility checks pass.</span></label><div className="modal-actions"><button type="button" className="secondary-button" onClick={() => void decideBackground('rejected')}>Reject asset</button><button type="button" className="primary-button" disabled={!rightsConfirmed} onClick={() => void decideBackground('accepted')}>Accept reviewed asset</button></div></section></div>}
    </main>
  </>
}

function formatCooldown(seconds: number) {
  const minutes = Math.floor(seconds / 60)
  const remainder = seconds % 60
  return minutes ? `${minutes}m ${remainder}s` : `${remainder}s`
}
