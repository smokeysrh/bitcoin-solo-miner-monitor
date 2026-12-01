import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { api, ApiError, cancelPendingRequests, onUnauthorized } from '@/lib/api'
import { NETWORK_HISTORY_RANGE_KEY, NETWORK_HISTORY_RANGES } from '@/lib/networkHistory'
import type { NetworkHistoryResult } from '@/lib/types'
import RangePicker from '@/components/ui/RangePicker.vue'
import NetworkHistoryCard from './NetworkHistoryCard.vue'

// Card #2632: the Network history card on the Bitcoin page. Only the HTTP-facing api method is mocked; the real card,
// TimeSeriesChart, ErrorState, StaleNotice and formatters render. The canvas is replaced by a stub that keeps the exact
// option the real chart would be drawn with. The server owns the data and the ranges (tests/test_card2632_network_history.py);
// the card must draw exactly what it is given and never turn a failure into an empty chart.
vi.mock('vue-echarts', async () => {
  const { defineComponent, h } = await import('vue')
  return { default: defineComponent({ name: 'VChartStub', props: { option: { type: Object, default: null } }, setup: () => () => h('canvas') }) }
})

interface ChartOption {
  series: { name: string; step: string | false; data: [number, number | null][] }[]
}

const DAY = 86_400
const START = 1_760_000_000
const wrappers: { unmount: () => void }[] = []

function result(over: Partial<NetworkHistoryResult> = {}): NetworkHistoryResult {
  return {
    available: true, message: null, range: '1y', ranges: [...NETWORK_HISTORY_RANGES], source: 'https://mempool.space', fetched_at: Date.now() / 1000,
    stale: false, error: null,
    hashrate: { t: [0, 1, 2, 3, 4].map((i) => START + i * DAY), hashrate_hs: [8.1e20, 8.3e20, 8.2e20, 8.6e20, 8.8e20] },
    difficulty: { t: [START, START + 2 * DAY, START + 4 * DAY], difficulty: [1.1e14, 1.15e14, 1.2e14] },
    ...over,
  }
}
const failure = (message: string) => new ApiError(502, 'network_history_unavailable', message)

interface Deferred<T> { promise: Promise<T>; resolve: (v: T) => void }
function deferred<T>(): Deferred<T> {
  let resolve!: (v: T) => void
  const promise = new Promise<T>((r) => { resolve = r })
  return { promise, resolve }
}

async function mountCard() {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:rest(.*)*', component: { template: '<div />' } }] })
  await router.push('/bitcoin')
  await router.isReady()
  const wrapper = mount(NetworkHistoryCard, { global: { plugins: [router] } })
  wrappers.push(wrapper)
  await flushPromises()
  return wrapper
}
type Card = Awaited<ReturnType<typeof mountCard>>
const charts = (w: Card) => w.findAll('[role="img"]')
const options = (w: Card): ChartOption[] => w.findAllComponents({ name: 'VChartStub' }).map((c) => c.props('option') as unknown as ChartOption)
async function pickRange(w: Card, range: string): Promise<void> {
  w.findComponent(RangePicker).vm.$emit('update:modelValue', range)
  await flushPromises()
}
async function tryAgain(w: Card): Promise<void> {
  const button = w.findAll('button').find((b) => b.text().includes('Try again'))
  expect(button, 'a Try again button is offered').toBeDefined()
  await button!.trigger('click')
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  vi.stubGlobal('fetch', vi.fn(() => { throw new Error('Unexpected transport: tests must mock their endpoint') }))
})
afterEach(() => {
  wrappers.splice(0).forEach((w) => w.unmount())
  cancelPendingRequests(); onUnauthorized(null)
  vi.restoreAllMocks(); vi.unstubAllGlobals()
})

