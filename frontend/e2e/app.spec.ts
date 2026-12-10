import { expect, test, type Page } from '@playwright/test'

type TestPage = Page & { errors: string[]; allowed: string[] }

// Fail any test whose page logs an error or throws: catches broken renders the
// assertions themselves might not look at.
test.beforeEach(async ({ page }) => {
  const p = page as TestPage
  p.errors = []
  // A 404 is expected when a test asks for something that doesn't exist; anything else
  // (500s, JS errors) fails the test unless the test allows it.
  p.allowed = ['status of 404']
  page.on('pageerror', (e) => p.errors.push(e.message))
  page.on('console', (m) => {
    if (m.type() === 'error' && !p.allowed.some((a) => m.text().includes(a))) p.errors.push(m.text())
  })
})
test.afterEach(async ({ page }) => {
  expect((page as TestPage).errors).toEqual([])
})

const rows = (page: Page) => page.locator('table tbody tr')

async function pickPlayer(page: Page, slot: number, query: string) {
  const box = page.getByRole('combobox').nth(slot)
  await box.fill(query)
  const option = page.getByRole('option').first()
  await expect(option).toBeVisible()
  const name = (await option.locator('span.font-medium').first().textContent())!.trim()
  await option.click()
  return name
}

test('projections page lists players and filters by every position', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: /Week \d+ projections/ })).toBeVisible()
  await expect(rows(page).first()).toBeVisible()
  for (const pos of ['QB', 'RB', 'WR', 'TE', 'K', 'DEF']) {
    const tab = page.getByRole('tab', { name: pos, exact: true })
    await tab.click()
    await expect(tab).toHaveAttribute('aria-selected', 'true')
    // The previous position's rows stay up until the new ones arrive, so poll.
    const badges = rows(page).locator('td span.rounded-md')
    await expect.poll(async () => new Set((await badges.allTextContents()).map((b) => b.trim())))
      .toEqual(new Set([pos]))
    expect(await badges.count()).toBeGreaterThan(5)
  }
  // Defenses are named "<Team> D/ST"; every team playing this week has one.
  const names = await rows(page).locator('td .font-semibold').allTextContents()
  expect(names.every((n) => n.includes('D/ST'))).toBe(true)
})

test('week selector switches the projected week', async ({ page }) => {
  await page.goto('/')
  const week = page.getByLabel('Week')
  await expect(rows(page).first()).toBeVisible()
  const options = await week.locator('option').allTextContents()
  expect(options.length).toBeGreaterThan(1)
  await week.selectOption({ label: options[1] })
  await expect(page.getByRole('heading', { name: `${options[1]} projections` })).toBeVisible()
})

test('player search is forgiving and opens the player page', async ({ page }) => {
  await page.goto('/player/00-0036900')
  await expect(page.getByRole('heading', { name: "Ja'Marr Chase" })).toBeVisible()
  await page.getByRole('combobox').fill('amonra')  // no hyphen, no space
  await page.getByRole('option', { name: /Amon-Ra St\. Brown/ }).click()
  await expect(page.getByRole('heading', { name: 'Amon-Ra St. Brown' })).toBeVisible()
  await expect(page.getByText('Rest of season')).toBeVisible()
})

test('a team defense has a full player page', async ({ page }) => {
  await page.goto('/player/DET')
  await expect(page.getByRole('heading', { name: 'Detroit Lions D/ST' })).toBeVisible()
  await expect(page.getByText('Recent games')).toBeVisible()
  await expect(page.getByText('Rest of season')).toBeVisible()
})

test('start/sit: pick two players and get a recommendation that sums to 100%', async ({ page }) => {
  await page.goto('/start-sit')
  await expect(page.getByRole('heading', { name: 'Start / Sit' })).toBeVisible()
  const a = await pickPlayer(page, 0, 'chase')
  const b = await pickPlayer(page, 1, 'dst')  // position alias: any defense
  await expect(page.getByText(a).first()).toBeVisible()
  await expect(page.getByText(b).first()).toBeVisible()
  const start = page.locator('section').filter({ hasText: 'Outscores' })
  await expect(start).toBeVisible()
  const pcts = (await start.getByText(/^\d+%$/).allTextContents()).map((t) => parseInt(t))
  expect(pcts).toHaveLength(2)
  expect(pcts[0] + pcts[1]).toBeGreaterThanOrEqual(99)
  expect(pcts[0] + pcts[1]).toBeLessThanOrEqual(101)
  // The URL carries the pick, so the comparison survives a reload.
  await page.reload()
  await expect(page.locator('section').filter({ hasText: 'Outscores' })).toBeVisible()
})

