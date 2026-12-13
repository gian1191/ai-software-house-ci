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

type On = Parameters<TestBody>[1]

// How the session was opened, as the engine tells a mod: the launch variable, the settings whoever
// opened it passed for this session alone (`flag`), and the ones saved in the person's files.
// `unreadable`: an engine that will not say.
type Opening =
  | { variable?: string; flag?: Record<string, unknown>; saved?: Record<string, unknown> }
  | 'unreadable'

// Where the session draws; `unknown`: an engine that cannot say.
type Surfaces = readonly RenderSurface[] | 'unknown'

const TERMINAL: Surfaces = ['terminal']

// A session at a terminal with no effort chosen for it, unless told otherwise.
const opened = (on: On, how: () => Opening = () => ({}), surfaces: Surfaces = TERMINAL) => {
  on('session.surfaces', () => {
    if (surfaces === 'unknown') {
      throw new Error('this engine names no surfaces')
    }

    return { value: surfaces }
  })
  on('env.get', (_, e) => {
    const now = how()

    if (now === 'unreadable') {
      throw new Error('this engine reads no variable')
    }

    return { value: e.name === 'CLAUDE_CODE_EFFORT_LEVEL' ? now.variable : undefined }
  })
  on('settings.read', (_, e) => {
    const now = how()

    if (now === 'unreadable') {
      throw new Error('this engine reads no settings')
    }

    return { value: e.source === 'flag' ? (now.flag ?? {}) : { ...now.saved, ...now.flag } }
  })
}

test('auto mode: the turn starts with the effort Haiku picked, and a toast says why', async ($, on) => {
  const toasts: string[] = []
  const efforts: unknown[] = []
  let asked: { model?: string; effort?: string } = {}

  mock.store(on)
  opened(on)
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
  opened(on)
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
  opened(on)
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
  opened(on)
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
  opened(on)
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
  // At a terminal the mod does choose: nothing more to say.
  expect((await run('auto')).text).not.toMatch(/solo alzare/)
})

for (const surfaces of [['desktop'], [], 'unknown'] as const) {
  test(`/effort-auto away from a terminal (${surfaces === 'unknown' ? 'unknown' : `[${surfaces.join(', ')}]`}) says it can only raise there, and asks nothing`, async ($, on) => {
    mock.store(on)
    opened(on, undefined, surfaces)
    on('session.start', (_, e) => ({ cwd: e.cwd }))
    on('command.register', () => ({ value: { command: 'effort-auto' } }))

    await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

    const origin = { kind: 'composer' } as const
    const presentation = { isFullscreen: false, columns: 80 }
    const run = (args: string) =>
      $.command.run({ command: 'effort-auto', args, origin, presentation } as never)

    expect((await run('conferma')).text).toMatch(/modalità conferma.*solo alzare.*non lo abbasso mai.*non chiedo conferma/)
    expect((await run('auto')).text).toMatch(/modalità automatica.*solo alzare.*non lo abbasso mai/)
  })
}

// Answers the dialog the way a person would: by the question's own text.
const confirmed = (
  $: Parameters<TestBody>[0],
  on: Parameters<TestBody>[1],
  answers: { first: string; second?: string } | 'dismissed',
  surfaces: Surfaces = TERMINAL,
) => {
  const questions: string[] = []
  const toasts: string[] = []
  const sent: string[] = []
  const seen = { judged: 0 }

  mock.store(on, { mode: 'confirm' })
  opened(on, undefined, surfaces)
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () => {
    seen.judged += 1

    return answer({ modifies: true, effort: 'high', reason: 'tocca più file' })
  })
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

  return { $, questions, toasts, sent, seen }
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

// ---- Away from a terminal the session's effort is a floor: the mod may raise it, never lower it.

// Every place a session draws that is no terminal, and the two where it cannot be known.
const NO_TERMINAL: readonly (readonly [string, Surfaces])[] = [
  ['the desktop app', ['desktop']],
  ['a phone', ['mobile']],
  ['VS Code', ['vscode']],
  ['the app and a phone', ['desktop', 'mobile']],
  ['no surface at all (claude -p, the Agent SDK)', []],
  ['an engine that names no surfaces', 'unknown'],
]

for (const [where, surfaces] of NO_TERMINAL) {
  test(`confirm mode under ${where}: no question is asked, and the prompt goes as it is`, async ($, on) => {
    // Under an app the engine stamps a prompt relayed from afar as the person's own: a dialog
    // there could wait for ever. `Cambia` to `low` proves it was not even asked.
    const run = confirmed($, on, { first: 'Cambia', second: 'low' }, surfaces)

    await $.prompt.submit({ text: 'sistema i test', wait: false, origin: person })

    expect(run.questions).toEqual([])
    expect(run.seen.judged).toBe(1)
    expect(run.sent).toEqual(['sistema i test'])
    // Nothing is said before the turn's first step shows the session's own effort.
    expect(run.toasts).toEqual([])
  })
}

