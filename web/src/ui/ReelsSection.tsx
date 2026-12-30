import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowRight } from 'lucide-react'
import GlassClock from './GlassClock'
import ReelCardV2 from './ReelCardV2'
import StageTimeline, { PIPELINE_STAGES } from './StageTimeline'
import type { Package, ProviderBudget, Session } from './types'
import './reelsSection.css'

interface ReelsSectionProps {
  loading: boolean
  starting?: boolean
  latest?: Session
  active?: Session
  resumable?: Session
  todayPackages: Package[]
  reviewedAll: boolean
  budget?: ProviderBudget
  cooldownLabel: string
  cooldownSeconds: number
  onResume: (session: Session) => void
  onReview: (item: Package, decision: 'approved' | 'rejected', reason?: string) => void
  onDetailedFeedback: (item: Package, payload: Record<string, unknown>) => void
  onWithdrawFeedback: (item: Package) => void
  onReject: (item: Package) => void
  onDownload: (item: Package) => void
  onCopy: (option: Package['music'][number]) => Promise<boolean> | undefined
  onMusic: (item: Package) => void
  menu: string | null
  setMenu: (value: string | null) => void
  onRegenerate: (component: 'background' | 'transformation' | 'typography' | 'content', item: Package) => void
  regenTarget?: { candidateId: string; label: string } | null
  expanded: string | null
  onExpand: (candidateId: string) => void
  onBackgroundReview: (item: Package) => void
}

function resolveStageIndex(stageId: string, completedStages: readonly string[]): number {
  const idx = PIPELINE_STAGES.findIndex((s) => s.id === stageId)
  if (idx >= 0) return idx
  // Fall back to first incomplete stage
  const firstIncomplete = PIPELINE_STAGES.findIndex((s) => !completedStages.includes(s.id))
  return firstIncomplete >= 0 ? firstIncomplete : PIPELINE_STAGES.length - 1
}

function scrollElementIntoFocus(el: HTMLElement | null) {
  if (!el) return
  const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
  const targetY = Math.max(0, Math.round(el.getBoundingClientRect().top + window.scrollY - 6))
  const startY = window.scrollY
  const distance = targetY - startY
  if (Math.abs(distance) < 4) return
  if (reduced) {
    window.scrollTo({ top: targetY, behavior: 'instant' })
    return
  }

  let rafId = 0
  let cancelled = false
  const duration = Math.min(820, Math.max(460, Math.abs(distance) * 0.65))
  const startTime = performance.now()

  const cancel = () => {
    cancelled = true
    window.cancelAnimationFrame(rafId)
    cleanup()
  }
  const cleanup = () => {
    window.removeEventListener('wheel', cancel)
    window.removeEventListener('touchstart', cancel)
    window.removeEventListener('pointerdown', cancel)
  }
  window.addEventListener('wheel', cancel, { passive: true, once: true })
  window.addEventListener('touchstart', cancel, { passive: true, once: true })
  window.addEventListener('pointerdown', cancel, { passive: true, once: true })

  const tick = (now: number) => {
    if (cancelled) return
    const t = Math.min(1, (now - startTime) / duration)
    // Quartic ease-out for silky deceleration into Section 2
    const eased = 1 - (1 - t) ** 4
    window.scrollTo({ top: startY + distance * eased, behavior: 'instant' })
    if (t < 1) rafId = window.requestAnimationFrame(tick)
    else cleanup()
  }
  rafId = window.requestAnimationFrame(tick)
}

