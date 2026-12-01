<script setup lang="ts">
import { useStorage } from '@vueuse/core'
import { LineChart, Unplug } from 'lucide-vue-next'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Button from '@/components/ui/Button.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import MetricCard from '@/components/ui/MetricCard.vue'
import RangePicker from '@/components/ui/RangePicker.vue'
import Skeleton from '@/components/ui/Skeleton.vue'
import StaleNotice from '@/components/ui/StaleNotice.vue'
import { useFmt } from '@/composables/useFmt'
import { api } from '@/lib/api'
import { DEFAULT_NETWORK_HISTORY_RANGE, NETWORK_HISTORY_RANGE_KEY, NETWORK_HISTORY_RANGES } from '@/lib/networkHistory'
import type { NetworkHistoryResult } from '@/lib/types'
import TimeSeriesChart, { type ChartSeries } from './TimeSeriesChart.vue'

/**
 * Bitcoin network hashrate and difficulty over a past range. One request answers both charts and the server caches it,
 * so this loads on mount and when the range changes, never on a timer. A failed load is an error, never an empty chart;
 * a failed refresh keeps the last answer under a stale notice.
 */
const CHART_HEIGHT = 240
const MIN_POINTS = 2 // a line needs two points; fewer is "nothing to draw yet"

const fmt = useFmt()
const stored = useStorage(NETWORK_HISTORY_RANGE_KEY, DEFAULT_NETWORK_HISTORY_RANGE)
const range = computed({
  get: () => (NETWORK_HISTORY_RANGES.includes(stored.value) ? stored.value : DEFAULT_NETWORK_HISTORY_RANGE),
  set: (v: string) => {
    stored.value = v
  },
})

const data = ref<NetworkHistoryResult | null>(null)
const loading = ref(true)
const error = ref<unknown>(null)
let ctrl: AbortController | null = null

async function load(): Promise<void> {
  const wanted = range.value
  ctrl?.abort()
  const request = new AbortController()
  ctrl = request
  if (data.value && data.value.range !== wanted) {
    data.value = null // another range is another question: its old answer must not sit under the new picker
    error.value = null
  }
  loading.value = !data.value
  try {
    const result = await api.networkHistory(wanted, request.signal)
    if (request.signal.aborted || ctrl !== request) return
    data.value = result
    error.value = null
  } catch (e) {
    if (request.signal.aborted || ctrl !== request) return
    error.value = e
  } finally {
    if (ctrl === request) loading.value = false
  }
}
watch(range, () => void load(), { immediate: true })
onBeforeUnmount(() => ctrl?.abort())

const staleError = computed<unknown>(() => error.value ?? (data.value?.stale ? data.value.error : null))
const footnote = computed(() => {
  const d = data.value
  if (!d?.available) return undefined
  if (d.source === 'demo') return 'Demo data, not the real network.'
  return `Source: mempool.space, checked ${fmt.formatDateTime(d.fetched_at)}.`
})

const hashrate = computed(() => data.value?.hashrate ?? { t: [], hashrate_hs: [] })
const difficulty = computed(() => data.value?.difficulty ?? { t: [], difficulty: [] })
const hashrateSeries = computed<ChartSeries[]>(() => [
  { key: 'hashrate_hs', name: 'Network hashrate', data: hashrate.value.hashrate_hs, color: 'var(--chart-1)', kind: 'hashrate', area: true },
])
// Difficulty changes only at an adjustment and holds until the next one, so it is drawn as steps.
const difficultySeries = computed<ChartSeries[]>(() => [
  { key: 'difficulty', name: 'Network difficulty', data: difficulty.value.difficulty, color: 'var(--chart-2)', kind: 'difficulty', area: true, step: true },
])
</script>

<template>
  <MetricCard title="Network history" :icon="LineChart" :subtitle="footnote">
    <template #actions>
      <RangePicker v-model="range" :ranges="NETWORK_HISTORY_RANGES" label="History range" />
    </template>
    <div data-testid="network-history">
      <Skeleton v-if="loading" class="h-64 w-full rounded-xl" />
      <ErrorState v-else-if="error && !data" compact title="Could not load network history" :error="error" @retry="load" />
      <EmptyState
        v-else-if="data && !data.available"
        compact
        :icon="Unplug"
        title="Network history is not available"
        :description="data.message ?? undefined"
        data-testid="network-history-off"
      >
        <Button to="/settings/sources" variant="soft">Open data source settings</Button>
      </EmptyState>
      <template v-else-if="data">
        <StaleNotice v-if="staleError" :error="staleError" @retry="load" />
        <div class="grid gap-6 lg:grid-cols-2">
          <div data-testid="network-history-hashrate" class="min-w-0">
            <h4 class="mb-2 text-sm font-medium text-fg">Network hashrate</h4>
            <TimeSeriesChart
              v-if="hashrate.t.length >= MIN_POINTS"
              :t="hashrate.t"
              :series="hashrateSeries"
              :height="CHART_HEIGHT"
              :aria-label="`Bitcoin network hashrate over the last ${data.range}`"
            />
            <EmptyState v-else compact :icon="LineChart" title="No history for this range yet" />
          </div>
          <div data-testid="network-history-difficulty" class="min-w-0">
            <h4 class="mb-2 text-sm font-medium text-fg">Network difficulty</h4>
            <TimeSeriesChart
              v-if="difficulty.t.length >= MIN_POINTS"
              :t="difficulty.t"
              :series="difficultySeries"
              :height="CHART_HEIGHT"
              :aria-label="`Bitcoin network difficulty over the last ${data.range}`"
            />
            <EmptyState v-else compact :icon="LineChart" title="No history for this range yet" />
          </div>
        </div>
      </template>
    </div>
  </MetricCard>
</template>
