import { expect, mock, test } from 'claude-code/testing'
import type { PromptOrigin, RenderSurface } from 'claude-code'
import type { TestBody } from 'claude-code/testing'

// The test runner's own timer: a real wait, which the mod's typings leave out.
declare const setTimeout: (run: () => void, ms: number) => unknown

const USAGE = {
  input_tokens: 1,
  output_tokens: 1,
  cache_read_input_tokens: 0,
  cache_creation_input_tokens: 0,
}

const reply = (body: unknown) => ({
  value: { isAnswered: true as const, text: JSON.stringify(body), usage: USAGE },
})

const LONG = Array.from({ length: 130 }, (_, i) => `parola${i}`).join(' ')
const SHORT = Array.from({ length: 120 }, (_, i) => `parola${i}`).join(' ')
const NEWER = Array.from({ length: 130 }, (_, i) => `altra${i}`).join(' ')
const THIRD = Array.from({ length: 130 }, (_, i) => `terza${i}`).join(' ')

const PARTS = {
  work: 'Sistemare il login.',
  why: 'Gli utenti restano fuori.',
  limits: 'Non toccare il database.',
  done: 'I test del login passano.',
}
const COMPOSED = [
  '## Il lavoro\nSistemare il login.',
  '## Il perché\nGli utenti restano fuori.',
  '## I paletti\nNon toccare il database.',
  '## Cosa vuol dire finito\nI test del login passano.',
].join('\n\n')

const PANE = {
  plugin: 'prompt-brief',
  component: 'Pane',
  requestId: 'prompt-brief',
  surface: 'terminal',
  props: {
    title: 'Prompt da rifinire',
    isFocused: true,
    bodyColumns: 60,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 20 },
    view: {},
  },
} as const

type Seen = {
  sent: string[]
  filled: string[]
  toasts: string[]
  modelCalls: number
  opens: number
  closeWith: (value: unknown) => void
}

type World = {
  questions?: unknown
  // The four parts, or a function of the prompt handed to the model: how a rewrite answers late.
  rewrite?: unknown
  // Where the session draws, one answer per ask (the last one repeats). Empty: a `claude -p` run.
  // `unknown`: an engine that cannot say.
  surfaces?: readonly (readonly RenderSurface[] | 'unknown')[]
  // Why the pane is not drawn; left out, it is.
  unplaced?: string
  // The pane's open fails outright.
  isOpenBroken?: true
  // The prompt box takes no text back.
  isBoxGone?: true
  // The Claude Code the mod runs on; left out, one new enough.
  version?: string
}

// The engine beneath the mod: a pane that waits until it is closed, a box, a small model.
function world(
  $: Parameters<TestBody>[0],
  on: Parameters<TestBody>[1],
  models: World,
): Seen {
  const seen: Seen = {
    sent: [],
    filled: [],
    toasts: [],
    modelCalls: 0,
    opens: 0,
    closeWith: () => undefined,
  }
  let release: (value: unknown) => void = () => undefined
  const surfaces = [...(models.surfaces ?? [['terminal'] as const])]

  mock.clock(on)
  on('session.surfaces', () => {
    const now = surfaces.length > 1 ? surfaces.shift() : surfaces[0]

    if (now === undefined || now === 'unknown') {
      throw new Error('this engine names no surfaces')
    }

    return { value: now }
  })
  on('session.version', () => ({ value: { version: models.version ?? '2.1.345' } }))
  on('session.messages', () => ({ value: [] }))
  on('model.complete', async (_, e) => {
    seen.modelCalls += 1

    if (e.system?.includes('al massimo')) {
      return reply(models.questions)
    }

    return reply(
      typeof models.rewrite === 'function' ? await models.rewrite(e.prompt) : models.rewrite,
    )
  })
  on('ui.open', (_, e) => {
    seen.opens += 1

    if (models.isOpenBroken) {
      throw new Error('the pane broke')
    }

    if (models.unplaced !== undefined) {
      return { value: { isPlaced: false as const, reason: models.unplaced } }
    }

    return e.wait
      ? new Promise(resolve => {
          release = value => resolve({ value: { isPlaced: true as const, value } })
        })
      : { value: { isPlaced: true as const } }
  })
  on('ui.close', (_, e) => {
    release(e.value)

    return { value: undefined }
  })
  on('ui.toast', (_, e) => {
    seen.toasts.push(e.text)

    return { value: undefined }
  })
  on('prompt.read', () => ({ value: { text: '', cursor: 0 } }))
  on('prompt.fill', (_, e) => {
    if (models.isBoxGone) {
      return { isFilled: false, refusal: 'no_composer' as const }
    }

    seen.filled.push(e.text)

    return { isFilled: true, text: e.text, cursor: e.text.length }
  })
  on('prompt.submit', (_, e) => {
    seen.sent.push(e.text)

    return { text: e.text }
  })
  seen.closeWith = value => release(value)

  return seen
}

