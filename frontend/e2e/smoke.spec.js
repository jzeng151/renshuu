import { test, expect } from '@playwright/test'

async function selectTab(page, name) {
  await page.getByRole('button', { name, exact: true }).click()
}

test('dashboard is the landing view and header navigation is direct', async ({ page }) => {
  const browserTimezone = await page.evaluate(() => Intl.DateTimeFormat().resolvedOptions().timeZone)
  const oldTimezone = browserTimezone === 'Asia/Tokyo' ? 'Etc/UTC' : 'Asia/Tokyo'
  let savedTimezone
  await page.route('**/api/settings/timezone', (route) => {
    if (route.request().method() === 'PUT') {
      savedTimezone = route.request().postDataJSON().value
      return route.fulfill({ json: { key: 'timezone', value: savedTimezone } })
    }
    return route.fulfill({ json: { key: 'timezone', value: oldTimezone } })
  })
  await page.route('**/api/dashboard', (route) => route.fulfill({ json: {
    fluency: [
      { date: '2026-08-01', morae_per_min: 158, mid_clause_pauses_per_min: 3.2, self_repairs: 3 },
      { date: '2026-08-22', morae_per_min: 184, mid_clause_pauses_per_min: 2.1, self_repairs: 1 },
    ],
    known_vocab: 1842,
    kanji_learned: 173,
    components_taught: 118,
    milestones: { components: 253, n5_n4_kanji: 245, n3_kanji: 612 },
    week_minutes: { srs: 38, input: 41, conversation: 46, fluency: 43 },
  } }))
  await page.goto('/')
  await expect.poll(() => savedTimezone).toBe(browserTimezone)
  await expect(page.getByRole('button', { name: 'Dashboard', exact: true })).toHaveAttribute('aria-current', 'page')
  await expect(page.getByRole('heading', { name: 'Ready to practice?' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Your speaking' })).toBeVisible()
  await expect(page.getByRole('img', { name: /Morae per minute over the last four weeks/ })).toBeVisible()
  await expect(page.getByText('Known language')).toBeVisible()
  await expect(page.locator('.header-nav')).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.getByRole('button', { name: 'About', exact: true })).toBeVisible()
  expect(await page.locator('.header-nav').evaluate((nav) => nav.scrollWidth <= nav.clientWidth)).toBe(true)
  await page.getByRole('button', { name: 'Start practice' }).click()
  await expect(page.getByRole('heading', { name: '板書をはじめる' })).toBeVisible()
})

test('first-run placement completes', async ({ page }) => {
  await page.addInitScript(() => {
    window.plays = []
    window.Audio = class {
      constructor(url) { this.url = url }
      async play() { window.plays.push(this) }
      pause() { this.paused = true }
    }
  })
  let answered = 0
  let requestedPerLevel
  const state = () => ({ session_id: 1, answered, max_items: 310,
    item: { index: answered, reading: ['えき', 'そら', 'あめ'][answered], choices: ['one', 'two', 'three', 'four'] } })
  await page.route('**/api/placement/start', (route) => {
    requestedPerLevel = route.request().postDataJSON().per_level
    return route.fulfill({ json: state() })
  })
  await page.route('**/api/placement/1/answer', (route) => {
    answered += 1
    return route.fulfill({ json: answered === 3
      ? { done: true, result: { status: 'finished', per_level: {}, false_alarm_rate: 0 } }
      : state() })
  })
  await page.goto('/')
  await selectTab(page, 'Placement')
  await page.getByRole('button', { name: 'Start placement' }).click()
  const dont = page.getByRole('button', { name: "Don't know" })
  const finished = page.getByText('Placement finished')
  await expect(dont).toBeVisible()
  await page.evaluate(() => window.plays[0].onended())
  const replay = page.getByRole('button', { name: 'もう一度聞く' })
  await expect(replay).toBeEnabled()
  await replay.click()
  await page.getByRole('button', { name: 'Know it' }).click()
  await page.getByRole('button', { name: 'one' }).click()
  await expect(page.getByRole('heading', { name: 'そら' })).toBeVisible()
  await dont.click()
  await expect(page.getByRole('heading', { name: 'あめ' })).toBeVisible()
  await dont.click()
  await expect(finished).toBeVisible()
  expect(requestedPerLevel).toBe(60)
  expect(await page.evaluate(() => window.plays.map(a => new URL(a.url, location.href).searchParams.get('text'))))
    .toEqual(['えき', 'えき', 'そら', 'あめ'])
})

test('kanji stroke order draws visible paths in sequence', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await page.route('**/api/kanji/*/svg', (route) => route.fulfill({
    contentType: 'image/svg+xml',
    body: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 109 109" onload="alert(1)">
      <script>alert(1)</script><foreignObject><p>unsafe</p></foreignObject>
      <g style="fill:url(javascript:alert(1))"><path d="M10 10L90 90" onmouseover="alert(1)"/></g>
      <path d="M90 10L10 90"/>
    </svg>`,
  }))
  await page.goto('/')
  await selectTab(page, 'Kanji')
  const strokeOrder = page.getByRole('button', { name: 'Stroke order' })
  const lessonPosition = page.getByRole('paragraph').filter({ hasText: /· (component|kanji)/ })
  await expect(lessonPosition).toBeVisible()
  while ((await lessonPosition.innerText()).includes('· component')) {
    await page.getByRole('button', { name: 'Next' }).click()
  }
  await expect(strokeOrder).toBeVisible()
  await expect(page.locator('.kvg script, .kvg foreignObject, .kvg [onload], .kvg [onmouseover]')).toHaveCount(0)
  await expect(page.locator('.kvg svg')).toHaveAttribute('aria-hidden', 'true')
  const firstStroke = page.locator('.kvg path').first()
  expect(await firstStroke.evaluate((path) => getComputedStyle(path).stroke))
    .toBe(await page.evaluate(() => getComputedStyle(document.documentElement).color))
  const strokes = await strokeOrder.evaluate(button => {
    button.click()
    return [...document.querySelectorAll('.kvg path')].map(path => {
      const [animation] = path.getAnimations()
      animation.pause()
      const { delay, duration } = animation.effect.getTiming()
      return { delay, duration }
    })
  })
  await expect(page.getByRole('button', { name: 'Drawing…' })).toBeDisabled()
  expect(strokes).toHaveLength(2)
  expect(strokes[0].duration).toBeGreaterThan(0)
  expect(strokes[1].delay).toBeGreaterThanOrEqual(strokes[0].delay + strokes[0].duration)
  await page.locator('.kvg').evaluate(el => el.getAnimations({ subtree: true }).forEach(a => a.finish()))
  await expect(strokeOrder).toBeEnabled()
})

test('review retry reuses its idempotency key', async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(crypto, 'randomUUID', { value: undefined }))
  let answered = false
  const requests = []
  await page.route('**/api/reviews/due?limit=20', (route) => route.fulfill({ json: answered ? [] : [{
    item_type: 'vocab', item_id: '1', direction: 'recognition', due: '2026-01-01', state: 1,
  }] }))
  await page.route('**/api/items/vocab/1', (route) => route.fulfill({ json: {
    item_type: 'vocab', expression: '練習', reading: 'れんしゅう', meaning: 'practice', pitch_accent: null,
  } }))
  await page.route('**/api/reviews/answer', (route) => {
    requests.push(route.request().postDataJSON())
    if (requests.length === 1) return route.fulfill({ status: 503, json: { detail: 'retry' } })
    answered = true
    return route.fulfill({ json: { state: 'Review', due: '2026-09-01' } })
  })
  await page.goto('/')
  await selectTab(page, 'Reviews')
  await expect(page.getByRole('button', { name: '答えを見る' })).toBeVisible()
  await page.getByRole('button', { name: '答えを見る' }).click()
  await page.getByRole('button', { name: 'できた' }).click()
  await expect(page.getByRole('paragraph').filter({ hasText: '記録できませんでした。' })).toBeVisible()
  await page.getByRole('button', { name: 'できた' }).click()
  await expect(page.getByRole('paragraph').filter({ hasText: '今日の復習はありません。' })).toBeVisible()
  expect(requests[0].request_id).toBeTruthy()
  expect(requests[1].request_id).toBe(requests[0].request_id)
})

async function fakeMicrophone(page) {
  await page.addInitScript(() => {
    window.__microphone = { opened: 0, stopped: 0 }
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: {
      getUserMedia: async () => {
        window.__microphone.opened += 1
        return { getTracks: () => [{ stop: () => { window.__microphone.stopped += 1 } }] }
      },
    } })
    Element.prototype.setPointerCapture = () => {}
    class FakeMediaRecorder {
      static isTypeSupported() { return true }
      constructor(stream) { this.stream = stream; this.state = 'inactive' }
      start() { this.state = 'recording' }
      stop() {
        this.state = 'inactive'
        this.ondataavailable?.({ data: new Blob(['audio']) })
        queueMicrotask(() => this.onstop?.())
      }
    }
    Object.defineProperty(window, 'MediaRecorder', { configurable: true, value: FakeMediaRecorder })
  })
}

async function openRetell(page) {
  await fakeMicrophone(page)
  await page.goto('/')
  await selectTab(page, 'Session')
  await page.getByRole('button', { name: '練習を始める' }).click()
  await page.getByRole('button', { name: /流暢さ/ }).click()
}

test('finishing a retell releases the microphone without sending the unfinished recording', async ({ page }) => {
  let releaseLog
  const gate = new Promise(resolve => { releaseLog = resolve })
  await page.route('**/api/session/log', async route => {
    await gate
    await route.continue()
  })
  const uploads = []
  await page.route('**/api/asr', route => {
    uploads.push(route.request())
    return route.abort()
  })
  await openRetell(page)
  await page.getByRole('button', { name: /ラウンド 1/ }).click()
  await expect(page.getByRole('button', { name: 'ここで止める' })).toBeVisible()
  const finish = page.getByRole('button', { name: '練習を終える' })
  const logging = page.waitForRequest('**/api/session/log')
  await finish.click()
  await logging
  try {
    await expect(page.getByRole('button', { name: /ラウンド 1/ })).toBeDisabled()
    await expect(finish).toBeDisabled()
    await expect(page.getByRole('button', { name: /流暢さ/ })).toBeDisabled()
    expect(await page.evaluate(() => window.__microphone)).toEqual({ opened: 1, stopped: 1 })
  } finally {
    releaseLog()
  }
  await expect(page.getByText('Session logged')).toBeVisible()
  expect(await page.evaluate(() => window.__microphone)).toEqual({ opened: 1, stopped: 1 })
  expect(uploads).toHaveLength(0)
})

test('a failed session save resumes the clock and lets the learner record again', async ({ page }) => {
  await page.clock.install()
  await page.route('**/api/session/log', route => route.fulfill({ status: 503 }), { times: 1 })
  await openRetell(page)
  const finish = page.getByRole('button', { name: '練習を終える' })
  await finish.click()
  await expect(page.getByRole('button', { name: '再試行' })).toBeVisible()
  const clock = page.locator('.session-clock')
  const before = (await clock.innerText()).split(' ')[0]
  await page.clock.runFor(2000)
  await expect(clock).not.toContainText(before)
  await page.getByRole('button', { name: /ラウンド 1/ }).click()
  await expect(page.getByRole('button', { name: 'ここで止める' })).toBeVisible()
  await finish.click()
  await expect(page.getByText('Session logged')).toBeVisible()
  expect(await page.evaluate(() => window.__microphone)).toEqual({ opened: 1, stopped: 1 })
})

test('retell can continue through shorter rounds without speech recognition', async ({ page }) => {
  const metrics = []
  await page.route('**/api/asr', route => route.fulfill({ status: 503 }))
  page.on('request', request => {
    if (request.url().endsWith('/metrics')) metrics.push(request)
  })
  await openRetell(page)
  for (const round of [1, 2, 3]) {
    await expect(page.locator('.round-label')).toHaveText(`ROUND ${round} / 3`)
    await page.getByRole('button', { name: `ラウンド ${round} を始める` }).click()
    await page.getByRole('button', { name: 'ここで止める' }).click()
    await expect(page.locator('.fluency-stage .error')).toBeVisible()
  }
  await page.getByRole('button', { name: '練習を終える' }).click()
  await expect(page.getByText('Session logged')).toBeVisible()
  expect(metrics).toHaveLength(0)
  expect(await page.evaluate(() => window.__microphone)).toEqual({ opened: 3, stopped: 3 })
})

test('retell lets the learner retry round 3 alongside partial metrics', async ({ page }) => {
  const measured = ['今日', '昨日', '明日'].map(w => [{ w, start: 0, end: 1 }])
  const transcripts = [measured[0], measured[1], [], null, measured[2], measured[2]]
  await page.route('**/api/asr', route => {
    const words = transcripts.shift()
    return route.fulfill(words ? { json: { words } } : { status: 503 })
  })
  await openRetell(page)
  const stop = page.getByRole('button', { name: 'ここで止める' })
  const retry = page.getByRole('button', { name: 'Retry round 3' })
  const start = page.getByRole('button', { name: /ラウンド 3/ })
  const result = page.locator('.fluency-stage .metric-line')
  const metrics = '**/api/attempts/*/metrics'
  const partial = page.waitForRequest(metrics)
  for (const round of [1, 2, 3]) {
    await page.getByRole('button', { name: `ラウンド ${round} を始める` }).click()
    await stop.click()
  }
  expect((await partial).postDataJSON().segments).toEqual(measured.slice(0, 2))
  await expect(result).toBeVisible()
  await expect(retry).toBeVisible()

  await retry.click()
  await expect(stop).toBeVisible()
  await page.getByRole('button', { name: /入力/ }).click()
  await page.getByRole('button', { name: /流暢さ/ }).click()
  await expect(result).toBeHidden()
  await start.click()
  await stop.click()
  await expect(result).toBeVisible()
  await page.route(metrics, route => route.fulfill({ status: 503 }), { times: 1 })
  await retry.click()
  await stop.click()
  await expect(page.getByText(/録音または送信に失敗しました/)).toBeVisible()
  await expect(result).toBeHidden()

  const complete = page.waitForRequest(metrics)
  await start.click()
  await stop.click()
  expect((await complete).postDataJSON().segments).toEqual(measured)
  await expect(result).toBeVisible()
  await expect(retry).toBeHidden()
})

test('retell metrics count only the latest measured attempt for each round', async ({ page }) => {
  const measured = ['今日', '昨日', '明日', '来週'].map(w => [{ w, start: 0, end: 1 }])
  let attempt = 0
  await page.route('**/api/asr', route => route.fulfill({ json: { words: measured[attempt++] } }))
  await page.route('**/api/asr', route => route.fulfill({ status: 503 }), { times: 1 })
  await page.route('**/api/attempts/*/metrics', route => route.fulfill({ status: 503 }), { times: 1 })
  await openRetell(page)
  async function record(name) {
    await page.getByRole('button', { name }).click()
    await page.getByRole('button', { name: 'ここで止める' }).click()
  }
  await record(/ラウンド 1/)
  await record('Retry round 1')
  await record(/ラウンド 2/)
  await record(/ラウンド 3/)
  await expect(page.locator('.fluency-stage .error')).toBeVisible()
  const metrics = page.waitForRequest('**/api/attempts/*/metrics')
  await record(/ラウンド 3/)
  expect((await metrics).postDataJSON().segments).toEqual([measured[0], measured[1], measured[3]])
  await expect(page.locator('.fluency-stage .metric-line')).toBeVisible()
})

test('conversation blocks overlapping transcription and releases the microphone on navigation', async ({ page }) => {
  await fakeMicrophone(page)
  let releaseAsr
  const asrGate = new Promise((resolve) => { releaseAsr = resolve })
  let asrRequests = 0
  await page.route('**/api/conversation/tasks', (route) => route.fulfill({ json: [
    { id: 1, title: 'Free talk', register: 'casual' },
  ] }))
  await page.route('**/api/conversation/start', (route) => route.fulfill({ json: {
    conversation_id: 1, opening: 'こんにちは', known_words: 100,
  } }))
  await page.route('**/api/asr', async (route) => {
    asrRequests += 1
    await asrGate
    await route.fulfill({ json: { text: '', low_confidence: true, words: [] } }).catch(() => {})
  })
  await page.route('**/api/tts*', (route) => route.abort())
  await page.goto('/')
  await selectTab(page, 'Conversation')
  await page.getByRole('button', { name: /Free talk/ }).click()
  const talk = page.locator('.talk-button')
  await talk.dispatchEvent('pointerdown', { pointerId: 1 })
  await expect(talk).toContainText('録音中')
  await talk.dispatchEvent('pointerup', { pointerId: 1 })
  await expect(talk).toBeDisabled()
  await talk.dispatchEvent('pointerdown', { pointerId: 2 })
  expect(await page.evaluate(() => window.__microphone.opened)).toBe(1)
  await expect.poll(() => asrRequests).toBe(1)
  releaseAsr()
  await expect(talk).toBeEnabled()
  await talk.dispatchEvent('pointerdown', { pointerId: 3 })
  await expect(talk).toContainText('録音中')
  await selectTab(page, 'Dashboard')
  await expect.poll(() => page.evaluate(() => window.__microphone)).toEqual({ opened: 2, stopped: 2 })
})

for (const first of ['load', 'save']) {
  test(`failed speed change restores the saved speed when ${first} finishes first`, async ({ page }) => {
    let releaseLoad, releaseSave
    const loading = new Promise(resolve => { releaseLoad = resolve })
    const saving = new Promise(resolve => { releaseSave = resolve })
    await page.route('**/api/settings/tts_speed', async route => {
      if (route.request().method() === 'GET') {
        await loading
        return route.fulfill({ json: { key: 'tts_speed', value: 0.75 } })
      }
      await saving
      return route.fulfill({ status: 503 })
    })
    await page.goto('/')
    await page.getByRole('button', { name: 'Settings' }).click()
    const speed = page.getByLabel(/Speed/)
    const loaded = page.waitForRequest('**/api/tts/speakers')
    await speed.selectOption('1.1')
    if (first === 'load') {
      releaseLoad()
      await loaded
      await expect(speed).toHaveValue('1.1')
    }
    releaseSave()
    await expect(page.getByText('Could not save settings.')).toBeVisible()
    releaseLoad()
    await loaded
    await expect(speed).toHaveValue('0.75')
  })
}

test('text-mode session runs end to end degraded', async ({ page }) => {
  let releaseSpeed
  const initialSpeed = new Promise(resolve => { releaseSpeed = resolve })
  await page.route('**/api/settings/tts_speed', async route => {
    if (route.request().method() !== 'GET') return route.continue()
    await initialSpeed
    await route.fulfill({ json: { key: 'tts_speed', value: 1 } })
  })
  let releaseAudio
  const audioGate = new Promise((resolve) => { releaseAudio = resolve })
  await page.addInitScript(() => {
    const play = HTMLMediaElement.prototype.play
    window.playbacks = 0
    HTMLMediaElement.prototype.play = function () {
      window.playbacks++
      return play.call(this)
    }
  })
  await page.route(/\/api\/tts\?/, async (route) => {
    await audioGate
    await route.abort()
  })
  await page.route('**/api/tts/speakers', (route) => route.fulfill({
    json: [{ id: 3, name: 'ずんだもん', style: 'ノーマル' }],
  }))
  await page.goto('/')
  await selectTab(page, 'Session')
  await page.getByRole('button', { name: 'Settings' }).click()
  await page.getByLabel(/Speed/).selectOption('1.1')
  releaseSpeed()
  await page.getByLabel(/Speaker/).selectOption('3')
  await page.getByRole('button', { name: 'Settings' }).click()
  await page.getByRole('button', { name: '練習を始める' }).click()
  await expect(page.getByRole('heading', { name: 'きょうの ことば・復習' })).toBeVisible()
  await page.getByRole('button', { name: /会話/ }).click()
  const draft = page.getByPlaceholder('返事を書く')
  await expect(draft).toBeVisible()
  const replay = page.getByRole('button', { name: 'もう一度聞く' }).first()
  await expect(replay).toBeVisible()
  const replayRequest = page.waitForRequest((request) => new URL(request.url()).pathname === '/api/tts')
  await replay.click()
  const audioUrl = new URL((await replayRequest).url())
  expect(audioUrl.searchParams.get('speed')).toBe('1.1')
  expect(audioUrl.searchParams.get('speaker')).toBe('3')
  await expect(replay).toBeDisabled()
  await replay.click({ force: true })
  expect(await page.evaluate(() => window.playbacks)).toBe(1)
  releaseAudio()
  await draft.fill('こんにちは')
  await page.getByRole('button', { name: '送る' }).click()
  await expect(page.locator('.conversation-turn.learner')).toHaveCount(1)
  await expect(page.locator('.conversation-turn').last()).toContainText('Scripted reply', { timeout: 40_000 })
  await page.getByRole('button', { name: '会話を終えて採点', exact: true }).click()
  await expect(page.getByRole('paragraph').filter({ hasText: 'おつかれさま。会話を保存しました。' })).toBeVisible()
  await page.getByRole('button', { name: '流暢さへ', exact: true }).click()
  await page.getByRole('button', { name: '練習を終える' }).click()
  await expect(page.getByText('Session logged')).toBeVisible()
})

test('hiragana and romaji modes switch independently', async ({ page }) => {
  await page.goto('/')
  await selectTab(page, 'Session')
  await page.getByRole('button', { name: 'Settings' }).click()
  const hiragana = page.getByLabel(/Hiragana/)
  const romaji = page.getByLabel(/Romaji/)
  const start = page.locator('.session-setup button.primary')

  await hiragana.selectOption('off')
  await romaji.selectOption('all')
  await expect(start.locator('.reading-romaji')).toHaveText('renshuu wo hajimeru')
  await expect(start.locator('rt')).toHaveCount(0)

  await hiragana.selectOption('all')
  await romaji.selectOption('off')
  await expect(start.locator('.reading-romaji')).toHaveCount(0)
  await expect(start.locator('rt').first()).toBeVisible()

  await romaji.selectOption('all')
  await selectTab(page, 'Kana')
  await expect(page.locator('label:has(input[type="checkbox"]) .reading-romaji')).toHaveCount(0)
})