// ---- Only the person's own typed message is judged; a session opened with its effort keeps it.

// A session whose own effort is `high`, with Haiku ready to say `low` (`seen.pick` says another):
// what was judged, said and sent, and the effort each step of the main loop went out with.
const lowering = (
  $: Parameters<TestBody>[0],
  on: On,
  how?: () => Opening,
  surfaces: Surfaces = TERMINAL,
) => {
  const seen = {
    judged: 0,
    toasts: [] as string[],
    sent: [] as string[],
    efforts: [] as unknown[],
    pick: 'low' as string,
    drop: false,
  }

  mock.store(on)
  opened(on, how, surfaces)
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () => {
    seen.judged += 1

    return answer({ modifies: false, effort: seen.pick, reason: 'domanda veloce' })
  })
  on('ui.toast', (_, e) => {
    seen.toasts.push(e.text)

    return { value: undefined }
  })
  on('prompt.submit', (_, e) => {
    seen.sent.push(e.text)

    return seen.drop ? { drop: 'no' } : { text: e.text }
  })
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
  on('turn.step', async function* (_, e) {
    seen.efforts.push(e.effort)

    return {
      turnId: e.turnId,
      index: e.index,
      answer: '',
      toolUses: [],
      stopReason: 'end_turn' as const,
      usage: null,
    }
  })
  on('turn.complete', () => ({ text: '' }))

  // One whole turn of the main loop, two steps long, as the session's own effort asks for it:
  // `high` unless told; `null` for a session that sends none. `agentId`: a subagent's turn.
  const turn = async (turnId: string, own: unknown = 'high', agentId?: string) => {
    const step = {
      turnId,
      model: 'm',
      messageCount: 1,
      ...(own === null ? {} : { effort: own as 'high' }),
      ...(agentId === undefined ? {} : { agentId }),
    }

    await $.turn.start({ text: '', turnId, ...(agentId === undefined ? {} : { agentId }) })
    for await (const _ of $.turn.step({ ...step, index: 0 })) void _
    for await (const _ of $.turn.step({ ...step, index: 1 })) void _
    await $.turn.complete({
      turnId,
      answer: '',
      durationMs: 1,
      isAborted: false,
      reason: 'answer',
      ...(agentId === undefined ? {} : { agentId }),
    })
  }

  return { seen, turn }
}

const HAS_ITS_OWN = (level: string) => `Effort: questa sessione ha già il suo (${level}), non lo cambio`

test('the person\'s own typed message is judged, and its turn goes out with the effort chosen', async ($, on) => {
  const { seen, turn } = lowering($, on)

  await $.prompt.submit({ text: 'cosa fa git rebase?', wait: false, origin: person })
  await turn('t1')

  expect(seen.judged).toBe(1)
  expect(seen.toasts).toEqual(['Effort low: domanda veloce'])
  expect(seen.efforts).toEqual(['low', 'low'])
})

test('at a terminal with the app or a phone attached too, the person\'s typed message is still judged', async ($, on) => {
  const { seen, turn } = lowering($, on, undefined, ['terminal', 'desktop', 'mobile'])

  await $.prompt.submit({ text: 'cosa fa git rebase?', wait: false, origin: person })
  await turn('t1')

  expect(seen.judged).toBe(1)
  expect(seen.efforts).toEqual(['low', 'low'])
})

for (const [where, surfaces] of NO_TERMINAL) {
  test(`under ${where} a message Haiku would run lower is never lowered: the session effort stays, and a toast says so`, async ($, on) => {
    const { seen, turn } = lowering($, on, undefined, surfaces)

    await $.prompt.submit({ text: 'cosa fa git rebase?', wait: false, origin: person })
    await turn('t1')
    seen.pick = 'medium'
    await $.prompt.submit({ text: 'e git merge?', wait: false, origin: person })
    await turn('t2')

    expect(seen.judged).toBe(2)
    expect(seen.sent).toEqual(['cosa fa git rebase?', 'e git merge?'])
    expect(seen.efforts).toEqual(['high', 'high', 'high', 'high'])
    expect(seen.toasts).toEqual([
      'Effort: resta high, quello della sessione (per questo messaggio bastava low)',
      'Effort: resta high, quello della sessione (per questo messaggio bastava medium)',
    ])
  })

  test(`under ${where} a message that deserves more is raised for its own turn alone, and a toast says from where`, async ($, on) => {
    const { seen, turn } = lowering($, on, undefined, surfaces)

    seen.pick = 'xhigh'
    await $.prompt.submit({ text: 'migra il database', wait: false, origin: person })
    await turn('t1')
    // The turn after, nobody's choice: back to the session's own.
    await turn('t2')

    expect(seen.judged).toBe(1)
    expect(seen.efforts).toEqual(['xhigh', 'xhigh', 'high', 'high'])
    expect(seen.toasts).toEqual([
      'Effort xhigh: domanda veloce (alzato da high, solo per questo messaggio)',
    ])
  })
}

