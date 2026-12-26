export type MusicOption = { track_title?: string; artist_name?: string; mood?: string; energy?: string }
export type Package = {
  candidate_id: string
  revision_id: string
  session_id: string
  generation_trigger?: 'scheduled' | 'manual' | 'test' | string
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
  music: MusicOption[]
  quality: Record<string, unknown>
  ranking: Record<string, unknown>
  warnings: string[]
  video_url: string
  preview_url: string
  export_url: string
  evaluation_export_url: string
  review?: { decision: string; reason?: string; revision_id: string; created_at: string }
}
export type Session = {
  session_id: string
  status: string
  mode: string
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
export type State = {
  ready: boolean
  status: string
  live_provider: string
  active_session_id: string | null
  sessions: Session[]
  packages: Package[]
  preferences: Record<string, unknown>
  schedule: { config: ScheduleConfig; phase: number }
}
