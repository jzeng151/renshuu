import { test, expect } from '@playwright/test'

const phrase = {
  learner_form: '海で写真を作りました。',
  corrected_form: '海で写真を撮りました。',
  note: '写真には「撮る」を使います。',
}

test('accepting a correction prompts recall before revealing the phrase', async ({ page }) => {
  const button = (name) => page.getByRole('button', { name, exact: true })
  await page.route('**/api/conversation/tasks', (route) => route.fulfill({ json: [
    { id: 'trip', title: '旅行の話', register: 'polite' },
  ] }))
  await page.route('**/api/conversation/start', (route) => route.fulfill({ json: {
    conversation_id: 5, opening: '海で何をしましたか。', known_words: 100,
  } }))
  await page.route('**/api/conversation/5/finish', (route) => route.fulfill({ json: { attempt_id: 6 } }))
  await page.route('**/api/attempts/6/grade', (route) => route.fulfill({ json: {
    errors: [{ id: 7421, type: 'lexical', ...phrase }], register_ok: true,
  } }))
  const attempts = []
  let release
  const pending = new Promise((resolve) => { release = resolve })
  await page.route('**/api/errors/accept', async (route) => {
    attempts.push(route.request().postDataJSON())
    if (attempts.length === 1) return route.fulfill({ status: 503 })
    await pending
    await route.fulfill({ json: { ok: true } })
  })

  await page.goto('/')
  await button('Conversation').click()
  await button('旅行の話 · polite').click()
  await button('会話を終わる').click()
  const feedback = page.getByRole('article')
  const add = button('復習に追加')
  await add.click()
  await expect(feedback).toContainText('復習に追加できませんでした。')
  await expect(feedback).toContainText(phrase.corrected_form)
  await add.click()
  await expect(add).toBeDisabled()
  release()
  await expect(feedback).toContainText('もう一度言ってみましょう。')
  await expect(feedback).toContainText(phrase.learner_form)
  await expect(feedback).not.toContainText(phrase.corrected_form)
  await expect(feedback).not.toContainText(phrase.note)
  await button('答えを見る').click()
  await expect(feedback).toContainText(phrase.corrected_form)
  await expect(feedback).toContainText(phrase.note)
  await expect(add).toHaveCount(0)
  expect(attempts).toEqual([{ error_id: 7421 }, { error_id: 7421 }])
})

test('Reviews only allows rating the correction after loading and revealing it', async ({ page }) => {
  const button = (name) => page.getByRole('button', { name, exact: true })
  const card = { item_type: 'correction', item_id: '7421', direction: 'production' }
  const scene = '旅行の思い出を話す'
  const ratings = []
  await page.route('**/api/reviews/due?limit=20', (route) => route.fulfill({
    json: ratings.length ? [] : [card],
  }))
  await page.route('**/api/items/correction/7421', (route) => route.fulfill({ json: {
    item_type: 'correction', ...phrase, error_type: 'lexical', scene, register: 'polite',
  } }))
  await page.route('**/api/items/correction/7421', (route) => route.fulfill({ status: 503 }), { times: 1 })
  await page.route('**/api/reviews/answer', (route) => {
    ratings.push(route.request().postDataJSON())
    return route.fulfill({ json: { state: 'Review', due: '2026-12-14' } })
  })

  await page.goto('/')
  await button('Reviews').click()
  const main = page.getByRole('main')
  await expect(button('再試行')).toBeVisible()
  await expect(main).not.toContainText(card.item_id)
  await expect(button('答えを見る')).toHaveCount(0)
  await expect(button('できた')).toHaveCount(0)
  await button('再試行').click()
  await expect(main).toContainText(scene)
  await expect(main).toContainText(phrase.learner_form)
  await expect(main).toContainText('正しく言い直しましょう。')
  await expect(main).not.toContainText(phrase.corrected_form)
  await expect(main).not.toContainText(phrase.note)
  await expect(button('答えを聞く')).toHaveCount(0)
  await expect(button('できた')).toHaveCount(0)
  await button('答えを見る').click()
  await expect(main).toContainText(phrase.corrected_form)
  await expect(main).toContainText(phrase.note)
  let releaseAudio
  const pendingAudio = new Promise((resolve) => { releaseAudio = resolve })
  await page.route(/\/api\/tts\?/, async (route) => {
    await pendingAudio
    await route.abort()
  })
  const audio = page.waitForRequest(/\/api\/tts\?/)
  await button('答えを聞く').click()
  expect(new URL((await audio).url()).searchParams.get('text')).toBe(phrase.corrected_form)
  await button('できた').click()
  releaseAudio()
  await expect(main).toContainText('今日の復習はありません。')
  expect(ratings).toEqual([{ ...card, rating: 3, request_id: expect.any(String) }])
})

test('embedded correction keeps feedback open while saving and hides target hints', async ({ page }) => {
  const button = (name) => page.getByRole('button', { name, exact: true })
  await page.route('**/api/attempts/*/grade', route => route.fulfill({ json: {
    errors: [{ id: 350, type: 'register', learner_form: 'わかった',
               corrected_form: '承知いたしました', note: '取引先には敬語を使います。' }], register_ok: false,
  } }))
  let release
  const pending = new Promise(resolve => { release = resolve })
  await page.route('**/api/errors/accept', async route => {
    await pending
    await route.fulfill({ json: { ok: true } })
  })
  await page.goto('/')
  await button('Session').click()
  await page.getByLabel('Practice scenario').selectOption({ label: '会議の日程調整' })
  await button('練習を始める').click()
  await button('Next word').click()
  await button('Next word').click()
  await button('Add to reviews').click()
  await expect(page.locator('.target-words')).toContainText('承知いたしました')
  await page.getByRole('button', { name: /会話/ }).click()
  await button('会話を終えて採点').click()
  await button('復習に追加').click()
  try {
    await expect(button('流暢さへ')).toBeDisabled()
    await expect(page.locator('.lesson-goals button').last()).toBeDisabled()
  } finally { release() }
  await expect(button('答えを見る')).toBeVisible()
  await expect(page.getByRole('main')).not.toContainText('承知いたしました')
  await expect(button('流暢さへ')).toBeEnabled()
})