// What the desktop app does, as seen on the Mac on 13/12/2026: a project thread runs with the
// effort it was asked for and nothing a mod can read at the prompt says so (no variable, no
// setting); a session of the Code tab is launched with `--effort`, which shows there neither.
// Both get the wake of a message written in the project stamped `composer`. The one place the
// session's effort shows is each step as it arrives: there the mod takes it as a floor.
const OPENED_BY_THE_APP: readonly (readonly [string, Opening])[] = [
  ['a project thread on the Mac that asked for high', {}],
  ['a Code tab session launched with --effort high', {}],
  ['a Code tab session whose effort was changed in the app', { flag: { effortLevel: 'xhigh' } }],
  ['an app session with a saved default of low', { saved: { effortLevel: 'low' } }],
]

for (const [what, opening] of OPENED_BY_THE_APP) {
  test(`${what} is never lowered, and the coordinator's relay is not even judged`, async ($, on) => {
    const { seen, turn } = lowering($, on, () => opening, ['desktop'])

    await $.prompt.submit({ text: '<wake reason="mention">cosa fa git rebase?</wake>', wait: false, origin: person })
    await turn('t1')
    // The coordinator's relay to the thread, as the app stamps it.
    await $.prompt.submit({ text: 'continua', wait: false, origin: { kind: 'projects-relay' } })
    await turn('t2')

    expect(seen.judged).toBe(1)
    expect(seen.toasts).toEqual([
      'Effort: resta high, quello della sessione (per questo messaggio bastava low)',
    ])
    expect(seen.efforts).toEqual(['high', 'high', 'high', 'high'])
  })
}

test('a choice made at the terminal and still waiting for its turn cannot lower once the session shows no terminal', async ($, on) => {
  let surfaces: readonly RenderSurface[] = ['terminal']
  const efforts: unknown[] = []
  let judged = 0

  mock.store(on)
  on('env.get', () => ({ value: undefined }))
  on('settings.read', () => ({ value: {} }))
  on('session.surfaces', () => ({ value: surfaces }))
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () => {
    judged += 1

    return answer({ modifies: false, effort: 'low', reason: 'domanda veloce' })
  })
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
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

  // Judged at the terminal, but its turn has not run when the terminal is gone: the `low` picked
  // there, free to lower, must not fall on a turn of a session that may only be raised.
  await $.prompt.submit({ text: 'uno', wait: false, origin: person })
  surfaces = ['desktop']
  await $.prompt.submit({ text: 'due', wait: false, origin: person })
  await $.turn.start({ text: 'due', turnId: 't2' })
  for await (const _ of $.turn.step({ turnId: 't2', model: 'm', messageCount: 1, effort: 'high', index: 0 })) void _

  expect(judged).toBe(2)
  expect(efforts).toEqual(['high'])
})

// Every origin but the person's own Enter: the automatic commands, and whatever comes from afar.
const NOT_TYPED: readonly (readonly [string, PromptOrigin])[] = [
  ['an automatic command (claude -p, the Agent SDK)', { kind: 'sdk' }],
  ['Remote Control on a phone or the web', { kind: 'bridge' }],
  ['a source the engine cannot name', { kind: 'unclassified' }],
  ['a plugin speaking as the person', { kind: 'plugin', name: 'altro', asUser: true }],
  ['a plugin under its own name', { kind: 'plugin', name: 'altro' }],
  ['another Claude session', { kind: 'peer' }],
  ['another session\'s SendMessage', { kind: 'peer-send-message' }],
  ['a relay to this session', { kind: 'projects-relay' }],
  ['a coordinating session', { kind: 'coordinator' }],
  ['a channel (Slack, Telegram)', { kind: 'channel', server: 'telegram' }],
  ['a scheduled task', { kind: 'scheduled-trigger' }],
  ['a background task\'s notification', { kind: 'task-notification' }],
  ['an observer agent', { kind: 'observer' }],
  ['an observer\'s digest', { kind: 'observer-activity' }],
  ['a follow-up the engine sends by itself', { kind: 'auto-continuation' }],
  ['a ping from Slack', { kind: 'slack-ping' }],
]

for (const [who, origin] of NOT_TYPED) {
  test(`a prompt from ${who} keeps the session effort: no call to Haiku, no toast, no rewrite`, async ($, on) => {
    const { seen, turn } = lowering($, on)

    await $.prompt.submit({ text: 'sistema i test', wait: false, origin })
    await turn('t1')

    expect(seen.judged).toBe(0)
    expect(seen.toasts).toEqual([])
    expect(seen.sent).toEqual(['sistema i test'])
    expect(seen.efforts).toEqual(['high', 'high'])
  })
}

