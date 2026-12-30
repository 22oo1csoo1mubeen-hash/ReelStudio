import { useEffect, useState } from 'react'
import { AlertTriangle, Check, Copy, ExternalLink, Loader2, RefreshCw, ShieldCheck } from 'lucide-react'
import type { BackgroundCredits, CaptionSet, Package } from './types'

interface CaptionsAndCreditsProps {
  item: Package
  onBackgroundReview?: () => void
  onCaptionsUpdated?: (next: CaptionSet) => void
  compact?: boolean
}

async function copyPlain(text: string): Promise<boolean> {
  if (!text) return false
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // Fall through to legacy execCommand fallback below.
  }
  try {
    const area = document.createElement('textarea')
    area.value = text
    area.setAttribute('readonly', '')
    area.style.position = 'fixed'
    area.style.opacity = '0'
    document.body.appendChild(area)
    area.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(area)
    return ok
  } catch {
    return false
  }
}

function labelForLink(url: string): string {
  const low = url.toLowerCase()
  if (low.includes('creativecommons.org')) return 'License link'
  if (low.includes('unsplash.com/photos/')) return 'Photo page'
  if (low.includes('unsplash.com')) return 'Unsplash'
  if (low.includes('commons.wikimedia.org')) return 'Wikimedia page'
  if (low.includes('coverr.co')) return 'Coverr'
  if (low.includes('pixabay.com')) return 'Pixabay page'
  if (low.includes('pexels.com')) return 'Pexels page'
  return 'Source link'
}

