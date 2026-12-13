import { test as base, expect } from '@playwright/test'

export { expect }
export const test = base.extend({
  context: async ({ context }, use) => {
    const api = context.request
    await api.post('/api/e2e/learner', { failOnStatusCode: true })
    try {
      await use(context)
    } finally {
      await api.delete('/api/e2e/learner', { failOnStatusCode: true })
    }
  },
})