test('a prompt with no origin at all keeps the session effort', async ($, on) => {
  const { seen, turn } = lowering($, on)

  await $.prompt.submit({ text: 'sistema i test', wait: false } as never)
  await turn('t1')

  expect(seen.judged).toBe(0)
  expect(seen.efforts).toEqual(['high', 'high'])
})

for (const [who, origin] of NOT_TYPED.slice(0, 4)) {
  test(`confirm mode: a prompt from ${who} is neither asked about nor judged`, async ($, on) => {
    // A dialog here would never be answered: `Cambia` proves it was not even asked.
    const run = confirmed($, on, { first: 'Cambia', second: 'low' }, ['terminal', 'desktop'])

    await $.prompt.submit({ text: 'sistema i test', wait: false, origin })

    expect(run.questions).toEqual([])
    expect(run.seen.judged).toBe(0)
    expect(run.sent).toEqual(['sistema i test'])
    expect(run.toasts).toEqual([])
  })
}

// At a terminal, whoever opens the session may choose its effort where a mod can read it: the
// launch variable, or the settings passed for this session alone (`--settings`).
const CHOSEN_AT_OPEN: readonly (readonly [string, Opening, string])[] = [
  ['the launch variable', { variable: 'high' }, 'high'],
  ['the launch variable, with spaces around', { variable: ' xhigh\n' }, 'xhigh'],
  ['the launch variable set to send none', { variable: 'unset' }, 'unset'],
  ['the settings passed for this session (the app, a project thread)', { flag: { effortLevel: 'high' } }, 'high'],
  ['the session\'s settings over a saved default', { flag: { effortLevel: 'max' }, saved: { effortLevel: 'low' } }, 'max'],
  ['both, the variable named first', { variable: 'medium', flag: { effortLevel: 'high' } }, 'medium'],
]

for (const [how, opening, level] of CHOSEN_AT_OPEN) {
  test(`a session opened with its effort chosen by ${how} keeps it, and says so once`, async ($, on) => {
    const { seen, turn } = lowering($, on, () => opening)

    await $.prompt.submit({ text: 'cosa fa git rebase?', wait: false, origin: person })
    await turn('t1')
    await $.prompt.submit({ text: 'e git merge?', wait: false, origin: person })
    await turn('t2')

    expect(seen.judged).toBe(0)
    expect(seen.sent).toEqual(['cosa fa git rebase?', 'e git merge?'])
    expect(seen.efforts).toEqual(['high', 'high', 'high', 'high'])
    expect(seen.toasts).toEqual([HAS_ITS_OWN(level)])
  })
}

// What is not a choice made for this session: the person's saved default, an empty value.
const NOT_CHOSEN: readonly (readonly [string, Opening])[] = [
  ['an effort saved in the person\'s settings files', { saved: { effortLevel: 'xhigh' } }],
  ['a blank launch variable', { variable: '  ' }],
  ['an empty level in the session\'s settings', { flag: { effortLevel: '' } }],
  ['a level cleared in the session\'s settings', { flag: { effortLevel: null } }],
  ['a level that is no text', { flag: { effortLevel: 3 } }],
  ['session settings that name no effort', { flag: { model: 'opus' } }],
]

for (const [what, opening] of NOT_CHOSEN) {
  test(`${what} is not an effort chosen at open: the person's message is judged`, async ($, on) => {
    const { seen, turn } = lowering($, on, () => opening)

    await $.prompt.submit({ text: 'cosa fa git rebase?', wait: false, origin: person })
    await turn('t1')

    expect(seen.judged).toBe(1)
    expect(seen.toasts).toEqual(['Effort low: domanda veloce'])
    expect(seen.efforts).toEqual(['low', 'low'])
  })
}

test('an engine that will not say how the session was opened: the effort is left alone', async ($, on) => {
  const { seen, turn } = lowering($, on, () => 'unreadable')

  await $.prompt.submit({ text: 'cosa fa git rebase?', wait: false, origin: person })
  await turn('t1')
  await $.prompt.submit({ text: 'e git merge?', wait: false, origin: person })
  await turn('t2')

  expect(seen.judged).toBe(0)
  expect(seen.efforts).toEqual(['high', 'high', 'high', 'high'])
  expect(seen.toasts).toEqual(['Effort: non so se questa sessione ha già il suo, non lo cambio'])
})

