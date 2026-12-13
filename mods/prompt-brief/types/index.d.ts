export type BriefParts = {
  work: string
  why: string
  limits: string
  done: string
}

export type BriefView =
  | { stage: 'thinking' }
  | { stage: 'questions'; questions: string[] }
  | { stage: 'rewriting' }
  | { stage: 'review'; parts: BriefParts; isFallback: boolean }

declare module 'claude-code' {
  interface PluginState {
    'prompt-brief': { view: BriefView | null }
  }
}
