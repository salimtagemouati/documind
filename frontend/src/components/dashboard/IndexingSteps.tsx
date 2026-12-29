import type { ProgressEvent } from '../../hooks/useDocumentProgress'

const steps = [
  { stage: 'extracting', name: 'Extract the text' },
  { stage: 'chunking', name: 'Split it into passages' },
  { stage: 'embedding', name: 'Index each passage' },
  { stage: 'analyzing', name: 'Write the overview' },
]

export default function IndexingSteps({ progress }: { progress?: ProgressEvent }) {
  const current = steps.findIndex(step => step.stage === progress?.stage)
  if (!progress || current < 0) return null
  return <>
    <ol className="indexing">
      {steps.map((step, i) => <li key={step.stage} className={i < current ? 'is-done' : ''} aria-current={i === current ? 'step' : undefined}>
        {step.name}<span className="sr-only">{i < current ? ', done' : i === current ? ', in progress' : ''}</span>
      </li>)}
    </ol>
    <span className="file-progress" role="progressbar" aria-label="Indexing" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(progress.progress)}>
      <i style={{ transform: `scaleX(${Math.min(100, Math.max(0, progress.progress)) / 100})` }} />
    </span>
  </>
}
