import { AlertTriangle, Check, Clock3 } from 'lucide-react'

export interface StageMeta {
  id: string
  shortLabel: string
  activeText: string
}

export const PIPELINE_STAGES: readonly StageMeta[] = [
  { id: 'preflight', shortLabel: 'Prepare', activeText: 'Preparing your reels' },
  { id: 'knowledge_research', shortLabel: 'Knowledge', activeText: 'Gathering creative context' },
  { id: 'generation', shortLabel: 'Content', activeText: 'Generating content' },
  { id: 'validation_originality', shortLabel: 'Validate', activeText: 'Validating candidates' },
  { id: 'brief_background_music', shortLabel: 'Art & music', activeText: 'Matching backgrounds and music' },
  { id: 'shortlist', shortLabel: 'Rank', activeText: 'Ranking candidates' },
  { id: 'render_assess', shortLabel: 'Render & QA', activeText: 'Rendering your reels' },
  { id: 'rank_select', shortLabel: 'Select', activeText: 'Selecting the best reels' },
  { id: 'package', shortLabel: 'Package', activeText: 'Preparing reel packages' },
  { id: 'report', shortLabel: 'Save', activeText: 'Saving your session' },
]

interface StageTimelineProps {
  completedStages: readonly string[]
  currentStageId: string
  status: string
  waiting?: boolean
}

export default function StageTimeline({
  completedStages,
  currentStageId,
  status,
  waiting = false,
}: StageTimelineProps) {
  const isCompletedAll = status === 'completed'
  const isFailed = status === 'failed' || status === 'interrupted'
  const isRunning = status === 'running' && !waiting

  return (
    <ol className="rs2-timeline" aria-label="Generation pipeline stages">
      {PIPELINE_STAGES.map((stage, idx) => {
        const done = isCompletedAll || completedStages.includes(stage.id)
        const isCurrent = !done && stage.id === currentStageId
        const isFailedHere = isCurrent && isFailed
        const isWaitingHere = isCurrent && waiting
        const isActiveHere = isCurrent && isRunning

        // Connector coming FROM the previous node into THIS node
        const prevDone =
          idx > 0 && (isCompletedAll || completedStages.includes(PIPELINE_STAGES[idx - 1].id))
        const connectorState =
          prevDone && done
            ? 'is-done'
            : prevDone && isCurrent
              ? 'is-leading'
              : ''

        return (
          <li
            key={stage.id}
            className={`rs2-stage${done ? ' is-done' : ''}${isActiveHere ? ' is-active' : ''}${isWaitingHere ? ' is-waiting' : ''}${isFailedHere ? ' is-failed' : ''}`}
            aria-current={isCurrent ? 'step' : undefined}
          >
            {idx > 0 && (
              <span className={`rs2-connector ${connectorState}`} aria-hidden="true">
                <i className="rs2-connector-fill" />
              </span>
            )}
            <span className="rs2-node-wrap" aria-hidden="true">
              {isActiveHere && (
                <>
                  <span className="rs2-pulse-ring rs2-pulse-ring--1" />
                  <span className="rs2-pulse-ring rs2-pulse-ring--2" />
                </>
              )}
              <span className="rs2-node">
                {done && (
                  <Check className="rs2-node-check" size={14} strokeWidth={3} />
                )}
                {isActiveHere && <span className="rs2-node-core" />}
                {isWaitingHere && <Clock3 size={12} strokeWidth={2.4} />}
                {isFailedHere && <AlertTriangle size={12} strokeWidth={2.4} />}
              </span>
            </span>
            <span className="rs2-stage-label">{stage.shortLabel}</span>
          </li>
        )
      })}
    </ol>
  )
}
