import { test, expect } from '@playwright/test'

const button = (page, name) => page.getByRole('button', { name, exact: true })

async function start(page) {
  await page.route('**/api/attempts/*/grade', (route) => route.fulfill({ status: 503 }))
  await page.goto('/')
  await button(page, 'Conversation').click()
  await page.getByRole('button', { name: /週末の予定/ }).click()
}

test('a learner can retry and update a self-check even when grading fails', async ({ page }) => {
  await start(page)
  const goal = 'I can invite a friend out and suggest a time and place to meet.'
  await expect(page.getByText(goal, { exact: true })).toBeVisible()
  await page.getByLabel('返事を書く').fill('週末は映画を見ます。')
  await button(page, '送る').click()
  const finish = page.waitForResponse('**/api/conversation/*/finish')
  await button(page, '会話を終わる').click()
  const { attempt_id } = await (await finish).json()
  await expect(page.getByRole('paragraph').filter({ hasText: '採点できませんでした。' })).toBeVisible()
  const check = page.getByRole('group', { name: 'Self-check' })
  await expect(check).toContainText('Did you accomplish the task?')
  await expect(page.getByText(goal, { exact: true })).toBeVisible()
  const endpoint = `**/api/attempts/${attempt_id}/outcome`
  await page.route(endpoint, (route) => route.fulfill({ status: 503 }), { times: 1 })
  const helped = button(page, 'With help')
  await helped.click()
  await expect(check.getByRole('alert')).toContainText('Could not save')
  await expect(helped).toHaveAttribute('aria-pressed', 'false')
  await button(page, 'Retry').click()
  await expect(helped).toHaveAttribute('aria-pressed', 'true')
  await button(page, 'Without help').click()
  await expect(button(page, 'Without help')).toHaveAttribute('aria-pressed', 'true')
  await expect(helped).toHaveAttribute('aria-pressed', 'false')
  await expect(button(page, 'Not yet')).toBeEnabled()

  await button(page, 'Dashboard').click()
  const history = page.getByRole('region', { name: 'Conversation self-checks' })
  const row = history.getByRole('row', { name: /週末の予定/ })
  await expect(row.getByRole('cell')).toHaveText(['1', '0', '0'])
})

test('an opening alone or a failed send does not prompt for a self-check', async ({ page }) => {
  await page.route('**/api/conversation/*/turn', (route) => route.fulfill({ status: 503 }))
  for (const send of [false, true]) {
    await start(page)
    if (send) {
      await page.getByLabel('返事を書く').fill('週末は映画を見ます。')
      await button(page, '送る').click()
    }
    await button(page, '会話を終わる').click()
    await expect(page.getByRole('paragraph').filter({ hasText: '会話を保存しました。' })).toBeVisible()
    await expect(page.getByRole('group', { name: 'Self-check' })).toHaveCount(0)
  }
})

test('a lost finish response can be retried for the same conversation', async ({ page }) => {
  await start(page)
  await page.getByLabel('返事を書く').fill('日曜はどう？')
  await button(page, '送る').click()
  await expect(page.locator('.conversation-turn').last()).toContainText('Scripted reply')
  let attemptId = 0
  await page.route('**/api/conversation/*/finish', async route => {
    const completed = await route.fetch()
    attemptId = (await completed.json()).attempt_id
    await route.abort()
  }, { times: 1 })
  await button(page, '会話を終わる').click()
  await expect(page.getByRole('alert')).toContainText('Could not confirm')
  expect(attemptId).toBeGreaterThan(0)
  await expect(page.getByRole('group', { name: 'Self-check' })).toHaveCount(0)
  await expect(page.locator('.conversation-turn.learner')).toContainText('日曜はどう？')
  await button(page, 'Retry finish').click()
  const saved = page.waitForResponse(`**/api/attempts/${attemptId}/outcome`)
  await button(page, 'With help').click()
  expect((await saved).ok()).toBe(true)
  await expect(button(page, 'With help')).toHaveAttribute('aria-pressed', 'true')
})

test('the session can skip self-checks without revealing a correction or prompting on retell', async ({ page }) => {
  const correction = { id: 52, type: 'lexical', learner_form: '写真を作ります。',
    corrected_form: '写真を撮ります。', note: '撮るを使います。' }
  await page.route('**/api/attempts/*/grade', route => route.fulfill({ json: { errors: [correction] } }))
  await page.route('**/api/errors/accept', route => route.fulfill({ json: { ok: true } }))
  const ratings = []
  page.on('request', request => {
    if (request.url().endsWith('/outcome')) ratings.push(request.url())
  })
  await page.goto('/')
  await button(page, 'Session').click()
  await button(page, '練習を始める').click()
  await page.getByRole('button', { name: /会話/ }).click()
  await page.getByLabel('返事を書く').fill(correction.learner_form)
  await button(page, '送る').click()
  await button(page, '会話を終えて採点').click()
  await button(page, '復習に追加').click()
  await expect(button(page, '答えを見る')).toBeVisible()
  const check = page.getByRole('group', { name: 'Self-check' })
  await expect(check).toBeVisible()
  await expect(page.getByRole('main')).not.toContainText(correction.corrected_form)
  await expect(page.getByRole('main')).not.toContainText(correction.note)
  await button(page, '流暢さへ').click()
  await expect(page.getByText('ROUND 1 / 3')).toBeVisible()
  await expect(check).toHaveCount(0)
  expect(ratings).toEqual([])
})

test('self-check history can fail and retry without blocking other dashboard data', async ({ page }) => {
  await page.route('**/api/outcomes', (route) => route.fulfill({ json: [
    { task_id: 9, title: 'お弁当', independent: 2, with_help: 3, not_yet: 1 },
  ] }))
  await page.route('**/api/outcomes', (route) => route.fulfill({ status: 503 }), { times: 1 })
  await page.goto('/')
  const history = page.getByRole('region', { name: 'Conversation self-checks' })
  await expect(history.getByRole('alert')).toContainText('Could not load')
  await expect(page.getByRole('heading', { name: 'Your speaking' })).toBeVisible()
  await expect(button(page, 'Start practice')).toBeEnabled()
  await history.getByRole('button', { name: 'Retry' }).click()
  await expect(history.getByRole('columnheader')).toHaveText(['Scenario', 'Without help', 'With help', 'Not yet'])
  await expect(history.getByRole('row', { name: /お弁当/ }).getByRole('cell')).toHaveText(['2', '3', '1'])
  await expect(history.locator('tbody th rt').first()).toBeVisible()
})
