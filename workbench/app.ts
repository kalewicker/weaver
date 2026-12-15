type Dict = Record<string, string>
type Axis = 'x' | 'y'
type Edge = Record<Axis, string>
type Frame = { blob: string; tick: number }
type NodeDef = { id: string; kind: string; op?: string; roles?: Dict } & Edge
type State = {
  project: string
  generation: string
  head: string
  tags: Dict
  runs: Dict
  world: { nodes: NodeDef[] }
  pins: string[]
  run?: string
  refs: Frame[]
  dataRevision: string
  paged: boolean
  cells: number[][]
  candidate?: number[][]
  candidateEdge?: Edge
  colonies: number[]
  population: number[]
}
type Comparison = {
  first_difference: { tick: number; old: number; new: number }
  new_counts: number[]
  explanation?: string
  join_explanation?: string
  removed_connection?: number[][]
  added_connection?: number[][]
}
type Preview = { draft: string; impact: { candidate: string; affected: string[] }; comparison: Comparison }
type Payload = Record<string, unknown>
type Series = { name: string; values: number[]; color: string }
const el = (id: string) => document.getElementById(id)!
const input = (id: string) => el(id) as HTMLInputElement
const canvas = (id: string) => el(id) as HTMLCanvasElement
const put = (id: string, text: unknown) => {
  el(id).textContent = String(text)
}
const pretty = (x: unknown) => JSON.stringify(x, null, 2)
const show = (id: string, yes: boolean) => {
  el(id).hidden = !yes
}
const uuid = () => crypto.randomUUID()
const short = (id: string) => id.slice(0, 8)
function element<K extends keyof HTMLElementTagNameMap>(tag: K, text = '') {
  const e = document.createElement(tag)
  e.textContent = text
  return e
}
function choices(id: string, values: string[], selected?: string) {
  const s = el(id) as HTMLSelectElement
  const prior = selected ?? s.value
  s.replaceChildren(...values.map((v) => new Option(v, v)))
  if (values.includes(prior)) s.value = prior
}
function button(label: string, action: () => void) {
  const b = element('button', label)
  b.onclick = action
  return b
}
let state: State, preview: Preview | undefined, pending: Payload | undefined
let run = '',
  index = 0,
  width = 0,
  height = 0,
  method = 'field',
  busy = false,
  queued = false,
  connected = false
let storage = '',
  panel = 'world',
  view = 'series',
  stamp = '',
  warning = ''