export default function ReelsSection({
  loading,
  starting = false,
  latest,
  active,
  resumable,
  todayPackages,
  reviewedAll,
  cooldownLabel,
  cooldownSeconds,
  onResume,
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
  regenTarget,
  expanded,
  onExpand,
  onBackgroundReview,
}: ReelsSectionProps) {
  const [pageHidden, setPageHidden] = useState(false)
  const [inView, setInView] = useState(true)
  const [completingSession, setCompletingSession] = useState<Session | null>(null)
  const [progressExiting, setProgressExiting] = useState(false)
  const [reelsRevealKey, setReelsRevealKey] = useState(0)
  const [displayItems, setDisplayItems] = useState<Package[]>(todayPackages)
  const [exitingKeys, setExitingKeys] = useState<string[]>([])
  const [reelsStageExiting, setReelsStageExiting] = useState(false)
  const prevActiveRef = useRef<Session | undefined>(undefined)
  const prevStartingRef = useRef(false)
  const prevViewRef = useRef<'empty' | 'progress' | 'reels'>('empty')
  const shellRef = useRef<HTMLElement>(null)
  const slotRefs = useRef<Map<string, HTMLDivElement>>(new Map())
  const flipPrevLeftsRef = useRef<Map<string, number>>(new Map())
  const exitTimersRef = useRef<number[]>([])
  const completingTimersRef = useRef<number[]>([])
  const displayItemsRef = useRef<Package[]>(todayPackages)
  displayItemsRef.current = displayItems

  const itemKey = (item: Package) => `${item.candidate_id}:${item.revision_id}`

  // Keep departing Reels mounted long enough to play their pink glow fade-out,
  // then FLIP-glide surviving card(s) smoothly into the centered layout.
  useEffect(() => {
    const prev = displayItemsRef.current
    const incomingKeys = new Set(todayPackages.map((item) => `${item.candidate_id}:${item.revision_id}`))
    const incomingCandidateIds = new Set(todayPackages.map((item) => item.candidate_id))

    if (prev.length === 0) {
      if (todayPackages.length > 0) {
        setExitingKeys([])
        setReelsStageExiting(false)
        setDisplayItems(todayPackages)
      }
      return
    }

    // Only treat a card as "removed" if its candidate_id is gone (not an in-place revision swap from Regenerate!)
    const removed = prev.filter((item) => !incomingCandidateIds.has(item.candidate_id))
    const incomingByCandidate = new Map(todayPackages.map((item) => [item.candidate_id, item]))
    const keptByKey = new Map(todayPackages.map((item) => [`${item.candidate_id}:${item.revision_id}`, item]))

    const merged: Package[] = []
    for (const item of prev) {
      const k = `${item.candidate_id}:${item.revision_id}`
      if (keptByKey.has(k)) {
        merged.push(keptByKey.get(k) ?? item)
      } else if (incomingByCandidate.has(item.candidate_id)) {
        // In-place revision update from Regenerate (zero ghost card!)
        merged.push(incomingByCandidate.get(item.candidate_id) ?? item)
      } else {
        merged.push(item)
      }
    }
    for (const item of todayPackages) {
      const k = `${item.candidate_id}:${item.revision_id}`
      if (!merged.some((p) => `${p.candidate_id}:${p.revision_id}` === k || p.candidate_id === item.candidate_id)) {
        merged.push(item)
      }
    }
    void incomingKeys
    setDisplayItems(merged)

    if (removed.length > 0) {
      const removedKeys = removed.map((item) => `${item.candidate_id}:${item.revision_id}`)
      const allRemoving = removedKeys.length >= prev.length && todayPackages.length === 0

      setExitingKeys((cur) => [...new Set([...cur, ...removedKeys])])
      if (allRemoving) {
        setReelsStageExiting(true)
      }

      const timer = window.setTimeout(() => {
        const prevLefts = new Map<string, number>()
        for (const [k, el] of slotRefs.current.entries()) {
          if (!removedKeys.includes(k)) {
            prevLefts.set(k, el.getBoundingClientRect().left)
          }
        }
        flipPrevLeftsRef.current = prevLefts

        setDisplayItems((cur) =>
          cur.filter((item) => !removedKeys.includes(`${item.candidate_id}:${item.revision_id}`)),
        )
        setExitingKeys((cur) => cur.filter((k) => !removedKeys.includes(k)))
        if (allRemoving) {
          setReelsStageExiting(false)
        }
      }, 560)
      exitTimersRef.current.push(timer)
    } else {
      setReelsStageExiting(false)
    }
  }, [todayPackages])

  useEffect(() => {
    const timers = exitTimersRef.current
    const cTimers = completingTimersRef.current
    return () => {
      for (const id of timers) window.clearTimeout(id)
      for (const id of cTimers) window.clearTimeout(id)
    }
  }, [])

  // FLIP glide: slide surviving card cleanly into center once exiting slot unmounts
  useLayoutEffect(() => {
    const prevLefts = flipPrevLeftsRef.current
    if (!displayItems.length || prevLefts.size === 0) return
    flipPrevLeftsRef.current = new Map()
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    if (reduced) return

    for (const [k, prevLeft] of prevLefts.entries()) {
      const el = slotRefs.current.get(k)
      if (!el) continue
      const nextLeft = el.getBoundingClientRect().left
      const dx = prevLeft - nextLeft
      if (Math.abs(dx) > 2 && typeof el.animate === 'function') {
        el.animate(
          [
            { transform: `translate3d(${dx}px, 0, 0)` },
            { transform: 'translate3d(0, 0, 0)' },
          ],
          {
            duration: 580,
            easing: 'cubic-bezier(0.22, 1, 0.36, 1)',
          },
        )
      }
    }
  }, [displayItems])

  useEffect(() => {
    const onVis = () => setPageHidden(document.hidden)
    document.addEventListener('visibilitychange', onVis)
    return () => document.removeEventListener('visibilitychange', onVis)
  }, [])

  useEffect(() => {
    const el = shellRef.current
    if (!el || typeof IntersectionObserver === 'undefined') return
    const obs = new IntersectionObserver(
      (entries) => setInView(entries[0]?.isIntersecting ?? true),
      { rootMargin: '120px 0px' },
    )
    obs.observe(el)
    return () => obs.disconnect()
  }, [])

  // Smoothly scroll straight to Section 2 whenever Generate or Resume starts,
  // regardless of where the viewport is currently scrolled.
  useEffect(() => {
    const justStarted = starting && !prevStartingRef.current
    const justActivated = Boolean(active) && !prevActiveRef.current
    prevStartingRef.current = starting
    if (justStarted || justActivated) {
      setProgressExiting(false)
      window.requestAnimationFrame(() => scrollElementIntoFocus(shellRef.current))
    }
  }, [starting, active])

  // Graceful completion hold -> exit fade -> staggered Reels reveal + gentle scroll-focus.
  // Timers live in a ref so periodic /api/state refreshes NEVER cancel doneTimer mid-fade!
  useEffect(() => {
    const prev = prevActiveRef.current
    prevActiveRef.current = active
    if (prev && !active && latest && latest.status === 'completed' && latest.session_id === prev.session_id) {
      for (const id of completingTimersRef.current) window.clearTimeout(id)
      completingTimersRef.current = []
      setProgressExiting(false)
      setCompletingSession({
        ...latest,
        completed_stages: PIPELINE_STAGES.map((s) => s.id),
      })
      const exitTimer = window.setTimeout(() => setProgressExiting(true), 560)
      const doneTimer = window.setTimeout(() => {
        setCompletingSession(null)
        setProgressExiting(false)
        setReelsRevealKey((k) => k + 1)
        completingTimersRef.current = []
        window.requestAnimationFrame(() => scrollElementIntoFocus(shellRef.current))
      }, 940)
      completingTimersRef.current.push(exitTimer, doneTimer)
    }
  }, [active, latest])

  const provisionalSession: Session | undefined =
    starting && !active
      ? {
          session_id: 'starting',
          status: 'running',
          mode: 'manual',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          stage: PIPELINE_STAGES[0].id,
          completed_stages: [],
          state: { elapsed_seconds: 0 },
          lifecycle: [],
          packages: [],
          history: [],
        }
      : undefined

  const progressSession = active || completingSession || provisionalSession || resumable
  const view: 'empty' | 'progress' | 'reels' = progressSession
    ? 'progress'
    : displayItems.length > 0
      ? 'reels'
      : 'empty'

  useEffect(() => {
    const prev = prevViewRef.current
    prevViewRef.current = view
    if (prev !== 'reels' && view === 'reels') {
      setReelsRevealKey((k) => k + 1)
    }
  }, [view])

  const showActiveBg = view === 'progress' || (view === 'reels' && !reelsStageExiting)

  // Instance 2 derived live metrics
  const pState = progressSession?.state || {}
  const completedStages = progressSession?.completed_stages || []
  const isCompleting = Boolean(completingSession && !active)
  const retryPending = pState.provider_retry_pending === true && !isCompleting
  const isStopped = Boolean(
    progressSession && (progressSession.status === 'failed' || progressSession.status === 'interrupted') && !isCompleting,
  )
  const isRunning = Boolean(progressSession && progressSession.status === 'running' && !retryPending && !isCompleting)
  const stageIdx = progressSession
    ? isCompleting
      ? PIPELINE_STAGES.length - 1
      : resolveStageIndex(progressSession.stage, completedStages)
    : 0
  const stageMeta = PIPELINE_STAGES[stageIdx]
  const doneCount = isCompleting ? PIPELINE_STAGES.length : completedStages.length
  const recordedElapsed = Number(pState.elapsed_seconds || pState.active_stage_seconds || 0)
  const failureSummary = typeof pState.failure_summary === 'string' ? pState.failure_summary : ''
  const warnings = Array.isArray(pState.warnings) ? (pState.warnings as string[]) : []

  const activeHeadline = isCompleting
    ? 'Your reels are ready'
    : retryPending
      ? 'Waiting for Gemini to recover'
      : isStopped
        ? progressSession?.status === 'interrupted'
          ? 'Generation paused'
          : 'Generation stopped'
        : stageMeta.activeText

  const usage = (latest?.state?.provider_usage || {}) as Record<string, unknown>

  return (
    <section
      id="today-reels"
      ref={shellRef}
      className={`rs2-shell${pageHidden || !inView ? ' is-paused' : ''}`}
      data-rs2-state={view}
      aria-label={view === 'progress' ? 'Creating your reels' : "Today's reels"}
    >
      {/* Shared persistent background layer — stays mounted smoothly across Instances 2 and 3 */}
      <div className="rs2-bg-layer" aria-hidden="true">
        <div className={`rs2-bg-img rs2-bg-img--empty${!showActiveBg ? ' is-visible' : ''}`} />
        <div
          className={`rs2-bg-img rs2-bg-img--active${showActiveBg ? ' is-visible' : ''}${view === 'progress' ? ' is-progress' : ''}`}
        />
        <div className="rs2-bg-top-blend" />
        <div className="rs2-bg-bottom-blend" />
      </div>

      {/* INSTANCE 1: EMPTY STATE */}
      {view === 'empty' && (
        <div key="empty" className="rs2-stage-view rs2-empty-stage">
          <div className="rs2-empty-heading-pos">
            <h2 className="rs2-heading">
              <span className="rs2-heading-main">Today’s</span>
              <span className="rs2-heading-accent">reels</span>
            </h2>
          </div>
          <p className="rs2-empty-caption">
            {loading
              ? 'Connecting to your local studio…'
              : reviewedAll
                ? 'All reels reviewed. Your next reels will appear here once you generate them.'
                : 'Your reels will appear here once you generate them.'}
          </p>
        </div>
      )}

      {/* INSTANCE 2: GENERATION IN PROGRESS */}
      {view === 'progress' && progressSession && (
        <div
          key="progress"
          className={`rs2-stage-view rs2-progress-stage${progressExiting ? ' is-exiting' : ''}`}
        >
          <div className="rs2-progress-heading">
            <h2 className="rs2-heading">
              <span className="rs2-heading-main">Creating your</span>
              <span className="rs2-heading-accent">reels</span>
            </h2>
          </div>

          <GlassClock
            startedAt={progressSession.created_at}
            recordedElapsedSeconds={recordedElapsed}
            running={isRunning}
            waiting={retryPending}
            stopped={isStopped}
            completedStages={doneCount}
            totalStages={PIPELINE_STAGES.length}
          />

          <div className="rs2-stage-status" aria-live="polite">
            <div
              key={`${stageMeta.id}-${isStopped ? 'stop' : retryPending ? 'wait' : isCompleting ? 'done' : 'run'}`}
              className={`rs2-stage-line${isStopped ? ' is-error' : retryPending ? ' is-waiting' : ''}`}
            >
              <span>{activeHeadline}</span>
              {isRunning && (
                <span className="rs2-ellipsis" aria-hidden="true">
                  <i />
                  <i />
                  <i />
                </span>
              )}
            </div>
            <span className="rs2-stage-count">
              {isCompleting
                ? `Completed ${PIPELINE_STAGES.length} of ${PIPELINE_STAGES.length} stages`
                : retryPending && cooldownSeconds > 0
                  ? `Stage ${stageIdx + 1} of ${PIPELINE_STAGES.length} · retrying in ${cooldownLabel}`
                  : `Stage ${stageIdx + 1} of ${PIPELINE_STAGES.length}`}
            </span>
          </div>

          {(failureSummary || warnings.length > 0) && (
            <p className="rs2-status-note">
              {failureSummary || warnings.join(' · ')}
            </p>
          )}

          {isStopped && (
            <div className="rs2-status-actions">
              <button
                type="button"
                className="rs2-resume-btn"
                onClick={() => onResume(progressSession)}
              >
                {cooldownSeconds > 0 ? `Resume (waits ${cooldownLabel})` : 'Resume saved session'}
              </button>
            </div>
          )}

          <StageTimeline
            completedStages={completedStages}
            currentStageId={stageMeta.id}
            status={isCompleting ? 'completed' : progressSession.status}
            waiting={retryPending}
          />

          <details className="rs2-tech-details">
            <summary>
              <span>Session details</span>
              <ArrowRight size={13} aria-hidden="true" />
            </summary>
            <div className="rs2-tech-body">
              <span>Status: {retryPending ? 'waiting for retry' : progressSession.status}</span>
              <span>Stages recorded: {doneCount}/{PIPELINE_STAGES.length}</span>
              <span>Candidates: {Number(pState.generated || 0)}</span>
              <span>Rendered: {Number(pState.rendered || 0)}</span>
              <span>Session: {progressSession.session_id.slice(0, 8)}</span>
            </div>
          </details>
        </div>
      )}

      {/* INSTANCE 3: GENERATED REELS */}
      {view === 'reels' && (
        <div
          key={`reels-${reelsRevealKey}`}
          className={`rs2-stage-view rs2-reels-stage${reelsStageExiting ? ' is-exiting-to-empty' : ''}`}
        >
          <div className="rs2-reels-heading">
            <h2 className="rs2-heading">
              <span className="rs2-heading-main">Today’s</span>
              <span className="rs2-heading-accent">reels</span>
            </h2>
          </div>

          <div className={`rs2-reels-grid${displayItems.length === 1 ? ' is-single' : ''}`}>
            {displayItems.map((item) => {
              const key = itemKey(item)
              const isExiting = exitingKeys.includes(key)
              return (
                <div
                  key={key}
                  ref={(el) => {
                    if (el) slotRefs.current.set(key, el)
                    else slotRefs.current.delete(key)
                  }}
                  className={`rs2-card-slot${isExiting ? ' is-exiting-pink' : ''}`}
                >
                  <ReelCardV2
                    item={item}
                    onReview={onReview}
                    onDetailedFeedback={onDetailedFeedback}
                    onWithdrawFeedback={onWithdrawFeedback}
                    onReject={() => onReject(item)}
                    onDownload={() => onDownload(item)}
                    onCopy={onCopy}
                    onMusic={() => onMusic(item)}
                    menu={menu}
                    setMenu={setMenu}
                    onRegenerate={(component) => onRegenerate(component, item)}
                    regeneratingLabel={
                      regenTarget?.candidateId === item.candidate_id ? regenTarget.label : null
                    }
                    regenDisabled={Boolean(regenTarget)}
                    expanded={expanded === item.candidate_id}
                    onExpand={() => onExpand(item.candidate_id)}
                    onBackgroundReview={() => onBackgroundReview(item)}
                  />
                </div>
              )
            })}
          </div>

          {latest && (
            <details className="rs2-run-details">
              <summary>
                <span>
                  {latest.generation_mode === 'fresh_generation'
                    ? 'Fresh generation'
                    : latest.generation_mode === 'saved_candidate_evaluation'
                      ? 'Offline evaluation'
                      : 'Generation session'}
                </span>
                <span>·</span>
                <span>{Number(latest.state.generated || 0)} candidates</span>
                <span>·</span>
                <span>{Number(latest.state.rendered || 0)} rendered</span>
                <span>·</span>
                <span>Run details</span>
                <ArrowRight size={13} aria-hidden="true" />
              </summary>
              <div className="rs2-run-details-body">
                <span>Selected: {Number(latest.state.selected || 0)}</span>
                <span>Rejected: {Number(latest.state.rejected || 0)}</span>
                <span>
                  Elapsed: {Number(latest.state.elapsed_seconds || latest.state.active_stage_seconds || 0).toFixed(1)}s
                </span>
                <span>Requests: {Number(usage.requests ?? latest.state.provider_requests ?? 0)}</span>
                <span>
                  Tokens: {Number(usage.reported_input_tokens || 0).toLocaleString()} in /{' '}
                  {Number(usage.reported_output_tokens || 0).toLocaleString()} out
                </span>
              </div>
            </details>
          )}
        </div>
      )}
    </section>
  )
}