// Lets the pane's chain settle until `look` finds what it wants.
async function until(look: () => Promise<boolean>): Promise<void> {
  for (let i = 0; i < 400; i += 1) {
    if (await look()) {
      return
    }
  }

  throw new Error('the pane never reached that stage')
}

// Typed at this keyboard: the only prompts the mod may hold.
const person = { kind: 'composer' } as const
const submit = ($: Parameters<TestBody>[0], text: string, origin: PromptOrigin = person) =>
  $.prompt.submit({ text, wait: false, origin })

// What became of a submit: its result, or `held` while the mod keeps it waiting for a click.
async function settled<T>(done: Promise<T>): Promise<T | 'held'> {
  let result: T | 'held' = 'held'

  void done.then(
    value => {
      result = value
    },
    () => undefined,
  )

  for (let i = 0; i < 50 && result === 'held'; i += 1) {
    await new Promise<void>(resolve => setTimeout(resolve, 0))
  }

  return result
}

test('a prompt of 120 words or fewer goes straight through', async ($, on) => {
  const seen = world($, on, {})

  await submit($, SHORT)

  expect(seen.sent).toEqual([SHORT])
  expect(seen.modelCalls).toBe(0)
})

test('a prompt that already has the four parts goes straight through', async ($, on) => {
  const seen = world($, on, {})

  await submit($, `${COMPOSED}\n${LONG}`)

  expect(seen.sent).toEqual([`${COMPOSED}\n${LONG}`])
  expect(seen.modelCalls).toBe(0)
})

test('questions, answers, rewrite and a click on Invia send the rewritten prompt', async ($, on) => {
  const seen = world($, on, {
    questions: { questions: ['Quale login?', 'Che test?', 'Quale database?', 'Una quarta?'] },
    rewrite: PARTS,
  })

  const done = submit($, LONG)
  const ui = await $.ui.mount(PANE)

  await until(async () => (await ui.find({ key: 'continue' })) !== undefined)
  // At most three questions, whatever the model asks.
  expect(await ui.find({ type: 'Text', text: /4\./ })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /3\./ })).toBeDefined()
  await ui.input({ key: 'a0', text: 'Il login admin' })
  await ui.press({ key: 'continue' })
  await until(async () => (await ui.find({ key: 'send' })) !== undefined)

  expect(await ui.find({ type: 'Text', text: /Sistemare il login/ })).toBeDefined()
  // Nothing has gone yet: only a click does it.
  expect(seen.sent).toEqual([])

  await ui.press({ key: 'send' })
  await done

  expect(seen.sent).toEqual([COMPOSED])
  await ui.unmount()
})

test('Modifica sends nothing and gives the rewritten prompt back to the box', async ($, on) => {
  const seen = world($, on, { questions: { questions: [] }, rewrite: PARTS })

  const done = submit($, LONG)
  const ui = await $.ui.mount(PANE)

  await until(async () => (await ui.find({ key: 'edit' })) !== undefined)
  await ui.press({ key: 'edit' })
  const result = await done

  expect(seen.sent).toEqual([])
  expect(seen.filled).toContain(COMPOSED)
  expect(result.drop).toBeDefined()
  await ui.unmount()
})

