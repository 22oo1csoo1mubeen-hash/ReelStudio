import { useEffect, useMemo, useRef, useState } from 'react'
import { Calendar, Check, ChevronDown, MoreHorizontal, VolumeX } from 'lucide-react'
import ReelDetailsModal from './ReelDetailsModal'
import type { Package } from './types'
import './previousReels.css'

interface PreviousReelsSectionProps {
  items: Package[]
  dateFilter: string
  onDateFilterChange: (next: string) => void
  onCopyMusic: (option: Package['music'][number]) => Promise<boolean> | undefined
  onCopyText: (text: string) => Promise<boolean>
}

const DATE_OPTIONS = [
  { value: 'all', label: 'Any date' },
  { value: 'recent', label: 'Last 30 days' },
  { value: 'older', label: 'Older' },
] as const

const MARQUEE_SPEED_PX_PER_SEC = 22

function formatShortDate(iso?: string): string {
  if (!iso) return '—'
  const parsed = Date.parse(iso)
  if (!Number.isFinite(parsed)) return '—'
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(new Date(parsed))
}

function LibraryCard({
  item,
  isClone = false,
  playbackAllowed,
  onOpenDetails,
}: {
  item: Package
  isClone?: boolean
  playbackAllowed: boolean
  onOpenDetails: (item: Package, trigger: HTMLButtonElement | null) => void
}) {
  const moreBtnRef = useRef<HTMLButtonElement>(null)
  const [hovered, setHovered] = useState(false)
  const [mediaError, setMediaError] = useState(false)
  const [videoReady, setVideoReady] = useState(false)

  const showHoverVideo = hovered && playbackAllowed && !mediaError

  return (
    <div
      className="pr-item"
      aria-hidden={isClone ? true : undefined}
      onPointerEnter={() => setHovered(true)}
      onPointerLeave={() => {
        setHovered(false)
        setVideoReady(false)
      }}
    >
      <div className="pr-video-box">
        <img
          src={item.preview_url}
          alt={isClone ? '' : `Saved Reel preview: ${item.text}`}
          loading="lazy"
          decoding="async"
          draggable={false}
        />
        {showHoverVideo && (
          <video
            className={`pr-hover-video${videoReady ? ' is-ready' : ''}`}
            src={item.video_url}
            poster={item.preview_url}
            autoPlay
            muted
            loop
            playsInline
            preload="auto"
            tabIndex={-1}
            aria-hidden="true"
            onCanPlay={() => setVideoReady(true)}
            onError={() => setMediaError(true)}
          />
        )}
        <button
          type="button"
          className="pr-video-hit"
          tabIndex={isClone ? -1 : 0}
          aria-label={isClone ? undefined : `Open reel details from ${formatShortDate(item.created_at)}`}
          onClick={() => onOpenDetails(item, moreBtnRef.current)}
        />
        {showHoverVideo && (
          <span className="pr-mute-pill" aria-hidden="true">
            <VolumeX size={13} strokeWidth={2.2} />
          </span>
        )}
      </div>

      <div className="pr-item-foot">
        <span className="pr-item-date">{formatShortDate(item.created_at)}</span>
        <button
          ref={moreBtnRef}
          type="button"
          className="pr-more-btn"
          tabIndex={isClone ? -1 : undefined}
          aria-label={
            isClone ? undefined : `View details for reel from ${formatShortDate(item.created_at)}`
          }
          onClick={() => onOpenDetails(item, moreBtnRef.current)}
        >
          <MoreHorizontal size={18} strokeWidth={2.2} />
        </button>
      </div>
    </div>
  )
}