test('trade evaluator simulates a two-team trade', async ({ page }) => {
  await page.goto('/trade')
  const teamA = page.getByLabel('Team A')
  const teamB = page.getByLabel('Team B')
  await expect(teamA.locator('option')).not.toHaveCount(1)
  const evaluate = page.getByRole('button', { name: 'Evaluate trade' })
  await expect(evaluate).toBeDisabled()
  await teamA.selectOption({ index: 1 })
  await teamB.selectOption({ index: 1 })
  // Tick the first player on each side.
  const lists = page.locator('ul').filter({ has: page.locator('input[type=checkbox]') })
  await lists.nth(0).locator('label').first().click()
  await lists.nth(1).locator('label').first().click()
  await expect(evaluate).toBeEnabled()
  await evaluate.click()
  await expect(page.getByText('Playoff odds').first()).toBeVisible({ timeout: 45_000 })
  await expect(page.getByText('Points left').first()).toBeVisible()
})

test('playoff odds table covers every team and the probabilities add up', async ({ page }) => {
  await page.goto('/playoffs')
  await expect(page.getByRole('heading', { name: 'Playoff odds' })).toBeVisible()
  const table = page.locator('table').first()
  await expect(table.locator('tbody tr')).toHaveCount(8, { timeout: 45_000 })
  // Column 4 is "make playoffs": the shares must sum to the number of playoff spots (6).
  const cells = await table.locator('tbody tr').evaluateAll((trs) =>
    trs.map((tr) => tr.querySelectorAll('td')[3]?.textContent ?? ''))
  const total = cells.map((c) => parseFloat(c.replace(/[^\d.]/g, ''))).reduce((s, v) => s + v, 0)
  expect(Math.abs(total - 600)).toBeLessThan(3)  // rounding of displayed percents
  await expect(page.getByText('Final seed distribution')).toBeVisible()
})

test('a rate-limited request says how long to wait', async ({ page }) => {
  ;(page as TestPage).allowed.push('status of 429')
  await page.route('**/league/playoff-odds**', (route) => route.fulfill({
    status: 429, headers: { 'Retry-After': '120' }, contentType: 'application/json',
    body: JSON.stringify({ detail: "That's a lot of simulations in a short time. Try again in 2 minutes." }),
  }))
  await page.goto('/playoffs')
  const alert = page.getByRole('alert')
  await expect(alert).toContainText('Slow down')
  await expect(alert).toContainText('Try again in 2 minutes.')
})

test('theme toggle switches between light and dark and persists', async ({ page }) => {
  await page.goto('/')
  const html = page.locator('html')
  const before = await html.getAttribute('data-theme')
  await page.getByRole('button', { name: /theme|light|dark/i }).click()
  await expect(html).not.toHaveAttribute('data-theme', before ?? '')
  const after = await html.getAttribute('data-theme')
  await page.reload()
  await expect(html).toHaveAttribute('data-theme', after ?? '')
})

test('unknown routes and players fail gracefully', async ({ page }) => {
  await page.goto('/player/not-a-player')
  await expect(page.locator('body')).not.toBeEmpty()
  await expect(page.getByRole('navigation').first()).toBeVisible()
})

test('leaderboard shows who rosters each player and filters by owner', async ({ page }) => {
  await page.goto('/')
  const tags = rows(page).getByTestId('owner-tag')
  await expect(tags.first()).toBeVisible()
  expect(await tags.count()).toBe(await rows(page).count()) // every row is labelled

  const show = page.getByRole('combobox', { name: 'Show players' })
  await show.selectOption('available')
  await expect(rows(page).first()).toBeVisible()
  await expect.poll(async () => new Set(await tags.allTextContents())).toEqual(new Set(['FA']))

  await show.selectOption('mine')
  await expect.poll(async () => new Set(await tags.allTextContents())).toEqual(new Set(['You']))

  // The player page says who owns the player too.
  const first = rows(page).first().getByRole('link')
  const name = (await first.textContent())!.trim()
  await first.click()
  await expect(page.getByRole('heading', { name })).toBeVisible()
  await expect(page.getByTestId('owner-tag')).toHaveText('Your team')
})
