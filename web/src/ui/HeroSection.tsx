import { useEffect, useId, useRef, useState } from 'react'
import { Check, ChevronDown, LoaderCircle, Minus, Play, Plus, SlidersHorizontal, Wand2 } from 'lucide-react'
import './hero.css'

export interface HeroOption {
  value: string
  label: string
}

export interface HeroSectionProps {
  mode: 'automatic' | 'custom'
  onModeChange: (mode: 'automatic' | 'custom') => void
  quantity: number
  onQuantityChange: (quantity: number) => void
  minQuantity?: number
  maxQuantity?: number
  preferences: Record<string, string>
  onPreferenceChange: (key: string, value: string) => void
  categories: readonly string[]
  formats: readonly string[]
  tones: readonly string[]
  backgroundModes: readonly string[]
  loading: boolean
  engineReady: boolean
  busy: boolean
  active: boolean
  cooldownActive: boolean
  cooldownLabel: string
  pendingReviewCount: number
  onGenerate: () => void
  entered: boolean
}

function formatOptionLabel(raw: string): string {
  if (!raw) return 'Automatic'
  if (raw === 'POV') return 'POV'
  const spaced = raw.replaceAll('_', ' ')
  return spaced.charAt(0).toUpperCase() + spaced.slice(1)
}

function toOptions(values: readonly string[]): HeroOption[] {
  return [
    { value: '', label: 'Automatic' },
    ...values.map((value) => ({ value, label: formatOptionLabel(value) })),
  ]
}

const LANGUAGE_OPTIONS: HeroOption[] = [
  { value: '', label: 'Automatic' },
  { value: 'English', label: 'English' },
  { value: 'Hindi', label: 'Hindi' },
  { value: 'Hinglish', label: 'Hinglish' },
]

function QuantityStepper({
  quantity,
  min,
  max,
  embedded = false,
  onChange,
}: {
  quantity: number
  min: number
  max: number
  embedded?: boolean
  onChange: (next: number) => void
}) {
  const label = `${quantity} ${quantity === 1 ? 'reel' : 'reels'}`
  return (
    <fieldset className={`hero-stepper${embedded ? ' hero-stepper--embedded' : ''}`} aria-label="Number of reels">
      <button
        type="button"
        className="hero-step-btn"
        aria-label="Decrease reels"
        disabled={quantity <= min}
        onClick={() => onChange(Math.max(min, quantity - 1))}
      >
        <Minus size={embedded ? 14 : 16} strokeWidth={2.2} />
      </button>
      <span key={quantity} className="hero-step-value" aria-live="polite">
        {label}
      </span>
      <button
        type="button"
        className="hero-step-btn"
        aria-label="Increase reels"
        disabled={quantity >= max}
        onClick={() => onChange(Math.min(max, quantity + 1))}
      >
        <Plus size={embedded ? 14 : 16} strokeWidth={2.2} />
      </button>
    </fieldset>
  )
}

