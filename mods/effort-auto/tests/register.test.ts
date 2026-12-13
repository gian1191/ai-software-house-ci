import { expect, mock, test } from 'claude-code/testing'
import type { PromptOrigin, RenderSurface } from 'claude-code'
import type { TestBody } from 'claude-code/testing'

const USAGE = {
  input_tokens: 1,
  output_tokens: 1,
  cache_read_input_tokens: 0,
  cache_creation_input_tokens: 0,
}

const person = { kind: 'composer' } as const

const answer = (body: unknown) => ({
  value: { isAnswered: true as const, text: JSON.stringify(body), usage: USAGE },
})

test('auto mode: the turn starts with the effort Haiku picked, and a toast says why', async ($, on) => {
  const toasts: string[] = []
  const efforts: unknown[] = []
  let asked: { model?: string; effort?: string } = {}

  mock.store(on)
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('command.register', () => ({ value: { command: 'effort-auto' } }))
  on('session.messages', () => ({ value: [] }))
  on('model.complete', (_, e) => {
    asked = { model: e.model, effort: e.effort }

    return answer({ modifies: true, effort: 'xhigh', reason: 'migrazione dati' })
  })
  on('ui.toast', (_, e) => {
    toasts.push(e.text)

    return { value: undefined }
  })
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('turn.step', async function* (_, e) {
    efforts.push(e.effort)

    return {
      turnId: e.turnId,
      index: e.index,
      answer: '',
      toolUses: [],
      stopReason: 'end_turn' as const,
      usage: null,
    }
  })
  on('turn.complete', (_, e) => ({ text: '' }))

  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await $.prompt.submit({ text: 'migra il database', wait: false, origin: person })

  expect(asked).toEqual({ model: 'haiku', effort: 'low' })
  expect(toasts).toEqual(['Effort xhigh: migrazione dati'])

  const step = { turnId: 't1', model: 'm', messageCount: 1, effort: 'low' as const }
  for await (const _ of $.turn.step({ ...step, index: 0 })) void _
  for await (const _ of $.turn.step({ ...step, index: 1 })) void _
  // A subagent keeps its own effort.
  for await (const _ of $.turn.step({ ...step, index: 0, agentId: 'a1' })) void _

  expect(efforts).toEqual(['xhigh', 'xhigh', 'low'])
})

test('work on files or data is never below medium, whatever Haiku says', async ($, on) => {
  const toasts: string[] = []

  mock.store(on)
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () =>
    answer({ modifies: true, effort: 'low', reason: 'domanda veloce' }),
  )
  on('ui.toast', (_, e) => {
    toasts.push(e.text)

    return { value: undefined }
  })
  on('prompt.submit', (_, e) => ({ text: e.text }))

  await $.prompt.submit({ text: 'rinomina la funzione', wait: false, origin: person })

  expect(toasts).toEqual(['Effort medium: modifica file o dati'])
})

test('a quick question stays low', async ($, on) => {
  const toasts: string[] = []

  mock.store(on)
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () =>
    answer({ modifies: false, effort: 'low', reason: 'domanda veloce' }),
  )
  on('ui.toast', (_, e) => {
    toasts.push(e.text)

    return { value: undefined }
  })
  on('prompt.submit', (_, e) => ({ text: e.text }))

  await $.prompt.submit({ text: 'cosa fa git rebase?', wait: false, origin: person })

  expect(toasts).toEqual(['Effort low: domanda veloce'])
})

test('a failed Haiku call leaves the session effort alone', async ($, on) => {
  const toasts: string[] = []
  let calls = 0

  mock.store(on)
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () => ({
    value: {
      isAnswered: false as const,
      reason: 'empty-reply' as const,
      usage: USAGE,
    },
  }))
  on('ui.toast', (_, e) => {
    toasts.push(e.text)

    return { value: undefined }
  })
  on('prompt.submit', (_, e) => {
    calls += 1

    return { text: e.text }
  })

  await $.prompt.submit({ text: 'fai qualcosa', wait: false, origin: person })

  expect(calls).toBe(1)
  expect(toasts).toEqual(['Effort: scelta non riuscita, resta quello della sessione'])
})

test('/effort-auto switches to confirm mode and back', async ($, on) => {
  mock.store(on)
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('command.register', () => ({ value: { command: 'effort-auto' } }))

  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const origin = { kind: 'composer' } as const
  const presentation = { isFullscreen: false, columns: 80 }
  const run = (args: string) =>
    $.command.run({ command: 'effort-auto', args, origin, presentation } as never)

  expect((await run('')).text).toMatch(/modalità conferma/)
  expect((await run('')).text).toMatch(/modalità automatica/)
  expect((await run('conferma')).text).toMatch(/modalità conferma/)
  expect((await run('boh')).text).toMatch(/Uso: \/effort-auto/)
})