function MarqueeRow({
  rowIndex,
  items,
  isEligible,
  globalPaused,
  playbackAllowed,
  onOpenDetails,
}: {
  rowIndex: number
  items: Package[]
  isEligible: boolean
  globalPaused: boolean
  playbackAllowed: boolean
  onOpenDetails: (item: Package, trigger: HTMLButtonElement | null) => void
}) {
  const trackRef = useRef<HTMLDivElement>(null)
  const groupRef = useRef<HTMLDivElement>(null)
  const offsetRef = useRef<number>(0)
  const widthRef = useRef<number>(0)
  const pausedByHoverRef = useRef<boolean>(false)
  const pausedByFocusRef = useRef<boolean>(false)
  const pausedByTouchRef = useRef<boolean>(false)

  // Odd 1-based rows (rowIndex 0, 2, 4...) move RIGHT (+1); even rows move LEFT (-1)
  const direction = rowIndex % 2 === 0 ? 1 : -1

  useEffect(() => {
    if (!isEligible) return
    const track = trackRef.current
    const group = groupRef.current
    if (!track || !group) return

    const measure = () => {
      const w = group.getBoundingClientRect().width
      if (w > 0) {
        widthRef.current = w
        if (direction === 1 && offsetRef.current === 0) {
          offsetRef.current = -w
          track.style.transform = `translate3d(${offsetRef.current}px, 0, 0)`
        }
      }
    }
    measure()

    const ro = new ResizeObserver(measure)
    ro.observe(group)

    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    if (reduced) {
      track.style.transform = 'translate3d(0, 0, 0)'
      return () => ro.disconnect()
    }

    if (globalPaused) {
      return () => ro.disconnect()
    }

    let rafId = 0
    let lastTs = performance.now()

    const step = (ts: number) => {
      const dt = Math.min(0.05, Math.max(0, (ts - lastTs) / 1000))
      lastTs = ts
      const isPaused =
        pausedByHoverRef.current || pausedByFocusRef.current || pausedByTouchRef.current

      const w = widthRef.current
      if (!isPaused && w > 0) {
        let next = offsetRef.current + direction * MARQUEE_SPEED_PX_PER_SEC * dt
        if (direction === -1) {
          if (next <= -w) next += w
        } else {
          if (next >= 0) next -= w
        }
        offsetRef.current = next
        track.style.transform = `translate3d(${next}px, 0, 0)`
      }
      rafId = window.requestAnimationFrame(step)
    }
    rafId = window.requestAnimationFrame(step)

    return () => {
      window.cancelAnimationFrame(rafId)
      ro.disconnect()
    }
  }, [isEligible, direction, globalPaused])

  if (!isEligible) {
    return (
      <div className="pr-row-static">
        {items.map((item) => (
          <LibraryCard
            key={`${item.candidate_id}:${item.revision_id}`}
            item={item}
            playbackAllowed={playbackAllowed}
            onOpenDetails={onOpenDetails}
          />
        ))}
      </div>
    )
  }

  return (
    <section
      className="pr-row-viewport"
      aria-label={`Previous reels row ${rowIndex + 1}`}
      onPointerEnter={() => {
        pausedByHoverRef.current = true
      }}
      onPointerLeave={() => {
        pausedByHoverRef.current = false
      }}
      onFocus={() => {
        pausedByFocusRef.current = true
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
          pausedByFocusRef.current = false
        }
      }}
      onTouchStart={() => {
        pausedByTouchRef.current = true
      }}
      onTouchEnd={() => {
        window.setTimeout(() => {
          pausedByTouchRef.current = false
        }, 1200)
      }}
    >
      <div ref={trackRef} className="pr-row-track">
        <div ref={groupRef} className="pr-row-group">
          {items.map((item) => (
            <LibraryCard
              key={`${item.candidate_id}:${item.revision_id}`}
              item={item}
              playbackAllowed={playbackAllowed}
              onOpenDetails={onOpenDetails}
            />
          ))}
        </div>
        <div className="pr-row-group" aria-hidden="true">
          {items.map((item) => (
            <LibraryCard
              key={`clone:${item.candidate_id}:${item.revision_id}`}
              item={item}
              isClone
              playbackAllowed={playbackAllowed}
              onOpenDetails={onOpenDetails}
            />
          ))}
        </div>
      </div>
    </section>
  )
}

function computeLayout(containerWidth: number): { perRow: number; cardW: number; gap: number } {
  const gap = containerWidth < 680 ? 12 : containerWidth < 1100 ? 14 : 18
  const padX = containerWidth < 680 ? 32 : 84
  const avail = Math.max(240, containerWidth - padX)
  let perRow = 6
  if (containerWidth < 460) perRow = 2
  else if (containerWidth < 760) perRow = 3
  else if (containerWidth < 1120) perRow = 4
  else if (containerWidth < 1340) perRow = 5
  else if (containerWidth < 1680) perRow = 6
  else if (containerWidth < 2100) perRow = 7
  else perRow = Math.min(10, Math.floor((avail + gap) / 235))
  const cardW = Math.floor((avail - gap * (perRow - 1)) / perRow)
  return { perRow, cardW: Math.max(132, Math.min(265, cardW)), gap }
}