function HeroDropdown({
  id,
  label,
  value,
  options,
  isOpen,
  onToggle,
  onClose,
  onSelect,
}: {
  id: string
  label: string
  value: string
  options: readonly HeroOption[]
  isOpen: boolean
  onToggle: () => void
  onClose: () => void
  onSelect: (nextValue: string) => void
}) {
  const containerRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const listRef = useRef<HTMLDivElement>(null)
  const [openUp, setOpenUp] = useState(false)
  const [highlighted, setHighlighted] = useState(0)
  const labelId = useId()
  const listboxId = `${id}-listbox`

  const selectedIndex = Math.max(
    0,
    options.findIndex((item) => item.value === value),
  )
  const selectedLabel = options[selectedIndex]?.label ?? 'Automatic'

  useEffect(() => {
    if (!isOpen) return
    setHighlighted(selectedIndex)
    const rect = triggerRef.current?.getBoundingClientRect()
    if (rect) {
      const spaceBelow = window.innerHeight - rect.bottom
      setOpenUp(spaceBelow < 268 && rect.top > spaceBelow)
    }
  }, [isOpen, selectedIndex])

  useEffect(() => {
    if (!isOpen) return
    const activeEl = listRef.current?.children[highlighted] as HTMLElement | undefined
    activeEl?.scrollIntoView({ block: 'nearest' })
  }, [isOpen, highlighted])

  function commitSelection(index: number) {
    const picked = options[index]
    if (!picked) return
    onSelect(picked.value)
    onClose()
    triggerRef.current?.focus()
  }

  function handleKeyDown(event: React.KeyboardEvent<HTMLButtonElement>) {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      if (!isOpen) onToggle()
      else setHighlighted((curr) => (curr + 1) % options.length)
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      if (!isOpen) onToggle()
      else setHighlighted((curr) => (curr - 1 + options.length) % options.length)
    } else if (event.key === 'Home' && isOpen) {
      event.preventDefault()
      setHighlighted(0)
    } else if (event.key === 'End' && isOpen) {
      event.preventDefault()
      setHighlighted(options.length - 1)
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      if (!isOpen) onToggle()
      else commitSelection(highlighted)
    } else if (event.key === 'Escape' && isOpen) {
      event.preventDefault()
      onClose()
    } else if (event.key === 'Tab' && isOpen) {
      onClose()
    }
  }

  return (
    <div className={`hero-field${isOpen ? ' is-open' : ''}`} ref={containerRef} data-hero-dropdown="">
      <button
        ref={triggerRef}
        type="button"
        className={`hero-field-card${isOpen ? ' is-open' : ''}`}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        aria-controls={isOpen ? listboxId : undefined}
        aria-labelledby={`${labelId} ${id}-val`}
        onClick={onToggle}
        onKeyDown={handleKeyDown}
      >
        <span id={labelId} className="hero-field-label">
          {label}
        </span>
        <span className="hero-field-value-row">
          <span id={`${id}-val`} className="hero-field-value">
            {selectedLabel}
          </span>
          <ChevronDown className="hero-field-chevron" size={18} strokeWidth={2.1} aria-hidden="true" />
        </span>
      </button>
      {isOpen && (
        <div
          ref={listRef}
          id={listboxId}
          role="listbox"
          aria-labelledby={labelId}
          className={`hero-menu ${openUp ? 'hero-menu--up' : 'hero-menu--down'}`}
        >
          {options.map((option, index) => {
            const isSelected = option.value === value
            const isActive = index === highlighted
            return (
              <button
                key={option.value || '__auto__'}
                type="button"
                role="option"
                aria-selected={isSelected}
                tabIndex={-1}
                className={`hero-menu-option${isSelected ? ' is-selected' : ''}${isActive ? ' is-highlighted' : ''}`}
                onMouseEnter={() => setHighlighted(index)}
                onClick={() => commitSelection(index)}
              >
                <span>{option.label}</span>
                {isSelected && <Check size={15} strokeWidth={2.4} aria-hidden="true" />}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default function HeroSection({
  mode,
  onModeChange,
  quantity,
  onQuantityChange,
  minQuantity = 1,
  maxQuantity = 2,
  preferences,
  onPreferenceChange,
  categories,
  formats,
  tones,
  backgroundModes,
  loading,
  engineReady,
  busy,
  active,
  cooldownActive,
  cooldownLabel,
  pendingReviewCount,
  onGenerate,
  entered,
}: HeroSectionProps) {
  const [openDropdown, setOpenDropdown] = useState<string | null>(null)
  const [pageHidden, setPageHidden] = useState(false)
  const [inView, setInView] = useState(true)
  const [customSettled, setCustomSettled] = useState(mode === 'custom')
  const [hasEntered, setHasEntered] = useState(false)
  const rootRef = useRef<HTMLElement>(null)

  // Trigger entrance once after app state resolves (never replays on mode/filter switches).
  useEffect(() => {
    if (entered && !hasEntered) {
      setHasEntered(true)
    }
  }, [entered, hasEntered])

  // Pause silk motion when tab is hidden or hero is scrolled off-screen.
  useEffect(() => {
    const onVisibility = () => setPageHidden(document.hidden)
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
  }, [])

  useEffect(() => {
    const el = rootRef.current
    if (!el || typeof IntersectionObserver === 'undefined') return
    const obs = new IntersectionObserver(
      (entries) => setInView(entries[0]?.isIntersecting ?? true),
      { rootMargin: '80px 0px' },
    )
    obs.observe(el)
    return () => obs.disconnect()
  }, [])

  // Close open dropdown on outside click or mode switch.
  useEffect(() => {
    if (!openDropdown) return
    const handlePointer = (event: MouseEvent) => {
      const target = event.target as HTMLElement | null
      if (target && !target.closest('[data-hero-dropdown]')) {
        setOpenDropdown(null)
      }
    }
    document.addEventListener('mousedown', handlePointer)
    return () => document.removeEventListener('mousedown', handlePointer)
  }, [openDropdown])

  useEffect(() => {
    if (mode !== 'custom') {
      setOpenDropdown(null)
      setCustomSettled(false)
      return
    }
    const timer = window.setTimeout(() => setCustomSettled(true), 440)
    return () => window.clearTimeout(timer)
  }, [mode])

  const formattedDate = new Intl.DateTimeFormat('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
  }).format(new Date())

  const statusText = loading ? 'Connecting' : engineReady ? 'Local engine ready' : 'Service unavailable'
  const generateLabel = active
    ? 'Generation in progress'
    : busy
      ? 'Starting…'
      : cooldownActive
        ? `Gemini cooling down · ${cooldownLabel}`
        : pendingReviewCount > 0
          ? `Review ${pendingReviewCount} pending reel${pendingReviewCount === 1 ? '' : 's'} first`
          : 'Generate reels'

  const generateDisabled = busy || active || cooldownActive || pendingReviewCount > 0 || !engineReady

  const categoryOptions = toOptions(categories)
  const formatOptions = toOptions(formats)
  const toneOptions = toOptions(tones)
  const backgroundOptions = toOptions(backgroundModes)

  return (
    <section
      ref={rootRef}
      id="top"
      className={`hero-shell${mode === 'custom' ? ' is-custom' : ''}${pageHidden || !inView ? ' is-paused' : ''}${hasEntered ? ' is-entering' : ''}`}
      aria-label="Reel Studio generator"
    >
      <div className="hero-bg-layer" aria-hidden="true">
        <div className="hero-bg-base" />
        <div className="hero-bg-silk hero-bg-silk--left" />
        <div className="hero-bg-silk hero-bg-silk--right" />
        <div className="hero-bg-sheen" />
        <div className="hero-bg-fade" />
      </div>

      <div className="hero-inner">
        <header className="hero-topbar">
          <div className="hero-date-group">
            <span className="hero-brand-icon" aria-hidden="true">
              <Play size={16} fill="currentColor" strokeWidth={0} />
            </span>
            <span className="hero-date-text">{formattedDate}</span>
          </div>
          <div className={`hero-status${engineReady ? ' is-ready' : loading ? '' : ' is-down'}`} role="status">
            <span className="hero-status-dot" aria-hidden="true" />
            <span>{statusText}</span>
          </div>
        </header>

        <h1 className="hero-title">
          <span className="hero-title-reel">Reel</span>
          <span className="hero-title-studio">Studio</span>
        </h1>

        <div className="hero-controls">
          <div className="hero-mode-row">
            <fieldset
              className={`hero-mode-switch${mode === 'custom' ? ' is-custom' : ''}`}
              aria-label="Generation mode"
            >
              <span className="hero-mode-thumb" aria-hidden="true" />
              <button
                type="button"
                aria-pressed={mode === 'automatic'}
                className={`hero-mode-btn${mode === 'automatic' ? ' is-active' : ''}`}
                onClick={() => onModeChange('automatic')}
              >
                <Wand2 strokeWidth={1.9} aria-hidden="true" />
                <span>Automatic</span>
              </button>
              <button
                type="button"
                aria-pressed={mode === 'custom'}
                className={`hero-mode-btn${mode === 'custom' ? ' is-active' : ''}`}
                onClick={() => onModeChange('custom')}
              >
                <SlidersHorizontal strokeWidth={1.9} aria-hidden="true" />
                <span>Custom</span>
              </button>
            </fieldset>

            <div className={`hero-auto-addon${mode === 'custom' ? ' is-collapsed' : ''}`} aria-hidden={mode === 'custom'}>
              <span className="hero-v-divider" />
              <QuantityStepper
                quantity={quantity}
                min={minQuantity}
                max={maxQuantity}
                onChange={onQuantityChange}
              />
            </div>
          </div>

          <div
            className={`hero-custom-collapse${mode === 'custom' ? ' is-open' : ''}${customSettled ? ' is-settled' : ''}`}
            aria-hidden={mode !== 'custom'}
          >
            <div className="hero-custom-collapse-inner">
              <div className="hero-custom-grid">
                <div className="hero-field">
                  <div className="hero-field-card">
                    <span className="hero-field-label">Reels</span>
                    <QuantityStepper
                      quantity={quantity}
                      min={minQuantity}
                      max={maxQuantity}
                      embedded
                      onChange={onQuantityChange}
                    />
                  </div>
                </div>

                <HeroDropdown
                  id="hero-language"
                  label="Language"
                  value={preferences.language || ''}
                  options={LANGUAGE_OPTIONS}
                  isOpen={openDropdown === 'language'}
                  onToggle={() => setOpenDropdown((curr) => (curr === 'language' ? null : 'language'))}
                  onClose={() => setOpenDropdown(null)}
                  onSelect={(val) => onPreferenceChange('language', val)}
                />

                <HeroDropdown
                  id="hero-category"
                  label="Category"
                  value={preferences.category || ''}
                  options={categoryOptions}
                  isOpen={openDropdown === 'category'}
                  onToggle={() => setOpenDropdown((curr) => (curr === 'category' ? null : 'category'))}
                  onClose={() => setOpenDropdown(null)}
                  onSelect={(val) => onPreferenceChange('category', val)}
                />

                <HeroDropdown
                  id="hero-format"
                  label="Format"
                  value={preferences.format || ''}
                  options={formatOptions}
                  isOpen={openDropdown === 'format'}
                  onToggle={() => setOpenDropdown((curr) => (curr === 'format' ? null : 'format'))}
                  onClose={() => setOpenDropdown(null)}
                  onSelect={(val) => onPreferenceChange('format', val)}
                />

                <HeroDropdown
                  id="hero-tone"
                  label="Tone"
                  value={preferences.tone || ''}
                  options={toneOptions}
                  isOpen={openDropdown === 'tone'}
                  onToggle={() => setOpenDropdown((curr) => (curr === 'tone' ? null : 'tone'))}
                  onClose={() => setOpenDropdown(null)}
                  onSelect={(val) => onPreferenceChange('tone', val)}
                />

                <HeroDropdown
                  id="hero-background"
                  label="Background"
                  value={preferences.background_mode || ''}
                  options={backgroundOptions}
                  isOpen={openDropdown === 'background'}
                  onToggle={() => setOpenDropdown((curr) => (curr === 'background' ? null : 'background'))}
                  onClose={() => setOpenDropdown(null)}
                  onSelect={(val) => onPreferenceChange('background_mode', val)}
                />
              </div>
            </div>
          </div>

          <div className="hero-generate-wrap">
            <button
              type="button"
              className="hero-generate-btn"
              disabled={generateDisabled}
              onClick={onGenerate}
            >
              {busy || active ? (
                <LoaderCircle className="spin" strokeWidth={2.4} aria-hidden="true" />
              ) : (
                <Play fill="currentColor" strokeWidth={0} aria-hidden="true" />
              )}
              <span>{generateLabel}</span>
            </button>
          </div>
        </div>
      </div>
    </section>
  )
}