const node = (id: string) => state.world.nodes.find((n) => n.id === id)!
const tag = (id: string) => Object.keys(state.tags).find((k) => state.tags[k] === id) ?? short(id)
const tick = () => state.refs?.[index]?.tick
const fresh = (group: Dict, prefix: string) => {
  let n = 1
  while (Object.hasOwn(group, prefix + n)) n++
  return prefix + n
}
function message(s: string) {
  put('alert', s)
  show('alert', !!s)
}
function status() {
  put('status', !connected ? 'Reconnecting' : busy ? 'Checking…' : 'Local · synced')
  for (const id of ['commit', 'preview', 'pin', 'newRun', 'confirm', 'seam', 'evaluate', 'compare']) {
    input(id).disabled =
      busy ||
      !connected ||
      !state ||
      (!state.refs?.length && !['newRun', 'compare', 'confirm'].includes(id))
  }
}
class Failure extends Error {
  constructor(
    public code: string,
    detail: string,
  ) {
    super(code + ' · ' + detail)
  }
}
async function api<T>(body: Payload): Promise<T> {
  const r = await fetch('/api', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  const answer = await r.json()
  if (!r.ok) throw new Failure(answer.error, answer.detail ?? 'Request failed')
  return answer
}
function write<T>(action: string, data: Payload) {
  return api<T>({ ...data, action, id: uuid(), base: state.head })
}
function clearReadings() {
  show('readings', false)
  el('readings').replaceChildren()
}
function clearPreview() {
  clearReadings()
  preview = undefined
  pending = undefined
  show('approval', false)
}
function clearData() {
  for (const id of ['grid', 'after', 'chart']) canvas(id).getContext('2d')!.clearRect(0, 0, 1000, 1000)
  for (const id of [
    'tick',
    'current',
    'proposed',
    'table',
    'position',
    'summary',
    'output',
    'comparison',
    'pins',
    'history',
    'observers',
    'physics',
    'head',
    'chartKey',
  ])
    put(id, '')
  for (const id of ['population', 'count', 'nextCount']) put(id, '—')
  clearQuery()
  clearPreview()
}
async function task(work: () => Promise<void>) {
  if (busy) return
  busy = true
  status()
  message('')
  try {
    await work()
  } catch (e) {
    if (e instanceof Failure && e.code === 'STALE_BASE') {
      queued = true
      warning = 'Conflict. Head changed. Review the refreshed preview before publishing.'
    } else {
      if (
        e instanceof Failure &&
        ['MISSING_FRAME', 'CORRUPT_BLOB', 'CORRUPT_OBJECT', 'MISSING_EVIDENCE'].includes(e.code)
      ) {
        clearData()
        state = undefined as unknown as State
      }
      message(String(e))
    }
  } finally {
    busy = false
    status()
    if (queued) {
      queued = false
      if (warning || state?.generation !== stamp) void refresh()
    }
  }
}
function save(key: string, value: string) {
  if (storage) localStorage.setItem(storage + key, value)
}
const load = (key: string) => localStorage.getItem(storage + key)
function toggle(group: string, key: string, value: string) {
  for (const b of el(group).querySelectorAll('button'))
    b.setAttribute('aria-pressed', String(b.dataset[key] === value))
}
function selectPanel(v: string) {
  panel = v
  document.querySelector('main')!.dataset.panel = v
  toggle('mobile', 'panel', v)
  save('panel', v)
}
function selectView(v: string) {
  view = v
  toggle('tabs', 'view', v)
  for (const id of ['series', 'reports', 'query']) show(id, id === v)
  save('view', v)
  if (state) drawSeries()
}
function selectMethod(v: string) {
  method = v
  toggle('method', 'method', v)
  for (const id of ['field', 'text', 'patch']) show(id + 'Box', v === id)
}
for (const [id, key, fn] of [
  ['mobile', 'panel', selectPanel],
  ['tabs', 'view', selectView],
  ['method', 'method', selectMethod],
] as const) {
  for (const b of el(id).querySelectorAll('button')) b.onclick = () => fn(b.dataset[key]!)
}
function defaults() {
  const axis = input('axis').value as Axis
  const expect = node('survey-edge')[axis],
    value = expect === 'wrap' ? 'open' : 'wrap'
  input('value').value = value
  input('phrase').value = value + ' survey ' + axis
  input('patch').value = pretty({
    schema: 1,
    base: state.head,
    intent: 'Survey edit',
    ops: [{ op: 'set-field', id: 'survey-edge', field: axis, expect, value }],
    preserve: ['dynamics', 'population', 'input', 'prior-reports'],
    assumptions: [],
  })
}
function details() {
  put('head', tag(state.head))
  el('head').title = state.head
  for (const id of ['physics', 'observers', 'history', 'pins']) put(id, '')
  for (const id of ['board', 'life', 'motion-edge', 'step', 'survey-edge', 'colonies', 'population']) {
    const n = node(id),
      box = element('details'),
      label = element('summary', id)
    label.append(
      element(
        'span',
        id === 'board' ? width + ' × ' + height : n.kind === 'edge' ? n.x + ' / ' + n.y : n.kind,
      ),
    )
    const users = state.world.nodes
      .filter((v) => Object.values(v.roles ?? {}).includes(id))
      .map((v) => v.id)
    box.append(
      label,
      element('pre', pretty(n)),
      element('small', users.length ? 'Used by ' + users.join(', ') : 'Read only'),
    )
    el(['colonies', 'population', 'survey-edge'].includes(id) ? 'observers' : 'physics').append(box)
  }
  for (const [k, id] of Object.entries(state.tags)) {
    const row = element('div')
    row.className = 'row'
    row.title = id
    row.append(
      element('span', k + ' · ' + short(id)),
      id === state.head
        ? element('small', 'Current')
        : button('Restore', () => {
            if (!busy && connected && confirm('Restore ' + k + ' as the current revision?'))
              void task(async () => {
                await write('restore', { revision: id })
                clearPreview()
                await sync(true)
              })
          }),
    )
    el('history').append(row)
  }
  choices('left', state.pins)
  choices('right', state.pins, state.pins.at(-1))
  for (const name of state.pins) {
    const row = element('div')
    row.className = 'row'
    row.append(
      element('span', name),
      button(
        'Inspect',
        () =>
          void task(async () => {
            put('comparison', pretty(await api({ action: 'report', name })))
          }),
      ),
    )
    el('pins').append(row)
  }
}
async function sync(reset = false) {
  const oldHead = state?.head
  const payload: Payload = { action: 'state', index }
  if (run) payload.run = run
  if (preview) payload.draft = preview.draft
  let data: State
  try {
    data = await api<State>(payload)
  } catch (e) {
    if (!(e instanceof Failure) || e.code !== 'STALE_BASE') throw e
    preview = undefined
    delete payload.draft
    data = await api<State>(payload)
  }
  if (state && (state.run !== data.run || oldHead !== data.head)) clearQuery()
  state = data
  run = state.run ?? ''
  if (!storage) {
    storage = 'weaver.' + state.project + '.'
    input('note').value = load('note') ?? ''
    input('colors').checked = load('colors') !== 'false'
    selectPanel(load('panel') ?? 'world')
    selectMethod('field')
    if (load('run') && Object.hasOwn(state.runs, load('run')!)) {
      run = load('run')!
      index = Number(load('index') ?? 0)
      return sync(true)
    }
  }
  const board = node('board') as unknown as { width: number; height: number }
  width = board.width
  height = board.height
  if (!oldHead || oldHead !== state.head || reset) defaults()
  if (oldHead && oldHead !== state.head) clearReadings()
  if (oldHead && oldHead !== state.head && !reset) {
    warning = 'Revision changed in another editor. The current head is ' + tag(state.head) + '.'
    if (pending) {
      const edit = pending
      clearPreview()
      try {
        if (edit.intent || edit.method === 'patch')
          throw new Error('Direct patch has a stale base. Submit a new patch.')
        await stage(edit)
        warning += ' Preview recomputed. Review it before publishing.'
      } catch (e) {
        warning += ' Previous preview invalidated. ' + String(e)
      }
      message(warning)
      warning = ''
      if (preview) return
    }
  }
  if (warning) {
    message(warning)
    warning = ''
  }
  choices('run', Object.keys(state.runs), run)
  save('run', run)
  put('shape', width + ' × ' + height)
  details()
  if (!state.refs?.length) {
    clearPreview()
    for (const id of ['grid', 'after', 'chart'])
      canvas(id).getContext('2d')!.clearRect(0, 0, canvas(id).width, 640)
    for (const id of ['current', 'table', 'chartKey', 'population', 'count', 'nextCount']) put(id, '')
    put('tick', 'No retained frames')
    put('summary', 'Start a new run to inspect retained evidence.')
  }
  input('slider').max = String(Math.max(0, (state.refs?.length ?? 0) - 1))
  show('second', !!preview)
  show('approval', !!preview)
  if (!preview && state.refs?.length)
    put('summary', 'Select a seam or edit the survey to compare counts across the retained history.')
  if (preview) {
    const c = preview.comparison,
      f = c.first_difference
    const jump = button('Tick ' + f.tick + ' · ' + f.old + ' → ' + f.new, () =>
      go(state.refs.findIndex((r) => r.tick === f.tick)),
    )
    el('summary').replaceChildren(
      element('strong', preview.impact.affected.join(' + ')),
      element('p', 'Dynamics unchanged · ' + state.refs.length + ' frames reused'),
      jump,
      element(
        'p',
        (c.removed_connection ?? c.added_connection ?? [])
          .map((v) => '(' + v.join(', ') + ')')
          .join(' ↔ '),
      ),
      element('p', c.explanation ?? c.join_explanation ?? ''),
      element('small', 'Candidate ' + short(preview.impact.candidate)),
    )
  }
  draw()
  selectView(load('view') ?? view)
}
function refresh() {
  if (busy) {
    queued = true
    return
  }
  return task(() => sync())
}
function go(k: number) {
  if (!state || k < 0 || k >= state.refs?.length || busy) return
  index = k
  save('index', String(k))
  if (state.paged) void refresh()
  else draw()
}
input('slider').oninput = () => go(Number(input('slider').value))
el('prev').onclick = () => go(index - 1)
el('next').onclick = () => go(index + 1)
input('run').onchange = () => {
  run = input('run').value
  index = 0
  save('index', '0')
  clearPreview()
  void refresh()
}
input('note').oninput = () => save('note', input('note').value)
input('colors').onchange = () => {
  save('colors', String(input('colors').checked))
  draw()
}
function frame(proposed = false) {
  return (proposed ? state.candidate : state.cells)?.[state.paged ? 0 : index] ?? []
}
function grid(id: string, values: number[], revised: boolean) {
  const ctx = canvas(id).getContext('2d')!,
    unit = 520 / Math.max(width, height)
  const x0 = 320 - (unit * width) / 2,
    y0 = 320 - (unit * height) / 2
  ctx.clearRect(0, 0, 640, 640)
  ctx.lineWidth = 2
  const colors = ['#94edbd', '#ffaf79', '#c5afff', '#93cdff', '#f5df8c']
  const edge = revised ? state.candidateEdge! : node('survey-edge')
  const links = (axis: Axis) => edge[axis] === 'wrap'
  const c = preview?.comparison
  const witness =
    c && c.first_difference.tick === tick() ? (c.removed_connection ?? c.added_connection) : undefined
  const seam = (horizontal: boolean, offset: number) => {
    ctx.save()
    if (!horizontal) {
      ctx.translate(640, 0)
      ctx.rotate(Math.PI / 2)
    }
    const a = horizontal ? x0 : y0
    ctx.strokeStyle = '#ffc382'
    ctx.lineWidth = 5
    ctx.setLineDash([8, 6])
    ctx.beginPath()
    ctx.moveTo(a - 44, offset)
    ctx.lineTo(a, offset)
    ctx.moveTo(640 - a, offset)
    ctx.lineTo(684 - a, offset)
    ctx.stroke()
    ctx.setLineDash([])
    ctx.beginPath()
    for (const dir of [-1, 1]) {
      const x = 320 + dir * (320 - a + 44)
      ctx.moveTo(x - dir * 11, offset - 11)
      ctx.lineTo(x, offset)
      ctx.lineTo(x - dir * 11, offset + 11)
    }
    ctx.stroke()
    ctx.restore()
  }
  values.forEach((value, i) => {
    const x = i % width,
      y = Math.floor(i / width),
      gap = Math.min(unit * 0.07, 5)
    const left = x0 + x * unit,
      top = y0 + y * unit
    ctx.fillStyle = value ? colors[input('colors').checked ? (value - 1) % colors.length : 0] : '#234442'
    ctx.beginPath()
    ctx.roundRect(left + gap, top + gap, unit - gap * 2, unit - gap * 2, Math.min(10, unit * 0.13))
    ctx.fill()
    if (witness?.some(([a, b]) => a === x && b === y)) {
      ctx.strokeStyle = '#ffcf92'
      ctx.lineWidth = Math.min(5, unit * 0.1)
      ctx.stroke()
    }
    if (value && unit > 28) {
      ctx.fillStyle = '#112e2c66'
      ctx.beginPath()
      ctx.arc(left + unit / 2, top + unit / 2, unit * 0.09, 0, Math.PI * 2)
      ctx.fill()
    }
    if (value && x === 0 && values[i + width - 1] && links('x')) seam(true, top + unit / 2)
    if (value && y === 0 && values[i + width * (height - 1)] && links('y'))
      seam(false, 640 - left - unit / 2)
  })
}
function locate(e: MouseEvent) {
  const r = canvas('grid').getBoundingClientRect(),
    u = 520 / Math.max(width, height)
  return [
    Math.floor((((e.clientX - r.left) * 640) / r.width - 320) / u + width / 2),
    Math.floor((((e.clientY - r.top) * 640) / r.height - 320) / u + height / 2),
  ]
}
canvas('grid').onmousemove = (e) => {
  if (!state) return
  const [x, y] = locate(e)
  put(
    'position',
    x >= 0 && x < width && y >= 0 && y < height
      ? '(' + x + ', ' + y + ') · ' + (frame()[y * width + x] ? 'Live' : 'Empty')
      : '',
  )
}
canvas('grid').onmouseleave = () => put('position', '')
canvas('grid').onclick = (e) => {
  if (!state || busy || !connected) return
  const [x, y] = locate(e),
    b = frame()
  if ((x <= 0 || x >= width - 1) && b[y * width] && b[y * width + width - 1]) seamEdit('x')
  else if ((y <= 0 || y >= height - 1) && b[x] && b[x + width * (height - 1)]) seamEdit('y')
}
function draw() {
  if (!state?.refs?.length) return
  put('tick', 'TICK ' + String(tick()).padStart(3, '0') + '  /  ' + state.refs.at(-1)!.tick)
  input('slider').value = String(index)
  input('prev').disabled = index === 0
  input('next').disabled = index === state.refs.length - 1
  grid('grid', frame(), false)
  if (preview) grid('after', frame(true), true)
  put(
    'current',
    tag(state.head) +
      ' · ' +
      state.colonies[index] +
      (state.colonies[index] === 1 ? ' colony' : ' colonies'),
  )
  el('current').title =
    'Data ' + state.dataRevision + ' · Observer ' + state.head + ' · Frame ' + state.refs[index].blob
  put(
    'proposed',
    'Draft · ' +
      (preview?.comparison.new_counts[index] ?? '—') +
      (preview?.comparison.new_counts[index] === 1 ? ' colony' : ' colonies'),
  )
  put('population', state.population[index])
  put('count', state.colonies[index])
  put('nextCount', preview?.comparison.new_counts[index] ?? '—')
  drawSeries()
}
function drawSeries() {
  if (!state?.refs?.length) return
  const lines: Series[] = [
    { name: 'Population', values: state.population, color: '#526b91' },
    { name: 'Colonies', values: state.colonies, color: '#167b63' },
  ]
  if (preview) lines.push({ name: 'Proposed', values: preview.comparison.new_counts, color: '#c45e2b' })
  el('chartKey').replaceChildren(
    ...lines.map((l) => {
      const key = element('span', '● ' + l.name + '   ')
      key.style.color = l.color
      return key
    }),
    element('span', run + ' · data ' + tag(state.dataRevision) + ' · observer ' + tag(state.head)),
  )
  plot(lines, canvas('chart'), el('table'))
  if (queryLines.length) plot(queryLines, canvas('queryPlot'), el('queryTable'))
}
let queryLines: Series[] = []
function plot(lines: Series[], c: HTMLCanvasElement, target: HTMLElement) {
  const ctx = c.getContext('2d')!,
    w = (c.width = Math.max(320, c.clientWidth * 2)),
    h = (c.height = 290)
  const max = Math.max(1, ...lines.flatMap((l) => l.values)),
    n = state.refs.length
  const x = (i: number) => (n === 1 ? w / 2 : 42 + ((w - 76) * i) / (n - 1)),
    y = (v: number) => h - 46 - (v * (h - 76)) / max
  ctx.font = '21px monospace'
  ctx.textAlign = 'center'
  ctx.fillStyle = '#60736f'
  ctx.fillRect(x(index) - 1, 10, 2, h - 48)
  state.refs.forEach((r, i) => {
    if (i % Math.ceil(n / 10) === 0) ctx.fillText(String(r.tick), x(i), h - 10)
  })
  lines.forEach((l) => {
    ctx.strokeStyle = ctx.fillStyle = l.color
    ctx.lineWidth = 4
    ctx.beginPath()
    l.values.forEach((v, i) => {
      if (i && state.refs[i].tick === state.refs[i - 1].tick + 1) ctx.lineTo(x(i), y(v))
      else ctx.moveTo(x(i), y(v))
    })
    ctx.stroke()
    l.values.forEach((v, i) => {
      ctx.beginPath()
      ctx.arc(x(i), y(v), i === index ? 9 : 5, 0, Math.PI * 2)
      ctx.fill()
    })
  })
  c.onclick = (e) =>
    go(Math.max(0, Math.min(n - 1, Math.round(((e.offsetX * 2 - 42) / (w - 76)) * (n - 1)))))
  const table = element('table'),
    head = table.createTHead().insertRow()
  for (const label of ['Tick', ...lines.map((l) => l.name)]) head.append(element('th', label))
  const body = table.createTBody()
  state.refs.forEach((r, i) => {
    const row = body.insertRow()
    if (i === index) row.className = 'selected'
    row.insertCell().append(
      button(String(r.tick), () => {
        go(i)
        selectPanel('world')
      }),
    )
    for (const line of lines) row.insertCell().textContent = String(line.values[i])
  })
  target.replaceChildren(table)
}

type Reading = {
  name: string
  status: string
  dependencies: string[]
  forecast?: { colonies: number[]; population: number[] }
  comparison?: Comparison
}
type Investigation = {
  name: string
  response: {
    question?: string
    boundary?: string
    detail?: string
    conflict?: { tick: number; population: number; requested: number }
    options?: Reading[]
    evidence?: { simulation?: string; tick: number; search?: { mask?: number; tested: number } }
  }
}
async function investigate(text: string) {
  const result = await write<Investigation>('investigate', {
    name: 'intent-' + uuid(),
    text,
    run,
    tick: tick(),
  })
  const r = result.response,
    host = el('readings')
  const rationale = () => prompt('Record the reason for this decision')?.trim()
  host.replaceChildren(
    element('strong', r.question ?? r.boundary ?? r.detail ?? 'Review the interpretation'),
  )
  if (r.conflict)
    host.append(
      element(
        'p',
        'Tick ' +
          r.conflict.tick +
          ' retains ' +
          r.conflict.population +
          ' live cells. The request requires ' +
          r.conflict.requested +
          '.',
      ),
    )
  if (r.evidence?.simulation) {
    host.append(
      element(
        'p',
        r.evidence.simulation === 'unavailable'
          ? 'Simulation unavailable.'
          : 'Hypothetical two-step forecasts from tick ' +
              r.evidence.tick +
              '. Saved frames stay unchanged.',
      ),
    )
  }
  for (const option of r.options ?? []) {
    const box = element('div')
    box.append(
      element('strong', option.name + ' · ' + option.status),
      element('small', option.dependencies.join(' → ')),
    )
    if (option.forecast) {
      box.append(
        element('p', 'Colonies  ' + option.forecast.colonies.join(' → ')),
        element('p', 'Live cells  ' + option.forecast.population.join(' → ')),
      )
    }
    if (option.status === 'reviewable' && option.comparison?.first_difference) {
      box.append(
        button('Review survey edit', () => {
          if (!connected || busy) return
          const reason = rationale()
          if (reason) void task(() => stage({ intent: result.name, choice: option.name, reason }))
        }),
      )
    } else if (option.status === 'reviewable')
      box.append(element('p', 'No changed count in retained frames.'))
    host.append(box)
  }
  const search = r.evidence?.search
  if (search)
    host.append(
      element(
        'small',
        search.tested +
          ' synthetic 3 × 3 inputs tested. ' +
          (search.mask === undefined ? 'Unresolved.' : 'Distinguishing mask ' + search.mask + '.'),
      ),
    )
  host.append(
    button('Decline', () => {
      if (!connected || busy) return
      const reason = rationale()
      if (reason)
        void task(async () => {
          await write('choose', { intent: result.name, choice: 'decline', run, reason })
          clearReadings()
          message('Decision declined. The current revision is unchanged.')
        })
    }),
  )
  show('readings', true)
}

async function stage(data: Payload) {
  clearPreview()
  const result = await write<Preview>(data.intent ? 'choose' : 'preview', {
    ...data,
    run,
    name: 'draft-' + uuid(),
  })
  pending = data
  preview = result
  index = state.refs.findIndex((r) => r.tick === result.comparison.first_difference.tick)
  input('tag').value = fresh(state.tags, 'R')
  selectView('series')
  await sync()
}
function seamEdit(axis: Axis) {
  input('axis').value = axis
  selectMethod('field')
  defaults()
  selectPanel('edit')
  void task(() => stage({ method: 'seam', axis, value: input('value').value }))
}
el('seam').onclick = () => seamEdit('x')
input('axis').onchange = () => {
  defaults()
  resetEdit()
}
function resetEdit() {
  clearReadings()
  if (preview) {
    clearPreview()
    show('second', false)
    put('summary', 'Preview the changed survey before publishing.')
    draw()
  }
}
for (const id of ['value', 'phrase', 'patch']) input(id).oninput = resetEdit
for (const b of el('method').querySelectorAll('button')) b.addEventListener('click', resetEdit)
el('preview').onclick = () =>
  void task(async () => {
    resetEdit()
    const data: Payload = { method, axis: input('axis').value, value: input('value').value }
    if (method === 'text') {
      data.text = input('phrase').value
      if (!/^(open|wrap) survey [xy]$/i.test(String(data.text))) {
        await investigate(String(data.text))
        return
      }
      const [value, , axis] = input('phrase').value.toLowerCase().split(' ')
      Object.assign(data, { axis, value })
    }
    if (method === 'patch') {
      const patch = JSON.parse(input('patch').value)
      Object.assign(data, { patch, axis: patch.ops[0].field, value: patch.ops[0].value })
    }
    await stage(data)
  })
el('commit').onclick = () =>
  void task(async () => {
    if (!preview) return
    await write('commit', {
      draft: preview.draft,
      run,
      candidate: preview.impact.candidate,
      name: input('tag').value,
    })
    clearPreview()
    await sync(true)
    message('Published ' + tag(state.head) + '. The saved frames are unchanged.')
  })
el('discard').onclick = resetEdit
let mode = 'pin'
const dialog = el('dialog') as HTMLDialogElement
function openDialog(kind: string) {
  mode = kind
  const pin = kind === 'pin'
  put('dialogTitle', pin ? 'Pin current colony counts' : 'Start a reference run')
  input('name').value = pin ? 'colonies-' + tag(state.head) : fresh(state.runs, 'run-')
  show('requestBox', !pin)
  const cells = frame() ?? []
  const live = cells.flatMap((v, i) => (v ? [[i % width, Math.floor(i / width)]] : []))
  input('request').value = pretty({
    schema: 1,
    input: {
      encoding: 'live-xy/1',
      cells: cells.length
        ? live
        : [
            [0, 2],
            [1, 2],
            [width - 1, 2],
          ],
    },
    steps: 2,
    retain_ticks: [0, 1, 2],
    observe: ['colonies', 'population'],
  })
  dialog.showModal()
}
el('pin').onclick = () => openDialog('pin')
el('newRun').onclick = () => openDialog('run')
el('cancel').onclick = () => dialog.close()
el('form').onsubmit = (e) => {
  e.preventDefault()
  dialog.close()
  void task(async () => {
    const name = input('name').value
    if (mode === 'pin') {
      await write('pin', { name, run, revision: state.head })
      selectView('reports')
    } else {
      await write('run', { name, request: JSON.parse(input('request').value) })
      clearPreview()
      run = name
      index = 0
      save('index', '0')
      selectPanel('world')
      selectView('series')
    }
    await sync()
  })
}
el('compare').onclick = () =>
  void task(async () => {
    put(
      'comparison',
      pretty(await api({ action: 'compare', left: input('left').value, right: input('right').value })),
    )
  })
el('format').onclick = () =>
  void task(async () => {
    input('expression').value = pretty(JSON.parse(input('expression').value))
  })
el('evaluate').onclick = () =>
  void task(async () => {
    clearQuery()
    const result = await api<{ type: string; members: string[]; value: unknown }>({
      action: 'query',
      expression: JSON.parse(input('expression').value),
      run,
    })
    const types = result.type === 'pair' ? result.members : [result.type]
    const values = result.type === 'pair' ? (result.value as unknown[]) : [result.value]
    queryLines = types.flatMap((t, i) =>
      t === 'series'
        ? [{ name: 'Series ' + (i + 1), values: values[i] as number[], color: i ? '#167b63' : '#526b91' }]
        : [],
    )
    show('queryChart', !!queryLines.length)
    drawSeries()
    put('output', pretty(result))
  })
function clearQuery() {
  queryLines = []
  show('queryChart', false)
  put('output', '')
}
window.onresize = () => {
  if (state) drawSeries()
}
input('expression').value = await (await fetch('/expression.json')).text()
status()
const events = new EventSource('/events')
events.onmessage = (e) => {
  if (connected && state?.generation === e.data) {
    stamp = e.data
    return
  }
  stamp = e.data
  connected = true
  void refresh()
}
events.onerror = () => {
  connected = false
  status()
}
export {}
