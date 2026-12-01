import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

// Card 2632: the Network history card on the Bitcoin page. The demo serves a fixed synthetic history (no outside
// call), so these tests need no network access.

const PAGE_ROUTE = '/bitcoin'
const HISTORY_ROUTE = '**/api/v1/network/history*'
const DEMO_DAILY_POINTS: Record<string, number> = { '90d': 91, '1y': 366 } // one a day, today included
const THEMES = ['dark', 'amoled', 'light'] as const
const MIN_CHART_WIDTH_PX = 200
const OVERFLOW_TOLERANCE_PX = 2
const RANGE_KEY = 'bsmm.bitcoin.historyRange'

test.beforeEach(async ({ page, request }) => {
  await request.patch('/api/v1/settings', { data: { ui: { theme: 'dark' } } })
  await page.addInitScript(() => localStorage.clear())
})

/** Collects page errors and failed API calls so a quietly broken page cannot pass. */
function watch(page: Page): { errors: string[] } {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`))
  page.on('console', (m) => m.type() === 'error' && errors.push(`console: ${m.text()}`))
  page.on('response', (r) => r.status() >= 400 && r.url().includes('/api/') && errors.push(`http ${r.status()} ${r.url()}`))
  return { errors }
}

const card = (page: Page) => page.getByRole('region', { name: 'Network history', exact: true })
const hashrate = (page: Page) => page.getByTestId('network-history-hashrate')
const difficulty = (page: Page) => page.getByTestId('network-history-difficulty')

test('desktop: both charts draw the demo history and the footnote says it is demo data', async ({ page }) => {
  const w = watch(page)
  await page.goto(PAGE_ROUTE)
  await expect(card(page)).toBeVisible()
  await expect(hashrate(page).getByRole('img')).toHaveAttribute('aria-label', 'Bitcoin network hashrate over the last 1y')
  await expect(difficulty(page).getByRole('img')).toHaveAttribute('aria-label', 'Bitcoin network difficulty over the last 1y')
  await expect(hashrate(page).getByText(`View data (${DEMO_DAILY_POINTS['1y']} points)`)).toBeVisible()
  await expect(difficulty(page).getByText(/View data \(\d+ points\)/)).toBeVisible()
  for (const chart of [hashrate(page), difficulty(page)]) {
    const box = await chart.locator('canvas').first().boundingBox()
    expect(box?.width ?? 0).toBeGreaterThan(MIN_CHART_WIDTH_PX)
  }
  await expect(card(page)).toContainText('Demo data, not the real network.')
  await expect(card(page).getByRole('alert')).toHaveCount(0)
  await expect(page.getByText('No history for this range yet')).toHaveCount(0)
  expect(w.errors).toEqual([])
})

test('desktop: choosing another range redraws both charts and is remembered', async ({ page }) => {
  await page.goto(PAGE_ROUTE)
  await expect(hashrate(page).getByRole('img')).toBeVisible()
  await card(page).getByRole('radio', { name: '90d' }).click()
  await expect(hashrate(page).getByRole('img')).toHaveAttribute('aria-label', 'Bitcoin network hashrate over the last 90d')
  await expect(difficulty(page).getByRole('img')).toHaveAttribute('aria-label', 'Bitcoin network difficulty over the last 90d')
  await expect(hashrate(page).getByText(`View data (${DEMO_DAILY_POINTS['90d']} points)`)).toBeVisible()
  expect(await page.evaluate((key) => localStorage.getItem(key), RANGE_KEY)).toBe('90d')
})

for (const theme of THEMES) {
  test(`desktop: the card has no colour-contrast problems in the ${theme} theme`, async ({ page, request }) => {
    await request.patch('/api/v1/settings', { data: { ui: { theme } } })
    await page.goto(PAGE_ROUTE)
    await expect(hashrate(page).getByRole('img')).toBeVisible()
    await expect(difficulty(page).getByRole('img')).toBeVisible()
    const results = await new AxeBuilder({ page }).include('[aria-label="Network history"]').withRules(['color-contrast']).analyze()
    expect(results.violations).toEqual([])
  })
}

test('desktop: outside lookups off reads as a plain message with a way to Settings, not as an error', async ({ page }) => {
  await page.route(HISTORY_ROUTE, (route) =>
    route.fulfill({
      json: {
        available: false, message: 'This app is running in offline mode, so it does not ask mempool.space for network history.', range: '1y',
        ranges: ['90d', '180d', '1y', '2y'], hashrate: { t: [], hashrate_hs: [] }, difficulty: { t: [], difficulty: [] },
        source: null, fetched_at: null, stale: false, error: null,
      },
    }))
  await page.goto(PAGE_ROUTE)
  await expect(page.getByTestId('network-history-off')).toContainText('offline mode')
  await expect(page.getByTestId('network-history-off').getByRole('link', { name: 'Open data source settings' })).toHaveAttribute('href', '/settings/sources')
  await expect(card(page).getByRole('alert')).toHaveCount(0)
  await expect(card(page).getByRole('img')).toHaveCount(0)
  const results = await new AxeBuilder({ page }).include('[aria-label="Network history"]').withRules(['color-contrast']).analyze()
  expect(results.violations).toEqual([])
})

test('desktop: a failed load is an error with a way to retry, not an empty chart', async ({ page }) => {
  await page.route(HISTORY_ROUTE, (route) =>
    route.fulfill({ status: 502, json: { error: { code: 'network_history_unavailable', message: 'Could not read network history from https://mempool.space: timed out', status: 502 } } }))
  await page.goto(PAGE_ROUTE)
  await expect(card(page).getByRole('alert')).toContainText('timed out')
  await expect(card(page).getByRole('button', { name: 'Try again' })).toBeVisible()
  await expect(card(page).getByRole('img')).toHaveCount(0)
  await expect(page.getByText('No history for this range yet')).toHaveCount(0)
})

test('phone: the charts stack, fit the screen and the range choices are reachable @phone', async ({ page }) => {
  await page.goto(PAGE_ROUTE)
  await expect(hashrate(page).getByRole('img')).toBeVisible()
  await expect(difficulty(page).getByRole('img')).toBeVisible()
  const viewport = page.viewportSize()
  expect(viewport).not.toBeNull()
  const cardBox = await card(page).boundingBox()
  const hashrateBox = await hashrate(page).boundingBox()
  const difficultyBox = await difficulty(page).boundingBox()
  for (const box of [cardBox, hashrateBox, difficultyBox]) {
    expect(box).not.toBeNull()
    expect(box!.x).toBeGreaterThanOrEqual(0)
    expect(box!.x + box!.width).toBeLessThanOrEqual(viewport!.width + OVERFLOW_TOLERANCE_PX)
  }
  expect(difficultyBox!.y).toBeGreaterThanOrEqual(hashrateBox!.y + hashrateBox!.height - OVERFLOW_TOLERANCE_PX) // stacked, not side by side
  for (const name of ['90d', '180d', '1y', '2y']) await expect(card(page).getByRole('radio', { name })).toBeVisible()
  await card(page).getByRole('radio', { name: '2y' }).click()
  await expect(hashrate(page).getByRole('img')).toHaveAttribute('aria-label', 'Bitcoin network hashrate over the last 2y')
})