export default function PreviousReelsSection({
  items,
  dateFilter,
  onDateFilterChange,
  onCopyMusic,
  onCopyText,
}: PreviousReelsSectionProps) {
  const shellRef = useRef<HTMLElement>(null)
  const triggerRef = useRef<HTMLButtonElement | null>(null)
  const filterWrapRef = useRef<HTMLDivElement>(null)
  const [layout, setLayout] = useState<{ perRow: number; cardW: number; gap: number }>(() =>
    computeLayout(typeof window === 'undefined' ? 1440 : window.innerWidth),
  )
  const [filterOpen, setFilterOpen] = useState(false)
  const [selectedItem, setSelectedItem] = useState<Package | null>(null)
  const [motionPaused, setMotionPaused] = useState(false)
  const [pageHidden, setPageHidden] = useState(false)
  const [sectionInView, setSectionInView] = useState(true)

  useEffect(() => {
    const el = shellRef.current
    if (!el) return
    const update = () => {
      const next = computeLayout(el.clientWidth || window.innerWidth)
      setLayout((prev) =>
        prev.perRow === next.perRow && prev.cardW === next.cardW && prev.gap === next.gap
          ? prev
          : next,
      )
    }
    update()
    const ro = new ResizeObserver(update)
    ro.observe(el)
    window.addEventListener('resize', update)
    return () => {
      ro.disconnect()
      window.removeEventListener('resize', update)
    }
  }, [])

  useEffect(() => {
    const el = shellRef.current
    if (!el || typeof IntersectionObserver === 'undefined') return
    const obs = new IntersectionObserver(
      (entries) => setSectionInView(entries[0]?.isIntersecting ?? true),
      { rootMargin: '120px 0px' },
    )
    obs.observe(el)
    return () => obs.disconnect()
  }, [])

  useEffect(() => {
    const onVis = () => setPageHidden(document.hidden)
    document.addEventListener('visibilitychange', onVis)
    return () => document.removeEventListener('visibilitychange', onVis)
  }, [])

  useEffect(() => {
    if (!filterOpen) return
    const onDocClick = (e: MouseEvent) => {
      if (filterWrapRef.current && !filterWrapRef.current.contains(e.target as Node)) {
        setFilterOpen(false)
      }
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setFilterOpen(false)
    }
    document.addEventListener('mousedown', onDocClick)
    window.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDocClick)
      window.removeEventListener('keydown', onKey)
    }
  }, [filterOpen])

  const rows = useMemo(() => {
    const grouped: Package[][] = []
    for (let i = 0; i < items.length; i += layout.perRow) {
      grouped.push(items.slice(i, i + layout.perRow))
    }
    return grouped
  }, [items, layout.perRow])

  const hasMovingRow = rows.some((r) => r.length >= layout.perRow)
  const globalPaused = motionPaused || pageHidden || !sectionInView || Boolean(selectedItem)
  const playbackAllowed = !pageHidden && sectionInView && !selectedItem
  const activeFilterLabel =
    DATE_OPTIONS.find((opt) => opt.value === dateFilter)?.label ?? 'Any date'

  return (
    <section
      ref={shellRef}
      className="pr-shell"
      aria-label="Previous approved reels"
      style={
        {
          '--pr-card-w': `${layout.cardW}px`,
          '--pr-gap': `${layout.gap}px`,
        } as React.CSSProperties
      }
    >
      <div className="pr-bg-layer" aria-hidden="true">
        <div className="pr-bg-img" />
        <div className="pr-bg-top-blend" />
      </div>

      <div className="pr-inner">
        <header className="pr-header">
          <div className="pr-header-spacer" aria-hidden="true" />
          <h2 className="pr-heading">
            <span className="pr-heading-main">Previous</span>
            <span className="pr-heading-accent">reels</span>
          </h2>

          <div ref={filterWrapRef} className="pr-filter-wrap">
            <button
              type="button"
              className={`pr-filter-btn${filterOpen ? ' is-open' : ''}`}
              aria-haspopup="listbox"
              aria-expanded={filterOpen}
              onClick={() => setFilterOpen((o) => !o)}
            >
              <Calendar size={16} strokeWidth={2.1} aria-hidden="true" />
              <span>{activeFilterLabel}</span>
              <ChevronDown className="pr-filter-chevron" size={16} strokeWidth={2.1} aria-hidden="true" />
            </button>
            {filterOpen && (
              <div className="pr-filter-menu" role="listbox" aria-label="Filter previous reels by date">
                {DATE_OPTIONS.map((opt) => {
                  const selected = opt.value === dateFilter
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      role="option"
                      aria-selected={selected}
                      className={`pr-filter-option${selected ? ' is-selected' : ''}`}
                      onClick={() => {
                        onDateFilterChange(opt.value)
                        setFilterOpen(false)
                      }}
                    >
                      <span>{opt.label}</span>
                      {selected && <Check size={14} strokeWidth={2.5} aria-hidden="true" />}
                    </button>
                  )
                })}
              </div>
            )}
          </div>
        </header>

        {rows.length > 0 ? (
          <div className="pr-rows">
            {rows.map((rowItems, idx) => (
              <MarqueeRow
                key={`row-${layout.perRow}-${rowItems[0]?.candidate_id || 'empty'}-${rowItems[0]?.revision_id || ''}`}
                rowIndex={idx}
                items={rowItems}
                isEligible={rowItems.length >= layout.perRow}
                globalPaused={globalPaused}
                playbackAllowed={playbackAllowed}
                onOpenDetails={(item, btn) => {
                  triggerRef.current = btn
                  setSelectedItem(item)
                }}
              />
            ))}
          </div>
        ) : (
          <p className="pr-empty">
            {dateFilter === 'all'
              ? 'Approved and downloaded reels will appear here.'
              : 'No approved reels match this date filter.'}
          </p>
        )}

        {hasMovingRow && (
          <div className="pr-motion-note">
            <button
              type="button"
              className="pr-pause-toggle"
              aria-pressed={motionPaused}
              onClick={() => setMotionPaused((p) => !p)}
            >
              {motionPaused ? 'Resume row motion' : 'Pause row motion'}
            </button>
          </div>
        )}
      </div>

      {selectedItem && (
        <ReelDetailsModal
          item={selectedItem}
          onClose={() => {
            setSelectedItem(null)
            window.setTimeout(() => triggerRef.current?.focus(), 0)
          }}
          onCopyText={onCopyText}
          onCopyMusic={onCopyMusic}
        />
      )}
    </section>
  )
}