test('closing the pane without a click sends nothing and gives the original back', async ($, on) => {
  const seen = world($, on, { questions: { questions: ['Quale?'] }, rewrite: PARTS })

  const done = submit($, LONG)
  const ui = await $.ui.mount(PANE)

  await until(async () => (await ui.find({ key: 'continue' })) !== undefined)
  seen.closeWith(undefined)
  const result = await done

  expect(seen.sent).toEqual([])
  expect(seen.filled).toContain(LONG)
  expect(result.drop).toBeDefined()
  await ui.unmount()
})

test('a rewrite that fails offers the original, and Invia sends it as it is', async ($, on) => {
  const seen = world($, on, { questions: { questions: [] }, rewrite: { work: 'solo questo' } })

  const done = submit($, LONG)
  const ui = await $.ui.mount(PANE)

  await until(async () => (await ui.find({ key: 'send' })) !== undefined)
  expect(await ui.find({ type: 'Text', text: /Non sono riuscito/ })).toBeDefined()
  await ui.press({ key: 'send' })
  await done

  expect(seen.sent).toEqual([LONG])
  await ui.unmount()
})

// ---- No terminal: nobody is known to be at this keyboard, so nothing is held.

// Under an app or a program the engine stamps `composer` on a prompt typed in the app and on
// one the app relays from a phone or a project thread alike (seen on Claude Code 2.1.345).
for (const attached of [['desktop'], ['mobile'], ['vscode'], ['desktop', 'mobile']] as const) {
  test(`no terminal, ${attached.join(' and ')} attached: a long prompt stamped as the person's goes through as it is`, async ($, on) => {
    // A pane here would open and wait: nothing may ask for it.
    const seen = world($, on, {
      questions: { questions: ['Quale?'] },
      rewrite: PARTS,
      surfaces: [attached],
    })

    const first = await settled(submit($, LONG))
    const second = await settled(submit($, NEWER))

    expect(first).toEqual({ text: LONG })
    expect(second).toEqual({ text: NEWER })
    expect(seen.sent).toEqual([LONG, NEWER])
    expect(seen.opens).toBe(0)
    expect(seen.modelCalls).toBe(0)
    expect(seen.filled).toEqual([])
    expect(seen.toasts).toEqual([])
  })
}

test('no terminal and a pane that would be refused: the prompt is not thrown away', async ($, on) => {
  const seen = world($, on, {
    surfaces: [['desktop']],
    unplaced: 'the attached surfaces place no panes',
  })

  const result = await settled(submit($, LONG))

  expect(result).toEqual({ text: LONG })
  expect(seen.sent).toEqual([LONG])
  expect(seen.opens).toBe(0)
  expect(seen.toasts).toEqual([])
})

test('with no screen a long prompt goes through as it is, and no pane is asked for', async ($, on) => {
  const seen = world($, on, { surfaces: [[]], unplaced: 'the pane is refused' })

  const result = await submit($, LONG)

  expect(seen.sent).toEqual([LONG])
  expect(result.drop).toBeUndefined()
  expect(seen.opens).toBe(0)
  expect(seen.modelCalls).toBe(0)
  expect(seen.toasts).toEqual([])
})

test('an engine that names no surfaces: nothing says the person is here, the prompt goes through', async ($, on) => {
  const seen = world($, on, { questions: { questions: ['Quale?'] }, rewrite: PARTS, surfaces: ['unknown'] })

  const result = await settled(submit($, LONG))

  expect(result).toEqual({ text: LONG })
  expect(seen.sent).toEqual([LONG])
  expect(seen.opens).toBe(0)
  expect(seen.modelCalls).toBe(0)
  expect(seen.toasts).toEqual([])
})

test('an old engine that names no surfaces still says once that the mod is off', async ($, on) => {
  const seen = world($, on, { surfaces: ['unknown'], version: '2.1.330' })

  await submit($, LONG)
  await submit($, LONG)

  expect(seen.sent).toEqual([LONG, LONG])
  expect(seen.opens).toBe(0)
  expect(seen.toasts).toHaveLength(1)
  expect(seen.toasts[0]).toMatch(/serve Claude Code 2\.1\.341 o più nuovo/)
})