test('an effort chosen for the session later on is kept from then, and judged again once cleared', async ($, on) => {
  let opening: Opening = {}
  const { seen, turn } = lowering($, on, () => opening)

  // Judged, but its turn has not run when the app sets the session's effort.
  await $.prompt.submit({ text: 'uno', wait: false, origin: person })
  expect(seen.judged).toBe(1)

  opening = { flag: { effortLevel: 'high' } }
  await $.prompt.submit({ text: 'due', wait: false, origin: person })
  await turn('t2')

  // The choice made for `uno` does not fall on a turn of the session that now has its own.
  expect(seen.judged).toBe(1)
  expect(seen.efforts).toEqual(['high', 'high'])

  opening = { flag: { effortLevel: 'xhigh' } }
  await $.prompt.submit({ text: 'tre', wait: false, origin: person })
  await turn('t3')

  expect(seen.judged).toBe(1)
  expect(seen.efforts).toEqual(['high', 'high', 'high', 'high'])

  opening = { flag: { effortLevel: null } }
  await $.prompt.submit({ text: 'quattro', wait: false, origin: person })
  await turn('t4')

  expect(seen.judged).toBe(2)
  expect(seen.efforts).toEqual(['high', 'high', 'high', 'high', 'low', 'low'])

  opening = { flag: { effortLevel: 'xhigh' } }
  await $.prompt.submit({ text: 'cinque', wait: false, origin: person })

  expect(seen.toasts).toEqual([
    'Effort low: domanda veloce',
    HAS_ITS_OWN('high'),
    HAS_ITS_OWN('xhigh'),
    'Effort low: domanda veloce',
    HAS_ITS_OWN('xhigh'),
  ])
})

test('confirm mode in a session opened with its effort: no question, no call to Haiku', async ($, on) => {
  const questions: string[] = []
  let judged = 0

  mock.store(on, { mode: 'confirm' })
  opened(on, () => ({ flag: { effortLevel: 'high' } }))
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () => {
    judged += 1

    return answer({ modifies: false, effort: 'low', reason: 'x' })
  })
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('tool.call', { tool: 'AskUserQuestion' }, (_, e) => {
    questions.push(e.questions[0]?.question ?? '')

    return { deny: 'dismissed' }
  })

  await $.prompt.submit({ text: 'sistema i test', wait: false, origin: person })

  expect(questions).toEqual([])
  expect(judged).toBe(0)
})

test('a turn that started while Haiku was asked is somebody else\'s: the choice waits for the person\'s turn', async ($, on) => {
  const efforts: unknown[] = []

  mock.store(on)
  opened(on)
  on('session.messages', () => ({ value: [] }))
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
  on('model.complete', async () => {
    // A schedule fires while the person's prompt is still being judged: its turn starts first.
    // It hands part of its work to a subagent, whose own turn is not the main loop's.
    await $.turn.start({ text: 'giro a orario', turnId: 'altro' })
    await $.turn.start({ text: 'cerca', turnId: 'sotto', agentId: 'a1' })

    return answer({ modifies: false, effort: 'low', reason: 'domanda veloce' })
  })
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('turn.step', async function* (_, e) {
    efforts.push(`${e.turnId}:${e.effort}`)

    return {
      turnId: e.turnId,
      index: e.index,
      answer: '',
      toolUses: [],
      stopReason: 'end_turn' as const,
      usage: null,
    }
  })
  on('turn.complete', () => ({ text: '' }))

  await $.prompt.submit({ text: 'cosa fa git rebase?', wait: false, origin: person })

  const step = { model: 'm', messageCount: 1, effort: 'high' as const }
  const done = { answer: '', durationMs: 1, isAborted: false, reason: 'answer' as const }

  for await (const _ of $.turn.step({ ...step, turnId: 'altro', index: 0 })) void _
  for await (const _ of $.turn.step({ ...step, turnId: 'altro', index: 1 })) void _
  await $.turn.complete({ ...done, turnId: 'altro' })

  await $.turn.start({ text: 'cosa fa git rebase?', turnId: 'mio' })
  for await (const _ of $.turn.step({ ...step, turnId: 'mio', index: 0 })) void _
  await $.turn.complete({ ...done, turnId: 'mio' })

  // The turn after the person's is nobody's choice again.
  await $.turn.start({ text: '', turnId: 'dopo' })
  for await (const _ of $.turn.step({ ...step, turnId: 'dopo', index: 0 })) void _

  expect(efforts).toEqual(['altro:high', 'altro:high', 'mio:low', 'dopo:high'])
})

