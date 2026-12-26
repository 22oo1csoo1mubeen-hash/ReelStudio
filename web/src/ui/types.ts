export type MusicOption = { track_title?: string; artist_name?: string; mood?: string; energy?: string }
export type Package = {
  candidate_id: string
  revision_id: string
  session_id: string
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
export type State = {
  ready: boolean
  status: string
  live_provider: string
  active_session_id: string | null
  sessions: Session[]
  packages: Package[]
  preferences: Record<string, unknown>
  schedule: { enabled: boolean; phase: number }
}