test('the terminal goes away before the pane opens: a pane refused for no surface lets the prompt through', async ($, on) => {
  const seen = world($, on, { unplaced: 'no-surface: nothing is attached to draw on' })

  const result = await submit($, LONG)

  expect(seen.sent).toEqual([LONG])
  expect(result.drop).toBeUndefined()
  expect(seen.opens).toBe(1)
  expect(seen.modelCalls).toBe(0)
  expect(seen.toasts).toEqual([])
})

test('a pane that does not open on a screen still sends nothing: the prompt goes back', async ($, on) => {
  const seen = world($, on, { unplaced: 'another mod holds the pane' })

  const result = await submit($, LONG)

  expect(seen.sent).toEqual([])
  expect(result.drop).toBeDefined()
  expect(seen.filled).toContain(LONG)
  expect(seen.toasts.join(' ')).toMatch(/È tornato nella casella/)
})

test('the mod fails with a screen: nothing is sent, the prompt goes back', async ($, on) => {
  const seen = world($, on, { isOpenBroken: true })

  const result = await submit($, LONG)

  expect(seen.sent).toEqual([])
  expect(result.drop).toBeDefined()
  expect(seen.filled).toContain(LONG)
})

test('the mod fails and the terminal is gone: the prompt goes through as it is', async ($, on) => {
  // A terminal when the prompt arrives, none once the pane has failed.
  const seen = world($, on, { surfaces: [['terminal'], []], isOpenBroken: true })

  const result = await submit($, LONG)

  expect(seen.sent).toEqual([LONG])
  expect(result.drop).toBeUndefined()
})

// ---- Prompts from afar: whoever sent them is not in front of the pane, so nothing is held.

const AFAR: readonly (readonly [string, PromptOrigin])[] = [
  ['a program driving the session', { kind: 'sdk' }],
  ['Remote Control on a phone or the web', { kind: 'bridge' }],
  ['a source the engine cannot name', { kind: 'unclassified' }],
  ['a plugin speaking as the person', { kind: 'plugin', name: 'altro', asUser: true }],
  ['a delivery relayed to the session', { kind: 'projects-relay' }],
  ['a coordinating session', { kind: 'coordinator' }],
  ['another session', { kind: 'peer' }],
  ['a schedule', { kind: 'scheduled-trigger' }],
]

for (const [who, origin] of AFAR) {
  test(`a screen is attached and nobody clicks: a long prompt from ${who} goes through as it is`, async ($, on) => {
    // A pane here would open and wait: nothing may ask for it.
    const seen = world($, on, {
      questions: { questions: ['Quale?'] },
      rewrite: PARTS,
      surfaces: [['terminal', 'desktop']],
    })

    const first = await settled(submit($, LONG, origin))
    const second = await settled(submit($, NEWER, origin))

    expect(first).toEqual({ text: LONG })
    expect(second).toEqual({ text: NEWER })
    expect(seen.sent).toEqual([LONG, NEWER])
    expect(seen.opens).toBe(0)
    expect(seen.modelCalls).toBe(0)
    expect(seen.filled).toEqual([])
    expect(seen.toasts).toEqual([])
  })
}

test('a screen that draws no panes is attached: a long prompt from afar is not thrown away', async ($, on) => {
  const seen = world($, on, {
    surfaces: [['mobile']],
    unplaced: 'the attached surfaces place no panes',
  })

  const result = await settled(submit($, LONG, { kind: 'sdk' }))

  expect(result).toEqual({ text: LONG })
  expect(seen.sent).toEqual([LONG])
  expect(seen.opens).toBe(0)
  expect(seen.toasts).toEqual([])
})

