import { useCallback, useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  ArrowDownToLine, ArrowRight, Check, ChevronDown, CircleHelp, Clock3, Copy, Film,
  Heart, LoaderCircle, Music2, Play, Settings2, Sparkles, X,
} from 'lucide-react'
import { getProviderBudget, getSchedule, getState, importFeedback, recoverSchedule, regenerateComponent, regenerateMusic, resetFeedbackLearning, resumeRun, reviewBackground, runScheduleNow, savePreferences, saveSchedule as persistSchedule, startRun, submitFeedback, submitReview, withdrawFeedback } from './api'
import type { Package, ProviderBudget, ScheduleConfig, ScheduleView, Session, State } from './types'

const STAGES = [
  ['preflight', 'Preparing the run'], ['knowledge_research', 'Creative knowledge'], ['generation', 'Content generation'],
  ['validation_originality', 'Candidate validation'], ['brief_background_music', 'Direction and music'],
  ['shortlist', 'Candidate ranking'], ['render_assess', 'Rendering and quality checks'],
  ['rank_select', 'Final selection'], ['package', 'Preparing Reel packages'], ['report', 'Saving session report'],
]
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
  const [settings, setSettings] = useState(false)
  const [scheduleConfig, setScheduleConfig] = useState<ScheduleConfig>({ enabled: false, daily_time: null, timezone: 'Asia/Kolkata', quantity: 2, mode: 'evaluation', saved_candidate_test: false, preferences: {}, missed_policy: 'recover_latest', retry_limit: 2, retry_cooldown_minutes: 15 })
  const [scheduleView, setScheduleView] = useState<ScheduleView | null>(null)
  const [scheduleBusy, setScheduleBusy] = useState(false)
  const [scheduleRequestId, setScheduleRequestId] = useState<string | null>(null)
  const [mode, setMode] = useState<'automatic' | 'custom'>('automatic')
  const [quantity, setQuantity] = useState(2)
  const [preferences, setPreferences] = useState<Record<string, string>>({})
  const [personalizationEnabled, setPersonalizationEnabled] = useState(true)
  const [offlineEvaluation, setOfflineEvaluation] = useState(false)
  const [busy, setBusy] = useState(false)
  const [rejecting, setRejecting] = useState('')
  const [reason, setReason] = useState('')
  const [rejectReasonCode, setRejectReasonCode] = useState('')
  const [rejectRatings, setRejectRatings] = useState<Record<string, string>>({})
  const [filter, setFilter] = useState('all')
  const [dateFilter, setDateFilter] = useState('all')
  const [historyLimit, setHistoryLimit] = useState(20)
  const [expanded, setExpanded] = useState<string | null>(null)
  const [menu, setMenu] = useState<string | null>(null)
  const [backgroundReview, setBackgroundReview] = useState<Package | null>(null)
  const [rightsConfirmed, setRightsConfirmed] = useState(false)
  const [regenBusy, setRegenBusy] = useState(false)
  const [typoItem, setTypoItem] = useState<Package | null>(null)
  const [typoFont, setTypoFont] = useState('auto')
  const [typoSize, setTypoSize] = useState('auto')
  const [typoAlign, setTypoAlign] = useState('auto')
  const [typoAnchor, setTypoAnchor] = useState('auto')
  const [bootSplash, setBootSplash] = useState(true)
  const [bootSplashExit, setBootSplashExit] = useState(false)
  const cooldownActive = Number(budget?.cooldown_seconds_remaining || 0) > 0

  const refresh = useCallback(async () => {
    try {
      const next = await getState(historyLimit)
      setData(next)
      setBudget(next.provider_budget)
      setError('')
      if (next.preferences) {
        const saved = next.preferences
        setQuantity(Number(saved.quantity || 2))
        setMode(saved.mode === 'custom' ? 'custom' : 'automatic')
        setPreferences(Object.fromEntries(Object.entries(saved).filter(([key, value]) => key !== 'quantity' && key !== 'mode' && typeof value === 'string')) as Record<string, string>)
        setPersonalizationEnabled(saved.personalization_enabled !== false)
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not connect to the local ReelStudio service.')
    } finally { setLoading(false) }
  }, [historyLimit])

  useEffect(() => { void refresh() }, [refresh])
  useEffect(() => {
    if (loading) return
    const fade = window.setTimeout(() => setBootSplashExit(true), 760)
    const remove = window.setTimeout(() => setBootSplash(false), 1180)
    return () => {
      window.clearTimeout(fade)
      window.clearTimeout(remove)
    }
  }, [loading])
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
    if (!scheduleBusy || !scheduleRequestId) return
    const timer = window.setInterval(() => {
      void getSchedule().then((value) => {
        setScheduleView(value)
        const execution = value.executions.find((item) => item.occurrence_key === `manual:${scheduleRequestId}`)
        if (execution && execution.state !== 'running') {
          setScheduleBusy(false)
          setScheduleRequestId(null)
        }
      }).catch(() => undefined)
    }, 2500)
    return () => window.clearInterval(timer)
  }, [scheduleBusy, scheduleRequestId])

  const sessions = data?.sessions || []
  const latest = sessions[0]
  const active = sessions.find((session) => session.session_id === data?.active_session_id)
  const resumable =
    latest && (latest.status === 'interrupted' || latest.status === 'failed') ? latest : undefined
  const progressSession = active || resumable
  const sessionPackages = latest?.packages || []
  const todayPackages = useMemo(() => {
    const latestByCandidate = new Map<string, Package>()
    for (const item of sessionPackages) latestByCandidate.set(item.candidate_id, item)
    return [...latestByCandidate.values()]
  }, [sessionPackages])
  const pendingReviewCount = useMemo(() => todayPackages.filter(
    (item) => !(item.review?.revision_id === item.revision_id && (item.review.decision === 'approved' || item.review.decision === 'rejected')),
  ).length, [todayPackages])
  const history = useMemo(() => (data?.packages || []).filter((item) => {
    if (todayPackages.some((today) => today.candidate_id === item.candidate_id && today.revision_id === item.revision_id)) return false
    if (filter === 'evaluation' && item.mode !== 'evaluation') return false
    if (filter === 'approved' && !(item.review?.revision_id === item.revision_id && item.review.decision === 'approved')) return false
    if (filter === 'rejected' && !(item.review?.revision_id === item.revision_id && item.review.decision === 'rejected')) return false
    if (dateFilter !== 'all') {
      const when = item.created_at ? Date.parse(item.created_at) : Number.NaN
      const cutoff = Date.now() - 30 * 24 * 60 * 60 * 1000
      if (dateFilter === 'recent' && (!Number.isFinite(when) || when < cutoff)) return false
      if (dateFilter === 'older' && Number.isFinite(when) && when >= cutoff) return false
    }
    return true
  }), [data?.packages, dateFilter, filter, todayPackages])

  async function generate() {
    if (busy || active || cooldownActive || pendingReviewCount > 0 || !data?.ready) return
    setBusy(true)
    try {
      const requestId = crypto.randomUUID().replaceAll('-', '')
      const started = await startRun({ request_id: requestId, quantity, offline_evaluation: offlineEvaluation, preferences: mode === 'custom' ? preferences : {} })
      setNotice(started.duplicate ? 'This request already has a saved session.' : offlineEvaluation ? 'Offline evaluation started with saved candidates.' : 'Fresh generation started. Progress is read from the new session.')
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Run could not start.') }
    finally { setBusy(false) }
  }

  async function review(item: Package, decision: 'approved' | 'rejected', text = '') {
    try {
      await submitReview({ candidate_id: item.candidate_id, revision_id: item.revision_id, decision, reason: text })
      setNotice(decision === 'approved' ? 'Approved and kept within the 5,000 MB rolling storage cap. Ranking is unchanged (use detailed feedback 1–5 to guide ranking).' : 'Rejected — video file deleted from disk. Detailed feedback and memory are kept.')
      setRejecting('')
      setReason('')
      setRejectReasonCode('')
      setRejectRatings({})
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Review was not saved.') }
  }

  async function saveSettings() {
    try {
      const saved = await savePreferences({ quantity, mode, ...preferences, personalization_enabled: personalizationEnabled })
      setData((prior) => prior ? { ...prior, preferences: saved.preferences } : prior)
      setSettings(false)
      setNotice('Your supported local defaults were saved.')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Settings were not saved.') }
  }

  async function saveDetailedFeedback(item: Package, payload: Record<string, unknown>) {
    try {
      await submitFeedback({ candidate_id: item.candidate_id, revision_id: item.revision_id, ...payload })
      setNotice('Your private feedback was saved locally. Rights and production eligibility are unchanged.')
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Feedback was not saved.') }
  }

  async function importRatings(file: File | undefined) {
    if (!file) return
    try {
      const payload: unknown = JSON.parse(await file.text())
      const result = await importFeedback(payload)
      setNotice(`Imported ${result.imported} rating${result.imported === 1 ? '' : 's'}; ${result.duplicates} duplicate${result.duplicates === 1 ? '' : 's'} skipped.`)
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Rating file could not be imported.') }
  }

  async function resetLearning() {
    if (!window.confirm('Reset learned preference memory? Saved feedback history will remain, but it will no longer influence future runs.')) return
    try {
      await resetFeedbackLearning()
      setNotice('Learned preference memory was reset. Your feedback history remains saved locally.')
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Preference memory could not be reset.') }
  }

  async function withdrawItemFeedback(item: Package) {
    if (!window.confirm('Remove this revision’s feedback from preference learning? Its local history will be preserved.')) return
    try {
      await withdrawFeedback(item.candidate_id, item.revision_id)
      setNotice('This revision’s feedback no longer affects learned preferences; its history remains saved.')
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Feedback could not be withdrawn.') }
  }

  async function openSettings() {
    setSettings(true)
    try {
      const value = await getSchedule()
      setScheduleView(value)
      setScheduleConfig(value.config)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Schedule status is unavailable.')
    }
  }

  async function saveAutomation() {
    if (scheduleConfig.enabled && !window.confirm('Enable the Windows daily ReelStudio task? This registers a recurring local task. Fresh mode uses existing provider budgets; no task will be activated unless registration succeeds.')) return
    setScheduleBusy(true)
    try {
      const value = await persistSchedule({ ...scheduleConfig, activation_confirmed: scheduleConfig.enabled })
      setScheduleView(value)
      setScheduleConfig(value.config)
      setNotice(value.enabled && value.registered ? 'Daily generation is registered with Windows Task Scheduler.' : 'Automatic generation is disabled; saved settings are retained.')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Automation settings could not be saved.')
    } finally { setScheduleBusy(false) }
  }

  async function runAutomationNow() {
    if (!window.confirm('Run a fresh generation now? This uses the configured free-tier provider budget and will not reuse saved evaluation candidates.')) return
    const requestId = crypto.randomUUID()
    setScheduleRequestId(requestId)
    setScheduleBusy(true)
    try {
      await runScheduleNow(requestId)
      setNotice('Fresh generation started. Progress and result will appear in the saved execution history.')
      setScheduleView((prior) => prior ? { ...prior, state: 'running' } : prior)
      await refresh()
    } catch (cause) {
      setScheduleBusy(false)
      setScheduleRequestId(null)
      setError(cause instanceof Error ? cause.message : 'Fresh generation could not start.')
    }
  }

  async function retryAutomation() {
    if (!window.confirm('Resume the existing scheduled execution? Completed work is reused and provider budgets remain enforced.')) return
    setScheduleBusy(true)
    try {
      await recoverSchedule(scheduleView?.latest_execution?.execution_id)
        setScheduleView(await getSchedule())
      setNotice('Recovery started for the existing execution.')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Scheduled recovery could not start.')
      } finally {
        setScheduleBusy(false)
    }
  }

  async function copySong(option: Package['music'][number]) {
    const line = [option.track_title, option.artist_name].filter(Boolean).join(' — ')
    if (!line) { setNotice('No named song is saved for this package.'); return }
    try { await navigator.clipboard.writeText(line); setNotice('Song and artist copied for manual Instagram search.') }
    catch { setNotice(line) }
  }

  async function musicAgain(item: Package) {
    try {
      await regenerateMusic(item.candidate_id, item.revision_id)
      setNotice('A local music-only revision was saved. The silent MP4 was reused; music is not embedded.')
      setMenu(null)
      await refresh()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Music recommendation could not be revised.') }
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
    const labels: Record<string, string> = {
      background: 'Discovering a fresh background and re-rendering…',
      transformation: 'Applying a new creative transformation and re-rendering…',
      typography: 'Updating typography and re-rendering…',
      content: 'Writing a fresh line and re-rendering…',
    }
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
    }
  }

  return <>
    {bootSplash && <div className={`reloading-screen${bootSplashExit ? ' is-leaving' : ''}`} role="status" aria-live="polite">
      <div className="reload-lockup"><span className="brand-mark"><Play size={21} fill="currentColor" /></span><span>ReelStudio</span></div>
      <span className="reload-caption">Your studio is waking up</span>
      <span className="reload-progress" aria-hidden="true"><i /></span>
    </div>}
    <main className="page-shell">
    <header className="topbar">
      <a className="brand" href="#top" aria-label="ReelStudio home"><span className="brand-mark"><Play size={18} fill="currentColor" /></span><span>ReelStudio</span></a>
      <div className="top-actions">
        <span className={`readiness ${data?.ready ? 'is-ready' : 'is-down'}`}><i />{loading ? 'Connecting' : data?.ready ? 'Local engine ready' : 'Service unavailable'}</span>
        <span className="top-divider" />
        <button type="button" className="quiet-button" onClick={() => void openSettings()}><Settings2 size={18} /> Settings</button>
      </div>
    </header>

    <section className="intro" id="top">
      <div><p className="eyebrow">A little room for a good idea</p><h1>Your studio.</h1><p className="intro-note">{new Intl.DateTimeFormat(undefined, { dateStyle: 'full' }).format(new Date())}</p></div>
      <span className="intro-spark" aria-hidden="true"><Sparkles size={26} /></span>
    </section>

    <section className="control-panel" aria-label="Generation controls">
      <div className="mode-switch">
        {(['automatic', 'custom'] as const).map((item) => <button type="button" key={item} aria-pressed={mode === item} className={mode === item ? 'mode-option selected' : 'mode-option'} onClick={() => setMode(item)}><span className="radio-dot" />{item === 'automatic' ? 'Automatic' : 'Custom'}</button>)}
      </div>
      <span className="control-separator" />
      <label className="inline-label">Reels<select value={quantity} onChange={(event) => setQuantity(Number(event.target.value))}><option value={2}>2 reels</option><option value={1}>1 reel</option></select></label>
      <span className="control-separator preference-separator" />
      {mode === 'automatic' ? <button type="button" className="preference-link" onClick={() => setMode('custom')}>Preferences <span>{preferences.category || 'Automatic'}</span><ChevronDown size={15} /></button> : <div className="custom-prefs">
        <label><span>Language</span><select value={preferences.language || ''} onChange={(e) => setPreferences({ ...preferences, language: e.target.value })}><option value="">Automatic</option><option>English</option><option>Hindi</option><option>Hinglish</option></select></label>
        <label><span>Category</span><select value={preferences.category || ''} onChange={(e) => setPreferences({ ...preferences, category: e.target.value })}><option value="">Automatic</option>{CATEGORIES.map((x) => <option key={x}>{x}</option>)}</select></label>
        <label><span>Format</span><select value={preferences.format || ''} onChange={(e) => setPreferences({ ...preferences, format: e.target.value })}><option value="">Automatic</option>{FORMATS.map((x) => <option key={x}>{x}</option>)}</select></label>
        <label><span>Tone</span><select value={preferences.tone || ''} onChange={(e) => setPreferences({ ...preferences, tone: e.target.value })}><option value="">Automatic</option>{TONES.map((x) => <option key={x}>{x}</option>)}</select></label>
        <label><span>Background</span><select value={preferences.background_mode || ''} onChange={(e) => setPreferences({ ...preferences, background_mode: e.target.value })}><option value="">Automatic</option>{MODES.map((x) => <option key={x}>{x}</option>)}</select></label>
      </div>}
      <button type="button" className="primary-button generate-button" disabled={busy || Boolean(active) || cooldownActive || pendingReviewCount > 0 || !data?.ready} onClick={() => void generate()}>{busy || active ? <LoaderCircle className="spin" size={18} /> : <Play size={17} fill="currentColor" />}{active ? 'Generation in progress' : busy ? 'Starting…' : cooldownActive ? `Gemini cooling down · ${formatCooldown(Math.ceil(Number(budget?.cooldown_seconds_remaining || 0)))}` : pendingReviewCount > 0 ? `Review ${pendingReviewCount} pending reel${pendingReviewCount === 1 ? '' : 's'} first` : 'Generate reels'}</button>
    </section>
    <div className="run-options"><label className="live-toggle"><input type="checkbox" checked={offlineEvaluation} onChange={(e) => setOfflineEvaluation(e.target.checked)} /><span>Offline evaluation with saved candidates</span></label><span>Off by default · new runs generate fresh content within configured provider budgets</span><button type="button" className="text-button" onClick={() => void openSettings()}>Save defaults</button></div>

    {error && <div className="notice error-notice" role="alert"><CircleHelp size={18} />{error}<button type="button" onClick={() => setError('')} aria-label="Dismiss error"><X size={16} /></button></div>}
    {notice && <div className="notice success-notice" role="status"><Check size={17} />{notice}<button type="button" onClick={() => setNotice('')} aria-label="Dismiss notice"><X size={16} /></button></div>}

    {progressSession && <ProgressPanel session={progressSession} budget={budget} onResume={async () => { try { await resumeRun(progressSession.session_id, progressSession.generation_mode !== 'saved_candidate_evaluation'); await refresh() } catch (cause) { setError(cause instanceof Error ? cause.message : 'Resume failed.') } }} />}

    <section className="today-section">
      <div className="section-heading"><div><p className="eyebrow">Made here, waiting for you</p><h2>Today’s reels</h2></div><div className="heading-status"><span className="review-count">{todayPackages.length} {todayPackages.length === 1 ? 'reel' : 'reels'} in latest saved session</span><span className="heading-divider" /><span className="eval-tag"><CircleHelp size={15} /> Evaluation only until eligible</span></div></div>
      {todayPackages.length ? <div className="reel-grid">{todayPackages.slice(0, 2).map((item) => <ReelCard key={`${item.candidate_id}:${item.revision_id}`} item={item} onReview={review} onDetailedFeedback={saveDetailedFeedback} onWithdrawFeedback={withdrawItemFeedback} onReject={() => { setRejecting(item.candidate_id); setReason('') }} onCopy={copySong} onMusic={() => void musicAgain(item)} menu={menu} setMenu={setMenu} onBlocked={(component) => { if (component === 'background' || component === 'transformation' || component === 'typography' || component === 'content') void runRegeneration(component, item) }} expanded={expanded === item.candidate_id} onExpand={() => setExpanded(expanded === item.candidate_id ? null : item.candidate_id)} onBackgroundReview={() => { setBackgroundReview(item); setRightsConfirmed(false) }} />)}</div> : <EmptyState loading={loading} />}
      {latest && <RunSummary session={latest} />}
    </section>

    <section className="history-section">
      <div className="section-heading history-heading"><div><p className="eyebrow">Saved sessions, kept locally</p><h2>Previous reels</h2></div><div className="history-filters"><label className="filter-label">Status<select value={filter} onChange={(e) => setFilter(e.target.value)}><option value="all">All saved</option><option value="evaluation">Evaluation</option><option value="approved">Creatively approved</option><option value="rejected">Rejected</option></select></label><label className="filter-label">Date<select value={dateFilter} onChange={(e) => setDateFilter(e.target.value)}><option value="all">Any date</option><option value="recent">Last 30 days</option><option value="older">Older</option></select></label></div></div>
      {history.length ? <div className="history-grid">{history.map((item) => <HistoryCard key={`${item.candidate_id}:${item.revision_id}`} item={item} expanded={expanded === item.candidate_id} onOpen={() => setExpanded(expanded === item.candidate_id ? null : item.candidate_id)} onFeedback={saveDetailedFeedback} onWithdrawFeedback={withdrawItemFeedback} />)}</div> : <p className="history-empty">No earlier saved packages match this filter.</p>}
      {historyLimit < 100 && (data?.sessions.length || 0) >= historyLimit && <button type="button" className="secondary-button load-more" onClick={() => setHistoryLimit(100)}>Load more saved sessions</button>}
    </section>
    <footer className="page-footer"><span>ReelStudio runs on this device.</span><span>Daily automation is available in Studio settings.</span><span>Silent preview · recommended music is not embedded.</span></footer>

    {rejecting && <div className="modal-backdrop" role="presentation"><section className="modal-card reject-modal" role="dialog" aria-modal="true" aria-labelledby="reject-title"><button type="button" className="modal-close" onClick={() => { setRejecting(''); setRejectReasonCode(''); setRejectRatings({}) }} aria-label="Close"><X /></button><p className="eyebrow">Reject &amp; detailed feedback</p><h3 id="reject-title">Why are you rejecting this reel?</h3><p>Rate any spec (Skip leaves it unchanged; 1 = needs a lot of work, 5 = great). Safe aggregate note cues stay private on this device; raw notes are never sent to Gemini.</p><div className="feedback-fields">{[['content','Content'],['naturalness','Naturalness'],['originality','Originality'],['background_fit','Background fit'],['typography','Typography'],['emotional_fit','Emotional fit'],['music','Music'],['publishability','Willingness to publish']].map(([key,label]) => <label key={key}>{label}<select value={rejectRatings[key] || ''} onChange={(event) => setRejectRatings({ ...rejectRatings, [key]: event.target.value })}><option value="">Skip</option>{[1,2,3,4,5].map((value) => <option key={value} value={value}>{value}</option>)}</select></label>)}</div><label>Main reason<select value={rejectReasonCode} onChange={(e) => setRejectReasonCode(e.target.value)}><option value="">Select reason (optional)</option><option value="generic_content">Generic content</option><option value="unnatural_writing">Unnatural writing</option><option value="repeated_concept">Repeated concept</option><option value="unsuitable_background">Unsuitable background</option><option value="poor_visual_treatment">Poor visual treatment</option><option value="typography_problem">Typography problem</option><option value="unsuitable_song">Unsuitable song</option><option value="other">Other</option></select></label><label>Notes (optional)<textarea value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} placeholder="What should change?" /></label><div className="modal-actions"><button type="button" className="secondary-button" onClick={() => { setRejecting(''); setRejectReasonCode(''); setRejectRatings({}) }}>Keep reviewing</button><button type="button" className="danger-button" onClick={async () => { const item = todayPackages.find((x) => x.candidate_id === rejecting); if (!item) return; const cleanRatings = Object.fromEntries(Object.entries(rejectRatings).filter(([, value]) => value).map(([key, value]) => [key, Number(value)])); await review(item, 'rejected', rejectReasonCode || reason); if (Object.keys(cleanRatings).length || reason.trim() || rejectReasonCode) { try { await submitFeedback({ candidate_id: item.candidate_id, revision_id: item.revision_id, ratings: cleanRatings, favorite: false, notes: reason, decision: 'rejected', reason_codes: rejectReasonCode ? [rejectReasonCode] : [] }) } catch { /* review already saved */ } } }}>Submit rejection</button></div></section></div>}
    {settings && <div className="modal-backdrop" role="presentation"><section className="modal-card settings-modal" role="dialog" aria-modal="true" aria-labelledby="settings-title"><button type="button" className="modal-close" onClick={() => setSettings(false)} aria-label="Close"><X /></button><p className="eyebrow">Saved on this device</p><h3 id="settings-title">Studio settings</h3><p>Only connected options are shown. These defaults can be changed for an individual run above.</p><div className="settings-grid"><label>Default reels<select value={quantity} onChange={(e) => setQuantity(Number(e.target.value))}><option value={2}>2 reels</option><option value={1}>1 reel</option></select></label><label>Default mode<select value={mode} onChange={(e) => setMode(e.target.value as 'automatic' | 'custom')}><option value="automatic">Automatic</option><option value="custom">Custom</option></select></label><label>Preferred language<select value={preferences.language || ''} onChange={(e) => setPreferences({ ...preferences, language: e.target.value })}><option value="">Automatic</option><option>English</option><option>Hindi</option><option>Hinglish</option></select></label><label>Default category<select value={preferences.category || ''} onChange={(e) => setPreferences({ ...preferences, category: e.target.value })}><option value="">Automatic</option>{CATEGORIES.map((x) => <option key={x}>{x}</option>)}</select></label></div><section className="preference-memory"><h4>Feedback and preferences</h4><label className="live-toggle"><input type="checkbox" checked={personalizationEnabled} onChange={(event) => setPersonalizationEnabled(event.target.checked)} /><span>Use feedback to gently personalize future runs</span></label><p>{data?.personalization?.owner_feedback_count || 0} genuine feedback records · {personalizationEnabled ? 'enabled' : 'paused'}</p>{(data?.personalization?.learned_preferences || []).slice(0, 6).map((item) => <p key={`${item.dimension}:${item.trait}`}><strong>{item.trait}</strong> · {item.direction} support from {item.support} rating{item.support === 1 ? '' : 's'} ({item.dimension.replaceAll('_', ' ')})</p>)}{!(data?.personalization?.learned_preferences || []).length && <p>No learned preferences yet. Approval/rejection is enough to begin; detailed scores are optional.</p>}<label className="feedback-import">Import Phase 23 ratings<input type="file" accept="application/json,.json" onChange={(event) => { void importRatings(event.target.files?.[0]); event.target.value = '' }} /></label><button type="button" className="text-button" onClick={() => void resetLearning()}>Reset learned preferences</button></section><AutomationPanel config={scheduleConfig} view={scheduleView} busy={scheduleBusy} onChange={(patch) => setScheduleConfig((prior) => ({ ...prior, ...patch }))} onSave={() => void saveAutomation()} onRunNow={() => void runAutomationNow()} onRetry={() => void retryAutomation()} /><div className="settings-note"><span className="readiness is-ready"><i />{data?.status}</span><p>{data?.live_provider}. The UI does not expose credential values. Automation controls below show actual Windows task registration and execution status.</p></div><div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setSettings(false)}>Cancel</button><button type="button" className="primary-button" onClick={() => void saveSettings()}>Save preferences</button></div></section></div>}
    {typoItem && <div className="modal-backdrop" role="presentation"><section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="typo-title"><button type="button" className="modal-close" onClick={() => setTypoItem(null)} aria-label="Close"><X /></button><p className="eyebrow">Typography regeneration</p><h3 id="typo-title">Adjust font, size &amp; placement</h3><div className="settings-grid"><label>Font<select value={typoFont} onChange={(e) => setTypoFont(e.target.value)}><option value="auto">Auto (next font)</option><option value="Cormorant Garamond">Cormorant Garamond</option><option value="Inter">Inter</option><option value="Caveat">Caveat</option></select></label><label>Size (px)<select value={typoSize} onChange={(e) => setTypoSize(e.target.value)}><option value="auto">Keep current</option>{[48, 54, 60, 66, 72, 78, 84, 92, 100].map((s) => <option key={s} value={s}>{s} px</option>)}</select></label><label>Alignment<select value={typoAlign} onChange={(e) => setTypoAlign(e.target.value)}><option value="auto">Keep current</option><option value="center">Center</option><option value="left">Left</option><option value="right">Right</option></select></label><label>Placement<select value={typoAnchor} onChange={(e) => setTypoAnchor(e.target.value)}><option value="auto">Keep current</option><option value="top">Top</option><option value="middle">Middle</option><option value="bottom">Bottom</option></select></label></div><div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setTypoItem(null)}>Cancel</button><button type="button" className="primary-button" disabled={regenBusy} onClick={() => void runRegeneration('typography', typoItem, { font_family: typoFont, target_size_px: typoSize, alignment: typoAlign, preferred_anchor: typoAnchor })}>{regenBusy ? 'Rendering…' : 'Apply & re-render'}</button></div></section></div>}
    {backgroundReview && <div className="modal-backdrop" role="presentation"><section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="background-title"><button type="button" className="modal-close" onClick={() => setBackgroundReview(null)} aria-label="Close"><X /></button><p className="eyebrow">Asset-level review</p><h3 id="background-title">Background provenance</h3><p>This decision records review for this source asset in the local library. Visual approval alone is not rights clearance, and it cannot convert an existing evaluation package into a production output.</p><div className="provenance-box"><strong>{backgroundReview.background.asset_id || 'Asset identity unavailable'}</strong><span>Provider: {backgroundReview.background.provider || 'Not recorded'}</span><span>Creator: {backgroundReview.background.creator || 'Not recorded'}</span><span>License: {backgroundReview.background.license || 'Not recorded'}</span>{backgroundReview.background.source_url && <a href={backgroundReview.background.source_url} target="_blank" rel="noreferrer">Open source listing ↗</a>}{backgroundReview.background.license_url && <a href={backgroundReview.background.license_url} target="_blank" rel="noreferrer">Review license terms ↗</a>}</div><label className="rights-check"><input type="checkbox" checked={rightsConfirmed} onChange={(e) => setRightsConfirmed(e.target.checked)} /><span>I reviewed the listed license and applicable third-party rights, and authorize this asset for potential production use where the backend eligibility checks pass.</span></label><div className="modal-actions"><button type="button" className="secondary-button" onClick={() => void decideBackground('rejected')}>Reject asset</button><button type="button" className="primary-button" disabled={!rightsConfirmed} onClick={() => void decideBackground('accepted')}>Accept reviewed asset</button></div></section></div>}
    </main>
  </>
}

function AutomationPanel({ config, view, busy, onChange, onSave, onRunNow, onRetry }: {
  config: ScheduleConfig
  view: ScheduleView | null
  busy: boolean
  onChange: (patch: Partial<ScheduleConfig>) => void
  onSave: () => void
  onRunNow: () => void
  onRetry: () => void
}) {
  const latest = view?.latest_execution
  const labels: Record<string, string> = {
    unavailable: 'Scheduling unavailable', disabled: 'Disabled', registration_failed: 'Registration failed',
    waiting: 'Enabled · waiting for next run', running: 'Running', interrupted: 'Interrupted',
      failed: 'Failed', missed: 'Missed run · skipped by policy',
      blocked_by_limits_or_eligibility: 'Blocked by limits or eligibility',
  }
  const retryable = latest && ['failed', 'interrupted'].includes(latest.state)
  return <section className="automation-panel" aria-labelledby="automation-heading">
    <div className="automation-heading"><div><p className="eyebrow">Phase 21 · local Task Scheduler</p><h4 id="automation-heading">Daily automation</h4></div><span className={`automation-state ${view?.enabled && view.registered ? 'is-enabled' : ''}`}><i />{labels[view?.state || 'disabled'] || view?.state || 'Checking status'}</span></div>
    {view?.scheduler_error && <p className="automation-warning">{view.scheduler_error}</p>}
    <label className="automation-toggle"><input type="checkbox" checked={config.enabled} onChange={(event) => onChange({ enabled: event.target.checked })} /><span>Enable automatic generation</span></label>
    <div className="automation-grid">
      <label>Daily time<input type="time" value={config.daily_time || ''} onChange={(event) => onChange({ daily_time: event.target.value || null })} /></label>
      <label>Time zone<select value={config.timezone} onChange={(event) => onChange({ timezone: event.target.value })}><option value="Asia/Kolkata">Asia/Kolkata</option><option value="UTC">UTC</option></select></label>
      <label>Daily Reels<select value={config.quantity} onChange={(event) => onChange({ quantity: Number(event.target.value) })}><option value={2}>2 Reels</option><option value={1}>1 Reel</option></select></label>
      <label>Generation mode<select value={config.mode} onChange={(event) => onChange({ mode: event.target.value as ScheduleConfig['mode'], saved_candidate_test: false })}><option value="evaluation">Evaluation · fresh generation</option><option value="production">Production · eligibility gated</option></select></label>
      <label>Preferred language<select value={config.preferences.language || ''} onChange={(event) => onChange({ preferences: { ...config.preferences, language: event.target.value } })}><option value="">Automatic</option><option>English</option><option>Hindi</option><option>Hinglish</option></select></label>
      <label>Preferred category<select value={config.preferences.category || ''} onChange={(event) => onChange({ preferences: { ...config.preferences, category: event.target.value } })}><option value="">Automatic</option>{CATEGORIES.map((category) => <option key={category}>{category}</option>)}</select></label>
      <label>Missed run<select value={config.missed_policy} onChange={(event) => onChange({ missed_policy: event.target.value as ScheduleConfig['missed_policy'] })}><option value="recover_latest">Recover latest, within 24 hours</option><option value="skip">Skip after five minutes</option></select></label>
      <label>Retry cooldown<select value={config.retry_cooldown_minutes} onChange={(event) => onChange({ retry_cooldown_minutes: Number(event.target.value) })}><option value={15}>15 minutes</option><option value={30}>30 minutes</option><option value={60}>60 minutes</option></select></label>
    </div>
    <label className="automation-test"><input type="checkbox" checked={config.saved_candidate_test} onChange={(event) => onChange({ saved_candidate_test: event.target.checked, mode: 'evaluation' })} /><span>Offline test mode · reuse saved candidates, evaluation-only</span></label>
      <p className="automation-explainer">Disabled until you save and confirm registration. Fresh runs use the current provider budgets; saved evaluation candidates are never a fallback. The browser may be closed. Daily generation waits for AC power; Windows can catch up after power returns, and the task will not wake the laptop.</p>
    <div className="automation-facts"><span>Next Windows run: <b>{view?.next_run ? new Date(view.next_run).toLocaleString() : 'Not registered'}</b></span><span>Last result: <b>{latest ? `${latest.state} · ${latest.selected_count}/${latest.requested_quantity} selected` : 'No execution recorded'}</b></span>{latest?.error_message && <span className="automation-error">{latest.error_message}</span>}</div>
    <div className="automation-actions"><button type="button" className="secondary-button" disabled={busy} onClick={onRunNow}><Play size={14} />Run now</button>{retryable && <button type="button" className="secondary-button" disabled={busy} onClick={onRetry}>Resume / retry</button>}<button type="button" className="primary-button" disabled={busy || !view?.available} onClick={onSave}>{busy ? <LoaderCircle size={15} className="spin" /> : <Check size={15} />}{config.enabled ? 'Save and register' : 'Save automation settings'}</button></div>
  </section>
}

function ProgressPanel({ session, budget, onResume }: { session: Session; budget?: ProviderBudget; onResume: () => void }) {
  const state = session.state
  const done = session.completed_stages.length
  const elapsed = Number(state.elapsed_seconds || state.active_stage_seconds || 0)
  const cooldown = Math.max(0, Math.ceil(Number(budget?.cooldown_seconds_remaining || 0)))
  const retryPending = state.provider_retry_pending === true
  const failureSummary = typeof state.failure_summary === 'string' ? state.failure_summary : ''
  return <section className="progress-panel" aria-live="polite"><div className="progress-top"><div><p className="eyebrow">Session {session.session_id.slice(0, 8)}</p><h3>{retryPending ? 'Waiting for Gemini to recover' : session.status === 'running' ? `Working on ${labelStage(session.stage).toLowerCase()}` : session.status === 'failed' ? 'Run failed' : session.status === 'interrupted' ? 'Run interrupted' : 'Run status'}</h3></div><span className={session.status === 'running' ? 'state-pill running' : 'state-pill'}>{retryPending ? 'auto retry' : session.status}</span></div><div className="stage-track">{STAGES.map(([id, title]) => { const complete = session.completed_stages.includes(id); const current = id === session.stage && session.status === 'running'; return <div className={`stage-item ${complete ? 'complete' : ''} ${current ? 'current' : ''}`} key={id}><i />{title}</div> })}</div><div className="progress-foot"><span>{done} of {STAGES.length} stages recorded</span><span>{Number(state.generated || 0)} candidates · {Number(state.rendered || 0)} rendered · {Math.floor(elapsed / 60)}m {Math.floor(elapsed % 60)}s elapsed</span>{(session.status === 'failed' || session.status === 'interrupted') && <button type="button" className="text-button" onClick={onResume}>{cooldown > 0 ? `Resume; waits ${formatCooldown(cooldown)}` : 'Resume saved session'}</button>}{retryPending && <span>Saved work is kept. ReelStudio will retry automatically after Gemini’s wait period.</span>}{session.status === 'running' && !retryPending && <span>Cancellation is unavailable while current pipeline stages are running; saved work can be resumed.</span>}</div>{failureSummary && <p className="progress-warning">{failureSummary}</p>}{Array.isArray(state.warnings) && state.warnings.length > 0 && <p className="progress-warning">{(state.warnings as string[]).join(' · ')}</p>}</section>
}

function formatCooldown(seconds: number) {
  const minutes = Math.floor(seconds / 60)
  const remainder = seconds % 60
  return minutes ? `${minutes}m ${remainder}s` : `${remainder}s`
}

function ReelCard({ item, onReview, onDetailedFeedback, onWithdrawFeedback, onReject, onCopy, onMusic, menu, setMenu, onBlocked, expanded, onExpand, onBackgroundReview }: {
  item: Package; onReview: (item: Package, decision: 'approved' | 'rejected', reason?: string) => void; onReject: () => void;
  onDetailedFeedback: (item: Package, payload: Record<string, unknown>) => void;
  onWithdrawFeedback: (item: Package) => void;
  onCopy: (option: Package['music'][number]) => void; onMusic: () => void; menu: string | null;
  setMenu: (value: string | null) => void; onBlocked: (component: string) => void; expanded: boolean; onExpand: () => void;
  onBackgroundReview: () => void
}) {
  const namedOptions = item.music.filter((entry) => Boolean(entry.track_title?.trim() && entry.artist_name?.trim())).slice(0, 3)
  const directions = item.music.filter((entry) => !entry.track_title?.trim() || !entry.artist_name?.trim())
  const assessment = assessmentSummary(item.quality)
  const [ratings, setRatings] = useState<Record<string, string>>({})
  const [feedbackNotes, setFeedbackNotes] = useState('')
  const [favorite, setFavorite] = useState(false)
  const [feedbackReason, setFeedbackReason] = useState('')
  const review = item.review?.revision_id === item.revision_id ? item.review : undefined
  const reviewLabel = review ? (review.decision === 'approved' ? 'Creative approved' : 'Rejected') : 'Review required'
  return <article className="reel-card">
    <div className="player-wrap"><video src={item.video_url} poster={item.preview_url} controls playsInline preload="metadata" aria-label={`Reel preview: ${item.text}`} /><span className="player-label">9:16 · silent preview</span></div>
    <div className="reel-content"><div className="reel-title-row"><div><p className="eyebrow">{item.generation_trigger === 'scheduled' ? `Scheduled · ${item.generation_date || 'date unavailable'}` : item.generation_trigger === 'test' ? 'Offline evaluation test' : item.generation_mode === 'fresh_generation' ? 'Fresh generation' : item.generation_mode === 'saved_candidate_evaluation' ? 'Offline saved-candidate evaluation' : 'Manual run'} <span>·</span> {item.language || 'Language not recorded'} <span>·</span> {item.category || 'Uncategorized'}</p><h3>{item.text || 'Untitled reel'}</h3></div><span className="tiny-heart"><Heart size={16} /></span></div>
      {namedOptions.length ? <div className="song-list">{namedOptions.map((song, idx) => <div className="song-row" key={song.option_id || `${song.track_title}-${song.artist_name}-${idx}`}><Music2 size={16} /><span><strong>{idx + 1}. {song.track_title}</strong><small>{song.artist_name}</small></span><button type="button" className="icon-button" onClick={() => void onCopy(song)} aria-label={`Copy ${song.track_title}`}><Copy size={15} /></button></div>)}</div> : <div className="song-row muted"><Music2 size={17} /><span><strong>{directions.length ? 'No named song matched' : 'Song recommendation unavailable'}</strong><small>{directions.length ? directions.slice(0, 3).map((d, i) => `${i + 1}. ${d.title || 'Mood direction'}`).join(' · ') : 'No track returned.'}</small></span></div>}
      <div className="badges"><span className={`review-badge ${review?.decision === 'approved' ? 'approved' : review?.decision === 'rejected' ? 'rejected' : ''}`}><i />{reviewLabel}</span><span className="eligibility-badge"><CircleHelp size={14} />{item.production_eligible ? 'Production eligible' : 'Evaluation only'}</span></div>
      <details className="feedback-details"><summary>Optional detailed feedback</summary><div className="feedback-fields">{[['content','Content'],['naturalness','Naturalness'],['originality','Originality'],['background_fit','Background fit'],['typography','Typography'],['emotional_fit','Emotional fit'],['music','Music'],['publishability','Willingness to publish']].map(([key,label]) => <label key={key}>{label}<select value={ratings[key] || ''} onChange={(event) => setRatings({ ...ratings, [key]: event.target.value })}><option value="">Skip</option>{[1,2,3,4,5].map((value) => <option key={value} value={value}>{value}</option>)}</select></label>)}</div><label>Optional reason<select value={feedbackReason} onChange={(event) => setFeedbackReason(event.target.value)}><option value="">No reason</option><option value="generic_content">Generic content</option><option value="unnatural_writing">Unnatural writing</option><option value="repeated_concept">Repeated concept</option><option value="unsuitable_background">Unsuitable background</option><option value="poor_visual_treatment">Poor visual treatment</option><option value="typography_problem">Typography problem</option><option value="unsuitable_song">Unsuitable song</option><option value="other">Other</option></select></label><label className="feedback-favorite"><input type="checkbox" checked={favorite} onChange={(event) => setFavorite(event.target.checked)} />Save as a favorite example</label><label>Notes<textarea value={feedbackNotes} maxLength={1000} onChange={(event) => setFeedbackNotes(event.target.value)} /></label><button type="button" className="text-button" onClick={() => onDetailedFeedback(item, { ratings: Object.fromEntries(Object.entries(ratings).filter(([, value]) => value).map(([key,value]) => [key, Number(value)])), favorite, notes: feedbackNotes, decision: review?.decision, reason_codes: feedbackReason ? [feedbackReason] : [] })}>Save private feedback</button><button type="button" className="text-button" onClick={() => onWithdrawFeedback(item)}>Remove this revision from learning</button></details>
      <div className="action-row"><button type="button" className={`primary-button approve-button${review?.decision === 'rejected' ? ' is-blocked' : ''}`} disabled={review?.decision === 'approved' || review?.decision === 'rejected'} title={review?.decision === 'rejected' ? 'Already rejected — cannot approve' : review?.decision === 'approved' ? 'Already approved' : undefined} onClick={() => onReview(item, 'approved')}><Check size={16} />{review?.decision === 'approved' ? 'Approved' : 'Approve creative'}</button><div className="regen-wrap"><button type="button" className="secondary-button regen-button" aria-expanded={menu === item.candidate_id} onClick={() => setMenu(menu === item.candidate_id ? null : item.candidate_id)}><Sparkles size={15} />Regenerate<ChevronDown size={14} /></button>{menu === item.candidate_id && <div className="regen-menu"><button type="button" onClick={() => void onMusic()}>Music recommendation <small>Fresh live discovery · no re-render</small></button><button type="button" onClick={() => onBlocked('background')}>Change background <small>Fresh asset + transform</small></button><button type="button" onClick={() => onBlocked('transformation')}>Change transformation <small>New filmic recipe</small></button><button type="button" onClick={() => onBlocked('typography')}>Typography &amp; placement <small>Font, size, position</small></button><button type="button" onClick={() => onBlocked('content')}>Change content <small>Fresh line · 1 Gemini call</small></button></div>}</div></div>
      <div className="action-row lower-actions"><button type="button" className={`secondary-button reject-button${review?.decision === 'approved' ? ' is-blocked' : ''}`} disabled={review?.decision === 'approved' || review?.decision === 'rejected'} title={review?.decision === 'approved' ? 'Already approved — cannot reject' : review?.decision === 'rejected' ? 'Already rejected' : undefined} onClick={onReject}><X size={16} />{review?.decision === 'rejected' ? 'Rejected' : 'Reject'}</button>{item.production_eligible ? <a className="download-button allowed" href={item.export_url}><ArrowDownToLine size={16} />Download final</a> : <a className="download-button" href={item.evaluation_export_url}><ArrowDownToLine size={16} />Download evaluation</a>}</div>
      <button type="button" className="details-toggle" aria-expanded={expanded} onClick={onExpand}>{expanded ? 'Hide details' : 'Details and provenance'}<ChevronDown size={15} /></button>
    </div>
    {expanded && createPortal(<div className="details-backdrop"><section className="details-dialog" role="dialog" aria-modal="true" aria-labelledby={`details-title-${item.candidate_id}`}><button type="button" className="modal-close" onClick={onExpand} aria-label="Close details"><X /></button><p className="eyebrow">Saved Reel · provenance</p><h3 id={`details-title-${item.candidate_id}`}>Details and provenance</h3><div className="reel-details"><div><strong>Background</strong><span>{item.background.asset_id || 'Asset ID unavailable'} · {item.background.provider || 'Provider unavailable'}</span><span>Creator: {item.background.creator || 'Not recorded'}</span><span>Authorization: {item.background.authorization_status || 'Not established'}</span><span>License: {item.background.license || 'Not recorded'}</span>{item.background.source_url && <a href={item.background.source_url} target="_blank" rel="noreferrer">Original source ↗</a>}{item.background.license_url && <a href={item.background.license_url} target="_blank" rel="noreferrer">License reference ↗</a>}<button type="button" className="text-button" onClick={onBackgroundReview}>Review this asset</button></div>{item.transformation_lineage && <div><strong>Transformation lineage</strong><span>Source: {item.transformation_lineage.source_asset_id || 'Not recorded'} ? {item.transformation_lineage.source_sha256 || 'source hash not recorded'}</span><span>Derived render: {item.transformation_lineage.derived_render_sha256 || 'Not recorded'}</span><span>Modification permissions: {item.transformation_lineage.modification_permission_status || 'Not established'}</span><span>Treatment basis: {String(item.transformation_lineage.treatment?.selection_basis || 'Not recorded')}</span></div>}<div><strong>Assessment and selection</strong><span>Selection: {item.selection_status || 'Not recorded'}</span><span>Production eligible: {item.production_eligible ? 'Yes' : 'No'}</span><span>Quality evidence: {assessment.summary}</span>{assessment.details.map((line) => <span key={line}>{line}</span>)}{item.originality && <span>Originality evidence: {String(item.originality.decision || 'not assessed')}; {String(item.originality.comparison_count ?? 0)} local comparisons, {String(item.originality.signal_count ?? 0)} similarity signals. This heuristic does not prove global uniqueness.</span>}<span>Warnings: {item.warnings.length ? item.warnings.join(' · ') : 'None recorded'}</span><span>Publication: no publication confirmation recorded</span><span>Music is recommendation metadata only; no audio is embedded.</span></div></div></section></div>, document.body)}
  </article>
}

function assessmentSummary(value: Record<string, unknown>) {
  const checks = Array.isArray(value.checks) ? value.checks.filter((item): item is Record<string, unknown> => typeof item === 'object' && item !== null) : []
  if (!checks.length) return { summary: 'Unavailable; no linked assessment was returned.', details: ['Assessment status: unassessed'] }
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

function RunSummary({ session }: { session: Session }) {
  const state = session.state
  const usage = (state.provider_usage || {}) as Record<string, unknown>
  const generationLabel = session.generation_mode === 'fresh_generation' ? 'Fresh generation' : session.generation_mode === 'saved_candidate_evaluation' ? 'Offline saved-candidate evaluation' : 'Generation source not recorded'
  return <details className="run-summary"><summary><span>{generationLabel}</span><b>/</b><span>{Number(state.generated || 0)} candidates</span><b>/</b><span>{Number(state.rendered || 0)} rendered</span><b>/</b><span>{Number(state.selected || 0)} selected</span><b>/</b><span>Additional cost: not tracked per session</span><span className="summary-more">Run details <ArrowRight size={14} /></span></summary><div className="summary-body"><span>Rejected: {Number(state.rejected || 0)}</span><span>Production eligible: {session.packages.filter((item) => item.production_eligible).length}</span><span>Elapsed: {Number(state.elapsed_seconds || state.active_stage_seconds || 0).toFixed(1)}s</span><span>Provider requests: {Number(usage.requests ?? state.provider_requests ?? 0)}</span><span>Reported tokens: {Number(usage.reported_input_tokens || 0).toLocaleString()} input / {Number(usage.reported_output_tokens || 0).toLocaleString()} output</span></div></details>
}

function HistoryCard({ item, onOpen, expanded, onFeedback, onWithdrawFeedback }: { item: Package; onOpen: () => void; expanded: boolean; onFeedback: (item: Package, payload: Record<string, unknown>) => void; onWithdrawFeedback: (item: Package) => void }) {
  const review = item.review?.revision_id === item.revision_id ? item.review : undefined
  const sourceLabel = item.generation_mode === 'fresh_generation' ? 'Fresh generation' : item.generation_mode === 'saved_candidate_evaluation' ? 'Offline saved-candidate evaluation' : 'Generation source unknown'
  return <article className="history-card"><button type="button" className="history-preview" onClick={onOpen} aria-label={`Open ${item.text}`}><img loading="lazy" src={item.preview_url} alt="Representative frame from saved Reel" /><span className="preview-play"><Play fill="currentColor" size={16} /></span></button><div className="history-info"><p className="eyebrow">{sourceLabel} · {item.generation_trigger === 'scheduled' ? `Scheduled · ${item.generation_date || 'date unavailable'}` : item.generation_trigger === 'test' ? 'Offline evaluation test' : 'Manual run'} · {item.language || 'Unknown language'} · {item.category || 'Uncategorized'}</p><h3>{item.text || 'Untitled reel'}</h3><div className="history-meta"><span><Film size={14} />{item.mode === 'production' ? 'Production mode' : 'Evaluation only'}</span><span><Clock3 size={14} />{item.created_at ? new Date(item.created_at).toLocaleDateString() : 'Date not recorded'}</span></div><span className="history-review">{review?.decision === 'approved' ? 'Creative approved' : review?.decision === 'rejected' ? 'Rejected' : item.production_eligible ? 'Production eligible' : 'Pending review · evaluation only'}</span><button type="button" className="text-button history-open" onClick={onOpen}>{expanded ? 'Close Reel preview' : 'Open Reel preview'} <ArrowRight size={14} /></button><details className="feedback-details"><summary>Optional detailed feedback</summary><label>Overall willingness to publish<select defaultValue=""><option value="">Skip</option>{[1,2,3,4,5].map((value) => <option key={value} value={value}>{value}</option>)}</select></label><label>Notes<textarea maxLength={1000} /></label><button type="button" className="text-button" onClick={(event) => { const parent = event.currentTarget.parentElement; const select = parent?.querySelector('select'); const notes = parent?.querySelector('textarea'); onFeedback(item, { ratings: select?.value ? { publishability: Number(select.value) } : {}, notes: notes?.value || '', decision: review?.decision }) }}>Save private feedback</button><button type="button" className="text-button" onClick={() => onWithdrawFeedback(item)}>Remove this revision from learning</button></details>{expanded && <video className="history-video" controls playsInline preload="none" src={item.video_url} aria-label={`Saved Reel: ${item.text}`} />}</div></article>
}

function EmptyState({ loading }: { loading: boolean }) {
  return <div className="empty-state"><div className="empty-icon"><Film size={25} /></div><h3>{loading ? 'Connecting to your local studio…' : 'Your next reel starts here.'}</h3><p>{loading ? 'Checking saved sessions and output packages.' : 'Saved packages will appear after a real pipeline run. Nothing is prefilled here.'}</p></div>
}
function labelStage(stage: string) { return STAGES.find(([id]) => id === stage)?.[1] || stage.replaceAll('_', ' ') }
