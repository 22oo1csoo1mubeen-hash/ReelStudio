export type MusicOption = { option_id?: string; title?: string; track_title?: string | null; artist_name?: string | null; mood?: string; energy?: string; rationale?: string; search_terms?: string[]; status?: string }
export type CaptionOption = {
  option: number
  style: string
  text: string
  word_count: number
  has_emoji: boolean
}
export type CaptionSet = {
  status: 'ready' | 'unavailable' | string
  version?: string
  source?: string
  options: CaptionOption[]
  message?: string
  issues?: string[]
  generated_at?: string
  research_basis?: string
}
export type BackgroundCredits = {
  status:
    | 'ATTRIBUTION_NOT_REQUIRED'
    | 'ATTRIBUTION_REQUIRED'
    | 'ATTRIBUTION_REQUIRES_LINK'
    | 'ATTRIBUTION_REVIEW_REQUIRED'
    | 'USAGE_NOT_PERMITTED'
    | string
  message: string
  credit_text: string
  full_compliant_credit: string
  optional_credit_text?: string
  can_combine_plain: boolean
  requires_link: boolean
  share_alike: boolean
  required_elements: string[]
  required_links: string[]
  missing_elements: string[]
  policy_version?: string
}
export type Package = {
  candidate_id: string
  revision_id: string
  session_id: string
  generation_trigger?: 'scheduled' | 'manual' | 'test' | string
  generation_mode?: 'fresh_generation' | 'saved_candidate_evaluation' | 'unknown'
  generation_date?: string | null
  created_at: string
  mode: string
  selection_status: string
  production_eligible: boolean
  text: string
  language?: string
  category?: string
  background: {
    asset_id?: string
    provider?: string
    source_url?: string
    creator?: string
    license?: string
    license_url?: string
    authorization_status?: string
    evaluation_only?: boolean
    production_eligible?: boolean
  }
  visual_treatment?: Record<string, unknown>
  transformation_lineage?: {
    source_asset_id?: string
    source_sha256?: string
    source_provider?: string
    source_url?: string
    creator?: string
    license?: string
    license_url?: string
    modification_permission_status?: string
    treatment?: Record<string, unknown>
    derived_render_sha256?: string
    production_eligible?: boolean
  }
  music: MusicOption[]
  captions?: CaptionSet
  background_credits?: BackgroundCredits
  music_recommendation?: { provider_status?: string; source_limitations?: string[]; manual_verification_required?: boolean }
  originality?: Record<string, unknown>
  quality: Record<string, unknown>
  ranking: Record<string, unknown>
  warnings: string[]
  video_url: string
  preview_url: string
  export_url: string
  evaluation_export_url: string
  media_deleted?: boolean
  media_deleted_reason?: string | null
  review?: { decision: string; reason?: string; revision_id: string; created_at: string }
}
export type Session = {
  session_id: string
  status: string
  mode: string
  generation_mode?: 'fresh_generation' | 'saved_candidate_evaluation' | 'unknown'
  created_at: string
  updated_at: string
  stage: string
  completed_stages: string[]
  state: Record<string, unknown>
  lifecycle: Array<Record<string, unknown>>
  packages: Package[]
  history: Array<Record<string, unknown>>
}
export type ScheduleConfig = {
  enabled: boolean
  daily_time: string | null
  timezone: string
  quantity: number
  mode: 'evaluation' | 'production'
  saved_candidate_test: boolean
  preferences: Record<string, string>
  missed_policy: 'recover_latest' | 'skip'
  retry_limit: number
  retry_cooldown_minutes: number
}
export type ScheduleExecution = {
  execution_id: string
  occurrence_key: string
  local_date: string
  trigger_source: string
  state: string
  session_id?: string | null
  started_at: string
  completed_at?: string | null
  requested_quantity: number
  selected_count: number
  attempt_count: number
  recovery_count: number
  error_code?: string | null
  error_message?: string | null
  resource?: Record<string, number>
}
export type ScheduleView = {
  available: boolean
  enabled: boolean
  registered: boolean
  state: string
  task_state?: string
  next_run?: string | null
  last_task_run?: string | null
  last_task_result?: number | null
  scheduler_error?: string | null
  config: ScheduleConfig
  latest_execution?: ScheduleExecution | null
  executions: ScheduleExecution[]
}
export type ProviderBudget = {
  status: string
  provider?: string
  quota_day_pacific?: string
  quota_reset_at_utc?: string
  usage?: {
    reservations?: number
    successful?: number
    failed?: number
    pending?: number
    estimated_input_tokens?: number
    reserved_output_tokens?: number
    reported_input_tokens?: number
    reported_output_tokens?: number
    failed_unconfirmed_estimated_tokens?: number
  }
  configured_request_limit?: number | null
  configured_estimated_token_limit?: number | null
  remaining_requests?: number | null
  estimated_tokens_used?: number
  remaining_estimated_tokens?: number | null
  remaining_estimated_input_tokens?: number | null
  cooldown_seconds_remaining?: number
  provider_validity?: string
}
export type State = {
  ready: boolean
  status: string
  live_provider: string
  active_session_id: string | null
  pending_review_count?: number
  downloaded_revisions?: string[]
  storage?: { reels_used_mb: number; reels_limit_mb: number }
  sessions: Session[]
  packages: Package[]
  preferences: Record<string, unknown>
  personalization?: {
    owner_feedback_count: number
    status: string
    learned_preferences: Array<{ dimension: string; trait: string; support: number; mean_rating: number; confidence: number; direction: string }>
  }
  schedule: { config: ScheduleConfig; phase: number }
  provider_budget?: ProviderBudget
}