test("the person's own prompt waits for its click, and the prompts from afar still go through", async ($, on) => {
  const seen = world($, on, {
    questions: { questions: ['Quale?'] },
    rewrite: PARTS,
    surfaces: [['terminal', 'mobile']],
  })

  const held = submit($, LONG)
  const ui = await $.ui.mount(PANE)

  await until(async () => (await ui.find({ key: 'continue' })) !== undefined)

  // Nobody clicks. From the phone, then from a program: neither is held, dropped or handed back.
  const fromPhone = await settled(submit($, NEWER, { kind: 'bridge' }))
  const fromProgram = await settled(submit($, THIRD, { kind: 'sdk' }))

  expect(fromPhone).toEqual({ text: NEWER })
  expect(fromProgram).toEqual({ text: THIRD })
  expect(seen.sent).toEqual([NEWER, THIRD])
  expect(seen.filled).toEqual([])
  expect(seen.toasts).toEqual([])

  // The person's prompt is where it was: at its question, unsent, until their own close.
  expect(await ui.find({ key: 'continue' })).toBeDefined()
  expect(await settled(held)).toBe('held')
  seen.closeWith(undefined)
  expect((await held).drop).toBeDefined()
  expect(seen.sent).toEqual([NEWER, THIRD])
  await ui.unmount()
})

test('the screen detaches: the prompts from afar go through before and after', async ($, on) => {
  // A desktop app attached for the first prompt, nothing attached for the second.
  const seen = world($, on, {
    questions: { questions: ['Quale?'] },
    rewrite: PARTS,
    surfaces: [['desktop'], []],
  })

  const before = await settled(submit($, LONG, { kind: 'sdk' }))
  const after = await settled(submit($, NEWER, { kind: 'sdk' }))

  expect(before).toEqual({ text: LONG })
  expect(after).toEqual({ text: NEWER })
  expect(seen.sent).toEqual([LONG, NEWER])
  expect(seen.opens).toBe(0)
  expect(seen.modelCalls).toBe(0)
  expect(seen.toasts).toEqual([])
})

test("an app detaches while the person's prompt waits: prompts from afar still go through", async ($, on) => {
  // A terminal and an app when the person's prompt arrives; the app gone when the next ones do.
  const seen = world($, on, {
    questions: { questions: ['Quale?'] },
    rewrite: PARTS,
    surfaces: [['terminal', 'desktop'], ['terminal']],
  })

  const held = submit($, LONG)
  const ui = await $.ui.mount(PANE)

  await until(async () => (await ui.find({ key: 'continue' })) !== undefined)

  const first = await settled(submit($, NEWER, { kind: 'sdk' }))
  const second = await settled(submit($, THIRD, { kind: 'bridge' }))

  expect(first).toEqual({ text: NEWER })
  expect(second).toEqual({ text: THIRD })
  expect(seen.sent).toEqual([NEWER, THIRD])
  expect(seen.toasts).toEqual([])

  seen.closeWith(undefined)
  expect((await held).drop).toBeDefined()
  expect(seen.sent).toEqual([NEWER, THIRD])
  await ui.unmount()
})

// ---- A rewrite that comes back late belongs to the prompt it was asked for.