describe('card 2632: Network history card', () => {
  it('asks for the default range once and draws both series, difficulty as steps and hashrate as a line', async () => {
    const load = vi.spyOn(api, 'networkHistory').mockResolvedValue(result())
    const wrapper = await mountCard()
    expect(load).toHaveBeenCalledTimes(1)
    expect(load).toHaveBeenCalledWith('1y', expect.any(AbortSignal))
    expect(wrapper.get('[data-testid="network-history-hashrate"]').find('[role="img"]').attributes('aria-label')).toBe('Bitcoin network hashrate over the last 1y')
    expect(wrapper.get('[data-testid="network-history-difficulty"]').find('[role="img"]').attributes('aria-label')).toBe('Bitcoin network difficulty over the last 1y')
    const [hashrate, difficulty] = options(wrapper)
    expect(hashrate!.series).toHaveLength(1)
    expect(hashrate!.series[0]!.data.map((p) => p[1])).toEqual([8.1e20, 8.3e20, 8.2e20, 8.6e20, 8.8e20])
    expect(hashrate!.series[0]!.step).toBe(false)
    expect(difficulty!.series[0]!.data.map((p) => p[1])).toEqual([1.1e14, 1.15e14, 1.2e14])
    expect(difficulty!.series[0]!.step).toBe('end')
    expect(wrapper.text()).toContain('View data (5 points)')
    expect(wrapper.text()).toContain('View data (3 points)')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('offers the four ranges, remembers the chosen one and asks the server for it', async () => {
    const load = vi.spyOn(api, 'networkHistory').mockImplementation(async (range) => result({ range }))
    const wrapper = await mountCard()
    expect(wrapper.get('[role="radiogroup"]').findAll('[role="radio"]').map((r) => r.text())).toEqual(['90d', '180d', '1y', '2y'])
    await pickRange(wrapper, '2y')
    expect(load).toHaveBeenLastCalledWith('2y', expect.any(AbortSignal))
    expect(localStorage.getItem(NETWORK_HISTORY_RANGE_KEY)).toBe('2y')
    expect(charts(wrapper).map((c) => c.attributes('aria-label'))).toEqual(['Bitcoin network hashrate over the last 2y', 'Bitcoin network difficulty over the last 2y'])

    wrappers.splice(0).forEach((w) => w.unmount())
    await mountCard()
    expect(load).toHaveBeenLastCalledWith('2y', expect.any(AbortSignal))
  })

  it('starts from the default when the remembered range is not one that is offered', async () => {
    localStorage.setItem(NETWORK_HISTORY_RANGE_KEY, 'forever')
    const load = vi.spyOn(api, 'networkHistory').mockResolvedValue(result())
    await mountCard()
    expect(load).toHaveBeenCalledWith('1y', expect.any(AbortSignal))
  })

  it('drops the old range\'s charts while the new range loads, so they never sit under the wrong picker', async () => {
    const pending = deferred<NetworkHistoryResult>()
    const load = vi.spyOn(api, 'networkHistory').mockResolvedValueOnce(result())
    const wrapper = await mountCard()
    expect(charts(wrapper)).toHaveLength(2)
    load.mockReturnValueOnce(pending.promise)
    await pickRange(wrapper, '90d')
    expect(charts(wrapper)).toHaveLength(0)
    pending.resolve(result({ range: '90d' }))
    await flushPromises()
    expect(charts(wrapper)).toHaveLength(2)
    expect(charts(wrapper)[0]!.attributes('aria-label')).toContain('90d')
  })

  it('ignores a late answer for a range that is no longer chosen', async () => {
    const slow = deferred<NetworkHistoryResult>()
    const load = vi.spyOn(api, 'networkHistory').mockReturnValueOnce(slow.promise)
    const wrapper = await mountCard() // the 1y request is still pending
    load.mockResolvedValueOnce(result({ range: '90d' }))
    await pickRange(wrapper, '90d')
    expect(charts(wrapper)[0]!.attributes('aria-label')).toContain('90d')
    slow.resolve(result({ range: '1y' }))
    await flushPromises()
    expect(charts(wrapper)).toHaveLength(2)
    expect(charts(wrapper)[0]!.attributes('aria-label')).toContain('90d')
    expect(charts(wrapper)[0]!.attributes('aria-label')).not.toContain('1y')
  })

  it('says where the data comes from, and that demo data is not real', async () => {
    vi.spyOn(api, 'networkHistory').mockResolvedValue(result())
    expect((await mountCard()).text()).toMatch(/Source: mempool\.space, checked /)
    wrappers.splice(0).forEach((w) => w.unmount())
    vi.spyOn(api, 'networkHistory').mockResolvedValue(result({ source: 'demo' }))
    const demo = await mountCard()
    expect(demo.text()).toContain('Demo data, not the real network.')
    expect(demo.text()).not.toContain('mempool.space')
  })

  it('outside lookups off shows the plain message and a way to Settings, not an error or an empty chart', async () => {
    const message = 'Outside lookups are turned off. Turn on “Use mempool.space” in Settings > Node & pool to see network history.'
    vi.spyOn(api, 'networkHistory').mockResolvedValue(result({ available: false, message, source: null, fetched_at: null, hashrate: { t: [], hashrate_hs: [] }, difficulty: { t: [], difficulty: [] } }))
    const wrapper = await mountCard()
    expect(wrapper.get('[data-testid="network-history-off"]').text()).toContain(message)
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('No history for this range yet')
    expect(charts(wrapper)).toHaveLength(0)
    expect(wrapper.find('a[href="/settings/sources"]').exists()).toBe(true)
  })

  it('a failed load is an error with retry, never an empty chart; retry recovers', async () => {
    const load = vi.spyOn(api, 'networkHistory').mockRejectedValue(failure('Could not read network history from https://mempool.space: timed out'))
    const wrapper = await mountCard()
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('timed out')
    expect(wrapper.text()).not.toContain('No history for this range yet')
    expect(charts(wrapper)).toHaveLength(0)
    load.mockResolvedValue(result())
    await tryAgain(wrapper)
    expect(charts(wrapper)).toHaveLength(2)
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('timed out')
  })

  it('a failed load for a new range is an error, not the previous range\'s charts', async () => {
    const load = vi.spyOn(api, 'networkHistory').mockResolvedValueOnce(result())
    const wrapper = await mountCard()
    load.mockRejectedValueOnce(failure('still down'))
    await pickRange(wrapper, '180d')
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    expect(charts(wrapper)).toHaveLength(0)
  })

  it('an answer that could not be refreshed stays visible under a stale notice; retry clears it', async () => {
    const load = vi.spyOn(api, 'networkHistory').mockResolvedValue(result({ stale: true, error: 'Could not read network history from https://mempool.space: connection refused' }))
    const wrapper = await mountCard()
    expect(wrapper.text()).toContain('could not be loaded or refreshed')
    expect(wrapper.text()).toContain('connection refused')
    expect(charts(wrapper)).toHaveLength(2)
    load.mockResolvedValue(result())
    await tryAgain(wrapper)
    expect(wrapper.text()).not.toContain('could not be loaded or refreshed')
    expect(charts(wrapper)).toHaveLength(2)
  })

  it('a client-side failed retry after a good load keeps the charts and shows the stale notice', async () => {
    const load = vi.spyOn(api, 'networkHistory').mockResolvedValue(result({ stale: true, error: 'old failure' }))
    const wrapper = await mountCard()
    load.mockRejectedValue(failure('still down'))
    await tryAgain(wrapper)
    expect(charts(wrapper)).toHaveLength(2)
    expect(wrapper.text()).toContain('still down')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('a series with fewer than two points says so for that chart only, and the other still draws', async () => {
    vi.spyOn(api, 'networkHistory').mockResolvedValue(result({ difficulty: { t: [START], difficulty: [1.1e14] } }))
    const wrapper = await mountCard()
    expect(wrapper.get('[data-testid="network-history-hashrate"]').find('[role="img"]').exists()).toBe(true)
    const difficulty = wrapper.get('[data-testid="network-history-difficulty"]')
    expect(difficulty.find('[role="img"]').exists()).toBe(false)
    expect(difficulty.text()).toContain('No history for this range yet')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })
})