export default function CaptionsAndCredits({
  item,
  onBackgroundReview,
  onCaptionsUpdated,
  compact = false,
}: CaptionsAndCreditsProps) {
  const [localCaptions, setLocalCaptions] = useState<CaptionSet | undefined>(item.captions)
  const [copiedKey, setCopiedKey] = useState<string | null>(null)
  const [copyError, setCopyError] = useState<string | null>(null)
  const [retrying, setRetrying] = useState(false)
  const [retryError, setRetryError] = useState<string | null>(null)

  useEffect(() => {
    setLocalCaptions(item.captions)
  }, [item.captions])

  useEffect(() => {
    if (!copiedKey) return
    const timer = window.setTimeout(() => setCopiedKey(null), 1600)
    return () => window.clearTimeout(timer)
  }, [copiedKey])

  useEffect(() => {
    if (!copyError) return
    const timer = window.setTimeout(() => setCopyError(null), 2600)
    return () => window.clearTimeout(timer)
  }, [copyError])

  const credits: BackgroundCredits = item.background_credits || {
    status: 'ATTRIBUTION_REVIEW_REQUIRED',
    message: 'Attribution metadata is unavailable; review asset before posting.',
    credit_text: '',
    full_compliant_credit: '',
    can_combine_plain: false,
    requires_link: false,
    share_alike: false,
    required_elements: [],
    required_links: [],
    missing_elements: ['verified license metadata'],
  }

  const captions = localCaptions
  const hasReadyCaptions = Boolean(captions?.status === 'ready' && captions.options?.length)
  const creditRequired = credits.status === 'ATTRIBUTION_REQUIRED'
  const creditNotRequired = credits.status === 'ATTRIBUTION_NOT_REQUIRED'
  const creditNeedsLink = credits.status === 'ATTRIBUTION_REQUIRES_LINK'
  const creditBlocked = credits.status === 'USAGE_NOT_PERMITTED'
  const creditReview = credits.status === 'ATTRIBUTION_REVIEW_REQUIRED'

  const handleCopy = async (key: string, text: string) => {
    const ok = await copyPlain(text)
    if (ok) {
      setCopyError(null)
      setCopiedKey(key)
    } else {
      setCopiedKey(null)
      setCopyError('Copy blocked by browser clipboard permissions.')
    }
  }

  const handleRetryCaptions = async () => {
    if (retrying) return
    setRetrying(true)
    setRetryError(null)
    try {
      const resp = await fetch(
        `/api/captions/retry/${encodeURIComponent(item.candidate_id)}/${encodeURIComponent(item.revision_id)}`,
        { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' },
      )
      const data = (await resp.json()) as { captions?: CaptionSet; error?: string }
      if (!resp.ok || !data.captions) {
        setRetryError(data.error || 'Could not generate captions right now.')
      } else {
        setLocalCaptions(data.captions)
        onCaptionsUpdated?.(data.captions)
        if (data.captions.status !== 'ready') {
          setRetryError(data.captions.message || 'Captions are currently unavailable.')
        }
      }
    } catch {
      setRetryError('Network error while retrying captions.')
    } finally {
      setRetrying(false)
    }
  }

  return (
    <div className={`rs-cc${compact ? ' is-compact' : ''}`}>
      <div className="rs-cc-group">
        <div className="rs-cc-head">
          <span>Captions</span>
          {copyError && <small className="rs-cc-error">{copyError}</small>}
        </div>

        {hasReadyCaptions && captions ? (
          <div className="rs-cc-list">
            {captions.options.slice(0, 3).map((opt) => {
              const soloKey = `cap-${opt.option}`
              const comboKey = `combo-${opt.option}`
              const comboText =
                creditRequired && credits.credit_text
                  ? `${opt.text}\n\n${credits.credit_text}`
                  : opt.text
              return (
                <div className="rs-cc-row" key={opt.option}>
                  <span className="rs-cc-num" aria-hidden="true">
                    {opt.option}
                  </span>
                  <div className="rs-cc-body">
                    <p className="rs-cc-text">{opt.text}</p>
                    {creditRequired && credits.credit_text && (
                      <button
                        type="button"
                        className={`rs-cc-combo${copiedKey === comboKey ? ' is-copied' : ''}`}
                        onClick={() => void handleCopy(comboKey, comboText)}
                      >
                        {copiedKey === comboKey ? (
                          <>
                            <Check size={12} strokeWidth={2.5} aria-hidden="true" />
                            <span>Copied with credit</span>
                          </>
                        ) : (
                          <>
                            <Copy size={12} aria-hidden="true" />
                            <span>Copy with credit</span>
                          </>
                        )}
                      </button>
                    )}
                  </div>
                  <button
                    type="button"
                    className={`rs-cc-copy${copiedKey === soloKey ? ' is-copied' : ''}`}
                    aria-label={
                      copiedKey === soloKey ? `Copied caption ${opt.option}` : `Copy caption ${opt.option}`
                    }
                    title={copiedKey === soloKey ? 'Copied' : 'Copy caption'}
                    onClick={() => void handleCopy(soloKey, opt.text)}
                  >
                    {copiedKey === soloKey ? (
                      <Check size={14} strokeWidth={2.5} aria-hidden="true" />
                    ) : (
                      <Copy size={14} aria-hidden="true" />
                    )}
                  </button>
                </div>
              )
            })}
          </div>
        ) : (
          <div className="rs-cc-empty">
            <p>{captions?.message || 'No captions available for this Reel.'}</p>
            <button
              type="button"
              className="rs-cc-retry"
              disabled={retrying}
              onClick={() => void handleRetryCaptions()}
            >
              {retrying ? (
                <Loader2 size={13} className="rs-cc-spin" aria-hidden="true" />
              ) : (
                <RefreshCw size={13} aria-hidden="true" />
              )}
              <span>{retrying ? 'Generating...' : 'Generate captions'}</span>
            </button>
            {retryError && <small className="rs-cc-error">{retryError}</small>}
          </div>
        )}
      </div>

      <div className="rs-cc-divider" aria-hidden="true" />

      <div className="rs-cc-group">
        <div className="rs-cc-head">
          <span>Credits</span>
          {onBackgroundReview && (
            <button type="button" className="rs-cc-link-btn" onClick={onBackgroundReview}>
              Asset review
            </button>
          )}
        </div>

        {creditNotRequired && (
          <div className="rs-cc-optional">
            <p className="rs-cc-note">
              <ShieldCheck size={14} aria-hidden="true" />
              <span>No attribution legally required under this license.</span>
            </p>
            {credits.optional_credit_text && (
              <div className="rs-cc-credit-row is-full">
                <p className="rs-cc-credit-text">{credits.optional_credit_text}</p>
                <button
                  type="button"
                  className={`rs-cc-copy${copiedKey === 'credit-opt' ? ' is-copied' : ''}`}
                  aria-label={copiedKey === 'credit-opt' ? 'Copied optional credit' : 'Copy optional credit'}
                  title={copiedKey === 'credit-opt' ? 'Copied' : 'Copy optional polite credit'}
                  onClick={() => void handleCopy('credit-opt', credits.optional_credit_text || '')}
                >
                  {copiedKey === 'credit-opt' ? (
                    <Check size={14} strokeWidth={2.5} aria-hidden="true" />
                  ) : (
                    <Copy size={14} aria-hidden="true" />
                  )}
                </button>
              </div>
            )}
          </div>
        )}

        {creditRequired && (
          <div className="rs-cc-credit-row">
            <p className="rs-cc-credit-text">{credits.credit_text}</p>
            <button
              type="button"
              className={`rs-cc-copy${copiedKey === 'credit' ? ' is-copied' : ''}`}
              aria-label={copiedKey === 'credit' ? 'Copied background credit' : 'Copy background credit'}
              title={copiedKey === 'credit' ? 'Copied' : 'Copy credits'}
              onClick={() => void handleCopy('credit', credits.credit_text)}
            >
              {copiedKey === 'credit' ? (
                <Check size={14} strokeWidth={2.5} aria-hidden="true" />
              ) : (
                <Copy size={14} aria-hidden="true" />
              )}
            </button>
          </div>
        )}

        {creditNeedsLink && (
          <div className="rs-cc-warn">
            <div className="rs-cc-warn-head">
              <AlertTriangle size={14} aria-hidden="true" />
              <span>Paste credit with link in your post description</span>
            </div>
            <p className="rs-cc-warn-msg">{credits.message}</p>
            {credits.full_compliant_credit && (
              <div className="rs-cc-credit-row is-full">
                <p className="rs-cc-credit-text">{credits.full_compliant_credit}</p>
                <button
                  type="button"
                  className={`rs-cc-copy${copiedKey === 'credit-full' ? ' is-copied' : ''}`}
                  aria-label="Copy full compliant attribution"
                  title={copiedKey === 'credit-full' ? 'Copied' : 'Copy full attribution with links'}
                  onClick={() => void handleCopy('credit-full', credits.full_compliant_credit)}
                >
                  {copiedKey === 'credit-full' ? (
                    <Check size={14} strokeWidth={2.5} aria-hidden="true" />
                  ) : (
                    <Copy size={14} aria-hidden="true" />
                  )}
                </button>
              </div>
            )}
            {credits.required_links?.length > 0 && (
              <div className="rs-cc-links">
                {credits.required_links.slice(0, 3).map((url) => (
                  <a key={url} href={url} target="_blank" rel="noreferrer">
                    <ExternalLink size={11} aria-hidden="true" />
                    <span>{labelForLink(url)}</span>
                  </a>
                ))}
              </div>
            )}
          </div>
        )}

        {(creditReview || creditBlocked) && (
          <div className={`rs-cc-warn${creditBlocked ? ' is-danger' : ''}`}>
            <div className="rs-cc-warn-head">
              <AlertTriangle size={14} aria-hidden="true" />
              <span>
                {creditBlocked ? 'Usage not permitted under recorded license' : 'Attribution review required'}
              </span>
            </div>
            <p className="rs-cc-warn-msg">{credits.message}</p>
          </div>
        )}
      </div>
    </div>
  )
}