test('a late rewrite of a closed prompt never takes the place of the prompt under review', async ($, on) => {
  const LATER = Array.from({ length: 130 }, (_, i) => `nuova${i}`).join(' ')
  const OLD_PARTS = {
    work: 'Lavoro vecchio.',
    why: 'Motivo vecchio.',
    limits: 'Paletti vecchi.',
    done: 'Fine vecchia.',
  }
  let landOld: () => void = () => undefined
  const seen = world($, on, {
    questions: { questions: ['Quale?'] },
    // The first prompt's rewrite hangs until the test lets it land; the second's answers at once.
    rewrite: (prompt: string) =>
      prompt.includes('nuova0')
        ? PARTS
        : new Promise(resolve => {
            landOld = () => resolve(OLD_PARTS)
          }),
  })

  const first = submit($, LONG)
  const ui = await $.ui.mount(PANE)

  await until(async () => (await ui.find({ key: 'continue' })) !== undefined)
  // Not awaited: the rewrite this press starts is the one held back.
  const pressed = ui.press({ key: 'continue' })
  await until(async () => (await ui.find({ type: 'Text', text: /Riscrivo/ })) !== undefined)

  // The person closes the pane while it says "Riscrivo…", then sends another long prompt.
  seen.closeWith(undefined)
  expect((await first).drop).toBeDefined()

  const second = submit($, LATER)
  await until(async () => (await ui.find({ key: 'continue' })) !== undefined)

  landOld()
  await pressed

  // The old rewrite changed nothing: the new prompt is still at its question, with no Invia.
  expect(await ui.find({ key: 'send' })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /Lavoro vecchio/ })).toBeUndefined()
  expect(await ui.find({ key: 'continue' })).toBeDefined()

  await ui.press({ key: 'continue' })
  await until(async () => (await ui.find({ key: 'send' })) !== undefined)
  expect(await ui.find({ type: 'Text', text: /Sistemare il login/ })).toBeDefined()
  await ui.press({ key: 'send' })
  await second

  expect(seen.sent).toEqual([COMPOSED])
  await ui.unmount()
})

// ---- The toast tells the truth about where the text is.

test('a box that takes no text back is not said to hold it', async ($, on) => {
  const seen = world($, on, { questions: { questions: ['Quale?'] }, rewrite: PARTS, isBoxGone: true })

  const done = submit($, LONG)
  const ui = await $.ui.mount(PANE)

  await until(async () => (await ui.find({ key: 'continue' })) !== undefined)
  seen.closeWith(undefined)
  const result = await done

  expect(seen.sent).toEqual([])
  expect(result.drop).toBeDefined()
  expect(seen.toasts.join(' ')).toMatch(/Non sono riuscito a rimetterlo nella casella/)
  expect(seen.toasts.join(' ')).not.toMatch(/È tornato nella casella/)
  await ui.unmount()
})

// ---- A Claude Code too old to wait for a click: the mod stands aside.

test('on a Claude Code older than 2.1.341 long prompts go as they are, and the mod says so once', async ($, on) => {
  const seen = world($, on, { version: '2.1.330' })

  const first = await submit($, LONG)
  const second = await submit($, LONG)

  expect(seen.sent).toEqual([LONG, LONG])
  expect(first.drop).toBeUndefined()
  expect(second.drop).toBeUndefined()
  expect(seen.opens).toBe(0)
  expect(seen.modelCalls).toBe(0)
  expect(seen.toasts).toHaveLength(1)
  expect(seen.toasts[0]).toMatch(/serve Claude Code 2\.1\.341 o più nuovo \(questo è 2\.1\.330\)/)
})

test('an old Claude Code with no terminal: the prompt goes through, and nothing is said to nobody', async ($, on) => {
  const seen = world($, on, { surfaces: [['desktop']], version: '2.1.330' })

  await submit($, LONG)

  expect(seen.sent).toEqual([LONG])
  expect(seen.opens).toBe(0)
  expect(seen.toasts).toEqual([])
})

for (const version of ['2.1.341', '2.1.1000', '2.2.0', '3.0.0-dev.20270101.t101500.sha1a2b3c4']) {
  test(`on Claude Code ${version} a long prompt is held for the click`, async ($, on) => {
    const seen = world($, on, { questions: { questions: ['Quale?'] }, rewrite: PARTS, version })

    const done = submit($, LONG)
    const ui = await $.ui.mount(PANE)

    await until(async () => (await ui.find({ key: 'continue' })) !== undefined)
    expect(seen.sent).toEqual([])
    seen.closeWith(undefined)
    expect((await done).drop).toBeDefined()
    expect(seen.sent).toEqual([])
    await ui.unmount()
  })
}

for (const version of ['2.1.340', '2.0.999', '1.9.999', 'non-si-sa']) {
  test(`on Claude Code ${version} the mod stands aside`, async ($, on) => {
    const seen = world($, on, { version })

    await submit($, LONG)

    expect(seen.sent).toEqual([LONG])
    expect(seen.opens).toBe(0)
  })
}