test('prompts that are not the person\'s own words keep the session effort', async ($, on) => {
  let judged = 0

  mock.store(on)
  opened(on)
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

// ---- Away from a terminal: the higher of the session's effort and Haiku's pick, nothing else.

const APP: Surfaces = ['desktop']
const SESSION_LEVELS = ['low', 'medium', 'high', 'xhigh', 'max'] as const
const PICKS = ['low', 'medium', 'high', 'xhigh'] as const

for (const own of SESSION_LEVELS) {
  for (const pick of PICKS) {
    const higher = SESSION_LEVELS.indexOf(pick) > SESSION_LEVELS.indexOf(own) ? pick : own

    test(`in the app a session at ${own} with a message judged ${pick} goes out at ${higher}: never under ${own}`, async ($, on) => {
      const { seen, turn } = lowering($, on, undefined, APP)

      seen.pick = pick
      await $.prompt.submit({ text: 'fai', wait: false, origin: person })
      await turn('t1', own)

      expect(seen.judged).toBe(1)
      expect(seen.efforts).toEqual([higher, higher])
      expect(seen.toasts).toHaveLength(1)
    })
  }
}

// A session whose effort is no level this mod can place: there is nothing to compare, so nothing is touched.
const NO_LEVEL: readonly (readonly [string, unknown])[] = [
  ['that sends no effort', null],
  ['whose effort is a number', 12000],
  ['whose effort is a name this mod does not know', 'ultra'],
  ['whose effort is an empty name', ''],
]

for (const [what, own] of NO_LEVEL) {
  test(`in the app a session ${what} is left as it is, and from then Haiku is not asked`, async ($, on) => {
    const { seen, turn } = lowering($, on, undefined, APP)

    seen.pick = 'xhigh'
    await $.prompt.submit({ text: 'uno', wait: false, origin: person })
    await turn('t1', own)
    await $.prompt.submit({ text: 'due', wait: false, origin: person })
    await turn('t2', own)
    await $.prompt.submit({ text: 'tre', wait: false, origin: person })
    await turn('t3', own)

    const sent = own === null ? undefined : own

    expect(seen.judged).toBe(1)
    expect(seen.efforts).toEqual([sent, sent, sent, sent, sent, sent])
    // Said at the first turn's step, and once more where Haiku was not asked: not at every prompt.
    expect(seen.toasts).toEqual([
      'Effort: non riesco a leggere quello della sessione, non lo cambio',
      'Effort: non riesco a leggere quello della sessione, non lo cambio',
    ])
  })
}

for (const top of ['xhigh', 'max'] as const) {
  test(`in the app a session already at ${top} has nothing to raise: Haiku is asked once, then not again, and it is said once`, async ($, on) => {
    const { seen, turn } = lowering($, on, undefined, APP)

    seen.pick = 'xhigh'
    await $.prompt.submit({ text: 'uno', wait: false, origin: person })
    await turn('t1', top)
    await $.prompt.submit({ text: 'due', wait: false, origin: person })
    await turn('t2', top)
    await $.prompt.submit({ text: 'tre', wait: false, origin: person })
    await turn('t3', top)

    expect(seen.judged).toBe(1)
    expect(seen.efforts).toEqual([top, top, top, top, top, top])
    expect(seen.toasts).toEqual([
      top === 'xhigh'
        ? 'Effort xhigh: domanda veloce (è già quello della sessione)'
        : 'Effort: resta max, quello della sessione (per questo messaggio bastava xhigh)',
      `Effort: la sessione è già a ${top}, non c'è niente da alzare`,
    ])
  })
}

test('in the app, once the menu comes down from the top the next step shows it, and Haiku is asked again from the message after', async ($, on) => {
  const { seen, turn } = lowering($, on, undefined, APP)

  seen.pick = 'high'
  await $.prompt.submit({ text: 'uno', wait: false, origin: person })
  await turn('t1', 'xhigh')
  // The person sets the menu to low. The mod last saw xhigh: this message is not judged, and
  // goes at the menu's low. It is not lowered by the mod, and not raised either.
  await $.prompt.submit({ text: 'due', wait: false, origin: person })
  await turn('t2', 'low')
  await $.prompt.submit({ text: 'tre', wait: false, origin: person })
  await turn('t3', 'low')

  expect(seen.judged).toBe(2)
  expect(seen.efforts).toEqual(['xhigh', 'xhigh', 'low', 'low', 'high', 'high'])
  expect(seen.toasts).toEqual([
    'Effort: resta xhigh, quello della sessione (per questo messaggio bastava high)',
    "Effort: la sessione è già a xhigh, non c'è niente da alzare",
    'Effort high: domanda veloce (alzato da low, solo per questo messaggio)',
  ])
})

test('in the app the menu changed in the middle of a turn is followed step by step: each step is the higher of the two', async ($, on) => {
  const efforts: unknown[] = []
  const toasts: string[] = []

  mock.store(on)
  opened(on, undefined, APP)
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () => answer({ modifies: true, effort: 'high', reason: 'tocca più file' }))
  on('ui.toast', (_, e) => {
    toasts.push(e.text)

    return { value: undefined }
  })
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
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

  await $.prompt.submit({ text: 'sistema i test', wait: false, origin: person })
  await $.turn.start({ text: 'sistema i test', turnId: 't1' })

  const step = { turnId: 't1', model: 'm', messageCount: 1 }
  const menu = ['medium', 'max', 'low', 'xhigh', undefined, 'high'] as const
  let index = 0

  for (const effort of menu) {
    for await (const _ of $.turn.step({ ...step, index: index++, ...(effort === undefined ? {} : { effort }) })) void _
  }

  expect(efforts).toEqual(['high', 'max', 'high', 'xhigh', undefined, 'high'])
  // One toast a turn, at its first step.
  expect(toasts).toEqual(['Effort high: tocca più file (alzato da medium, solo per questo messaggio)'])
})

test('in the app a subagent keeps its own effort, lower than the pick too, and is not taken for the session', async ($, on) => {
  const { seen, turn } = lowering($, on, undefined, APP)

  seen.pick = 'xhigh'
  await $.prompt.submit({ text: 'migra il database', wait: false, origin: person })
  // The subagent's steps come first, at max: they are not the session's effort.
  await turn('sotto', 'max', 'a1')
  await turn('t1', 'medium')
  await turn('sotto2', 'low', 'a2')
  await $.prompt.submit({ text: 'ancora', wait: false, origin: person })
  await turn('t2', 'medium')

  // Had the subagent's max been taken for the session's, the second message would not be judged.
  expect(seen.judged).toBe(2)
  expect(seen.efforts).toEqual(['max', 'max', 'xhigh', 'xhigh', 'low', 'low', 'xhigh', 'xhigh'])
})

for (const [what, opening] of [
  ['with its effort fixed by the launch variable', { variable: 'medium' }],
  ['with the launch variable set to send none', { variable: 'unset' }],
  ['on an engine that will not say how it was opened', 'unreadable'],
] as readonly (readonly [string, Opening])[]) {
  test(`in the app a session ${what} is not raised either: no call to Haiku, no toast`, async ($, on) => {
    const { seen, turn } = lowering($, on, () => opening, APP)

    seen.pick = 'xhigh'
    await $.prompt.submit({ text: 'migra il database', wait: false, origin: person })
    await turn('t1', 'medium')

    expect(seen.judged).toBe(0)
    expect(seen.toasts).toEqual([])
    expect(seen.efforts).toEqual(['medium', 'medium'])
  })
}

test('in the app the menu shows in the session settings, and that is a floor, not a lock: the message is still raised', async ($, on) => {
  // At a terminal the same settings mean an effort chosen at open, which is left alone.
  const { seen, turn } = lowering($, on, () => ({ flag: { effortLevel: 'medium' } }), APP)

  seen.pick = 'xhigh'
  await $.prompt.submit({ text: 'migra il database', wait: false, origin: person })
  await turn('t1', 'medium')

  expect(seen.judged).toBe(1)
  expect(seen.efforts).toEqual(['xhigh', 'xhigh'])
})

for (const [who, origin] of NOT_TYPED) {
  test(`in the app a prompt from ${who} is not judged, so not raised either`, async ($, on) => {
    const { seen, turn } = lowering($, on, undefined, APP)

    seen.pick = 'xhigh'
    await $.prompt.submit({ text: 'sistema i test', wait: false, origin })
    await turn('t1', 'medium')

    expect(seen.judged).toBe(0)
    expect(seen.toasts).toEqual([])
    expect(seen.efforts).toEqual(['medium', 'medium'])
  })
}

test('in the app a slash command, a system message, a prompt typed into a running turn and an empty one are not judged', async ($, on) => {
  const { seen, turn } = lowering($, on, undefined, APP)
  const base = { text: 'fai', wait: false, origin: person }

  seen.pick = 'xhigh'
  await $.prompt.submit({ ...base, command: { name: 'compact', args: '' } })
  await $.prompt.submit({ ...base, isMeta: true })
  await $.prompt.submit({ ...base, turnId: 't0' })
  await $.prompt.submit({ ...base, text: '   ' })
  await turn('t1', 'medium')

  expect(seen.judged).toBe(0)
  expect(seen.efforts).toEqual(['medium', 'medium'])
})

test('in the app a failed Haiku call leaves the session effort alone, and says so', async ($, on) => {
  const { seen, turn } = lowering($, on, undefined, APP)

  // No level: the answer is refused, as when Haiku does not answer in time.
  seen.pick = 'boh'
  await $.prompt.submit({ text: 'fai', wait: false, origin: person })
  await turn('t1', 'medium')

  expect(seen.efforts).toEqual(['medium', 'medium'])
  expect(seen.toasts).toEqual(['Effort: scelta non riuscita, resta quello della sessione'])
})

test('in the app a prompt another mod dropped raises nothing: its choice does not fall on the next turn', async ($, on) => {
  const { seen, turn } = lowering($, on, undefined, APP)

  seen.pick = 'xhigh'
  seen.drop = true
  await $.prompt.submit({ text: 'migra il database', wait: false, origin: person })
  await turn('t1', 'medium')

  expect(seen.judged).toBe(1)
  expect(seen.efforts).toEqual(['medium', 'medium'])
  expect(seen.toasts).toEqual([])
})

test('in the app a raise waits for the person\'s own turn: a turn that started while Haiku was asked is not raised', async ($, on) => {
  const efforts: unknown[] = []

  mock.store(on)
  opened(on, undefined, APP)
  on('session.messages', () => ({ value: [] }))
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
  on('model.complete', async () => {
    // A schedule fires while the person's prompt is still being judged: its turn starts first.
    await $.turn.start({ text: 'giro a orario', turnId: 'altro' })

    return answer({ modifies: true, effort: 'xhigh', reason: 'migrazione dati' })
  })
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('turn.step', async function* (_, e) {
    efforts.push(`${e.turnId}:${e.effort}`)

    return {
      turnId: e.turnId,
      index: e.index,
      answer: '',
      toolUses: [],
      stopReason: 'end_turn' as const,
      usage: null,
    }
  })
  on('turn.complete', () => ({ text: '' }))

  await $.prompt.submit({ text: 'migra il database', wait: false, origin: person })

  const step = { model: 'm', messageCount: 1, effort: 'high' as const }
  const done = { answer: '', durationMs: 1, isAborted: false, reason: 'answer' as const }

  for await (const _ of $.turn.step({ ...step, turnId: 'altro', index: 0 })) void _
  await $.turn.complete({ ...done, turnId: 'altro' })
  await $.turn.start({ text: 'migra il database', turnId: 'mio' })
  for await (const _ of $.turn.step({ ...step, turnId: 'mio', index: 0 })) void _
  await $.turn.complete({ ...done, turnId: 'mio' })
  await $.turn.start({ text: '', turnId: 'dopo' })
  for await (const _ of $.turn.step({ ...step, turnId: 'dopo', index: 0 })) void _

  expect(efforts).toEqual(['altro:high', 'mio:xhigh', 'dopo:high'])
})

test('confirm mode in the app: nothing is asked, and the message is raised all the same', async ($, on) => {
  const efforts: unknown[] = []
  const run = confirmed($, on, { first: 'Cambia', second: 'low' }, APP)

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

  await $.prompt.submit({ text: 'sistema i test', wait: false, origin: person })
  for await (const _ of $.turn.step({ turnId: 't1', model: 'm', messageCount: 1, effort: 'medium', index: 0 })) void _

  expect(run.questions).toEqual([])
  expect(efforts).toEqual(['high'])
  expect(run.toasts).toEqual(['Effort high: tocca più file (alzato da medium, solo per questo messaggio)'])
})

test('back at a terminal the mod picks freely again: a choice made in the app does not hold it to raising', async ($, on) => {
  let surfaces: readonly RenderSurface[] = ['desktop']
  const efforts: unknown[] = []
  let pick = 'xhigh'

  mock.store(on)
  on('env.get', () => ({ value: undefined }))
  on('settings.read', () => ({ value: {} }))
  on('session.surfaces', () => ({ value: surfaces }))
  on('session.messages', () => ({ value: [] }))
  on('model.complete', () => answer({ modifies: false, effort: pick, reason: 'x' }))
  on('ui.toast', () => ({ value: undefined }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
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
  on('turn.complete', () => ({ text: '' }))

  const turn = async (turnId: string) => {
    await $.turn.start({ text: '', turnId })
    for await (const _ of $.turn.step({ turnId, model: 'm', messageCount: 1, effort: 'high', index: 0 })) void _
    await $.turn.complete({ turnId, answer: '', durationMs: 1, isAborted: false, reason: 'answer' })
  }

  await $.prompt.submit({ text: 'uno', wait: false, origin: person })
  await turn('t1')
  surfaces = ['terminal', 'desktop']
  pick = 'low'
  await $.prompt.submit({ text: 'due', wait: false, origin: person })
  await turn('t2')
  surfaces = ['desktop']
  await $.prompt.submit({ text: 'tre', wait: false, origin: person })
  await turn('t3')

  expect(efforts).toEqual(['xhigh', 'low', 'high'])
})

test('in the app a raise still waiting for its turn is dropped once the session shows an effort fixed at launch', async ($, on) => {
  let opening: Opening = {}
  const { seen, turn } = lowering($, on, () => opening, APP)

  // Judged xhigh, but its turn has not run when the launch variable shows.
  seen.pick = 'xhigh'
  await $.prompt.submit({ text: 'uno', wait: false, origin: person })
  opening = { variable: 'medium' }
  await $.prompt.submit({ text: 'due', wait: false, origin: person })
  await turn('t2', 'medium')

  expect(seen.judged).toBe(1)
  expect(seen.efforts).toEqual(['medium', 'medium'])
  expect(seen.toasts).toEqual([])
})