// Answers the dialog the way a person would: by the question's own text.
const confirmed = (
  $: Parameters<TestBody>[0],
  on: Parameters<TestBody>[1],
  answers: { first: string; second?: string } | 'dismissed',
  // Where the session draws; `unknown`: an engine that cannot say.
  surfaces: readonly RenderSurface[] | 'unknown' = ['terminal'],
) => {
  const questions: string[] = []
  const toasts: string[] = []
  const sent: string[] = []

  mock.store(on, { mode: 'confirm' })
  on('session.surfaces', () => {
    if (surfaces === 'unknown') {
      throw new Error('this engine names no surfaces')
    }

    return { value: surfaces }
  })
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () =>
    answer({ modifies: true, effort: 'high', reason: 'tocca più file' }),
  )
  on('ui.toast', (_, e) => {
    toasts.push(e.text)

    return { value: undefined }
  })
  on('prompt.submit', (_, e) => {
    sent.push(e.text)

    return { text: e.text }
  })
  on('tool.call', { tool: 'AskUserQuestion' }, (_, e) => {
    const question = e.questions[0]?.question ?? ''
    questions.push(question)

    if (answers === 'dismissed') {
      return { deny: 'dismissed' }
    }

    const pick = questions.length === 1 ? answers.first : (answers.second ?? '')

    return { result: { answers: { [question]: pick } } } as never
  })

  return { $, questions, toasts, sent }
}

test('confirm mode: Parti starts with the proposed effort', async ($, on) => {
  const run = confirmed($, on, { first: 'Parti' })

  await $.prompt.submit({ text: 'sistema i test', wait: false, origin: person })

  expect(run.questions).toEqual(['Effort proposto: high, tocca più file. Parti?'])
  expect(run.toasts).toEqual(['Effort high: tocca più file'])
})

test('confirm mode: Cambia asks for a level and starts with it', async ($, on) => {
  const run = confirmed($, on, { first: 'Cambia', second: 'xhigh' })

  await $.prompt.submit({ text: 'sistema i test', wait: false, origin: person })

  expect(run.questions).toEqual([
    'Effort proposto: high, tocca più file. Parti?',
    'Con quale effort parto?',
  ])
  expect(run.toasts).toEqual(['Effort xhigh: scelto da te'])
})

test('confirm mode: closing the dialog starts as proposed', async ($, on) => {
  const run = confirmed($, on, 'dismissed')

  await $.prompt.submit({ text: 'sistema i test', wait: false, origin: person })

  expect(run.toasts).toEqual(['Effort high: tocca più file'])
})

// ---- Confirm mode asks only where someone can answer: typed at a terminal's keyboard.

const AFAR: readonly (readonly [string, PromptOrigin])[] = [
  ['a program driving the session', { kind: 'sdk' }],
  ['Remote Control on a phone or the web', { kind: 'bridge' }],
  ['a source the engine cannot name', { kind: 'unclassified' }],
  ['a plugin speaking as the person', { kind: 'plugin', name: 'altro', asUser: true }],
]

for (const [who, origin] of AFAR) {
  test(`confirm mode: a prompt from ${who} is not asked about, and starts as proposed`, async ($, on) => {
    // A dialog here would never be answered: `Cambia` proves it was not even asked.
    const run = confirmed($, on, { first: 'Cambia', second: 'low' }, ['terminal', 'desktop'])

    await $.prompt.submit({ text: 'sistema i test', wait: false, origin })

    expect(run.questions).toEqual([])
    expect(run.sent).toEqual(['sistema i test'])
    expect(run.toasts).toEqual(['Effort high: tocca più file'])
  })
}

for (const surfaces of [['desktop'], ['mobile'], ['desktop', 'mobile'], [], 'unknown'] as const) {
  const where = surfaces === 'unknown' ? 'an engine that names no surfaces' : `[${surfaces.join(', ')}] attached`

  test(`confirm mode with no terminal (${where}): no question, the prompt starts as proposed`, async ($, on) => {
    // Under an app the engine stamps a prompt relayed from afar as the person's own.
    const run = confirmed($, on, { first: 'Cambia', second: 'low' }, surfaces)

    await $.prompt.submit({ text: 'sistema i test', wait: false, origin: person })

    expect(run.questions).toEqual([])
    expect(run.sent).toEqual(['sistema i test'])
    expect(run.toasts).toEqual(['Effort high: tocca più file'])
  })
}

test('prompts that are not the person\'s own words keep the session effort', async ($, on) => {
  let judged = 0

  mock.store(on)
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () => {
    judged += 1

    return answer({ modifies: false, effort: 'low', reason: 'x' })
  })
  on('prompt.submit', (_, e) => ({ text: e.text }))

  const base = { text: 'fai', wait: false, origin: person }

  // A peer session, a slash command, a system message, a prompt typed into a running turn.
  await $.prompt.submit({ ...base, origin: { kind: 'peer' } })
  await $.prompt.submit({ ...base, command: { name: 'compact', args: '' } })
  await $.prompt.submit({ ...base, isMeta: true })
  await $.prompt.submit({ ...base, turnId: 't1' })
  await $.prompt.submit({ ...base, text: '   ' })

  expect(judged).toBe(0)

  await $.prompt.submit(base)

  expect(judged).toBe(1)
})
