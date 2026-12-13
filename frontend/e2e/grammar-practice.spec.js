import { test, expect } from '@playwright/test'

test('try grammar in context, compare a near miss, and return to the point list', async ({ page }) => {
  const button = (name) => page.getByRole('button', { name, exact: true })
  await page.setViewportSize({ width: 360, height: 800 })
  await page.goto('/')
  await button('Grammar').click()
  const conditionals = page.locator('details').filter({ hasText: 'predictable result' })
  await expect(conditionals.locator('summary rt').first()).toBeAttached()
  await expect(conditionals.locator('p rt')).toHaveCount(0)
  await conditionals.locator('summary').click()
  await expect(conditionals.locator('p rt').first()).toBeVisible()
  await expect(conditionals.locator('p').first().locator('[lang="ja"]')).toHaveText(['〜たら', '〜ば', '〜と', '〜なら'])
  await page.getByLabel('Grammar pattern').fill('下書き')
  await expect(button('Practice in context')).toBeVisible()
  await button('Practice in context').click()

  const practice = page.getByRole('region', { name: 'Grammar practice' })
  const feedback = practice.getByRole('status')
  await expect(page.getByRole('heading', { name: 'Grammar points' })).toBeHidden()
  await expect(practice).toContainText('荷物が')
  await expect(practice).not.toContainText('〜たら')
  await expect(button('Next')).toBeHidden()
  await button('届くと').click()
  await expect(feedback).toContainText(/automatic result/i)
  await expect(feedback).toContainText('〜たら')
  await expect(feedback).toContainText(/request/i)
  await button('Retry').click()
  await expect(practice).not.toContainText('〜たら')
  await expect(button('届くと')).toBeEnabled()

  const answers = [
    ['届いたら', '〜たら', /once it arrives/i],
    ['あれば', '〜ば', /enough/i],
    ['押すと', '〜と', /automatic/i],
    ['登るなら', '〜なら', /before/i],
    ['ことにした', '〜ことにする', /own decision/i],
    ['ようにしています', '〜ようにする', /effort/i],
    ['うちに', '〜うちに', /melt/i],
    ['ばかりです', '〜ばかり', /recent/i],
    ['ということです', '〜ということです', /message/i],
    ['送っていただけませんか', '〜ていただけませんか', /permission/i],
  ]
  for (const [index, [choice, pattern, reason]] of answers.entries()) {
    if (index) await button('Next').click()
    await expect(practice.getByText(`Question ${index + 1} of 10`)).toBeVisible()
    await expect(practice).not.toContainText(pattern)
    await button(choice).click()
    await expect(feedback).toContainText('That fits')
    await expect(feedback).toContainText(pattern)
    await expect(feedback).toContainText(reason)
    expect(await practice.evaluate((el) => el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().right <= innerWidth)).toBe(true)
  }
  await expect(button('Next')).toBeHidden()
  await button('Restart').click()
  await expect(practice.getByText('Question 1 of 10')).toBeVisible()
  await expect(button('届いたら')).toBeEnabled()
  await button('Exit practice').click()
  await expect(page.getByRole('heading', { name: 'Grammar points' })).toBeVisible()
  await expect(page.getByLabel('Grammar pattern')).toHaveValue('下書き')
  await button('First-run checklist').click()
  await expect(button('Save checklist')).toBeVisible()
})

test('local questions still work when the grammar list cannot load', async ({ page }) => {
  await page.route('**/api/grammar', (route) => route.abort())
  await page.goto('/')
  await page.getByRole('button', { name: 'Grammar', exact: true }).click()
  await expect(page.getByText(/Could not reach the backend/)).toBeVisible()
  const start = page.getByRole('button', { name: 'Practice in context' })
  await expect(start).toBeVisible()
  await start.click()
  await page.getByRole('button', { name: '届いたら' }).click()
  await expect(page.getByRole('status')).toContainText('〜たら')
  await page.getByRole('button', { name: 'Exit practice' }).click()
  await expect(page.getByRole('button', { name: 'Retry' })).toBeVisible()
})
