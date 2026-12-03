import { onMounted, ref } from 'vue'

import {
  confirmWindowCandidate,
  createWindowSimulation,
  fetchWindowCandidate,
  listEntries,
  loadSimulationWindowDetail,
  startWindowSimulation,
} from '@/api/backend-service'
import type { EntryRow, SimulationWindowDetail, WindCurrentCandidate } from '@/data/types'

/** 模拟时窗筛选 + 风流候选受理单：仅模型模拟模块使用。 */
export function useSimulationWindow(onChanged: () => void) {
  const stations = ref<string[]>([])
  const filterStation = ref('')
  const filterDate = ref('')
  const filterStart = ref('08:00')
  const filterEnd = ref('10:00')
  const filtering = ref(false)
  const candidate = ref<WindCurrentCandidate | null>(null)
  const panelMessage = ref('')

  const createTheme = ref('')
  const createModel = ref('ROMS区域海洋模式')
  const createOperator = ref('')
  const creating = ref(false)

  const detail = ref<SimulationWindowDetail | null>(null)
  const detailMessage = ref('')
  const acting = ref(false)

  async function loadStations() {
    try {
      const result = await listEntries('station_register')
      stations.value = result.items
        .map((row) => String(row['站点名称'] ?? ''))
        .filter(Boolean)
    } catch {
      /* 站点提示可选加载 */
    }
  }

  async function filterCandidate() {
    panelMessage.value = ''
    candidate.value = null
    filtering.value = true
    try {
      candidate.value = await fetchWindowCandidate({
        station: filterStation.value.trim(),
        date: filterDate.value,
        start: filterStart.value,
        end: filterEnd.value,
      })
      createTheme.value = createTheme.value || `${filterStation.value.trim()}时窗模拟`
    } catch (error) {
      panelMessage.value = error instanceof Error ? error.message : '风流候选筛选失败'
    } finally {
      filtering.value = false
    }
  }

  async function createSimulation() {
    if (!candidate.value) return
    creating.value = true
    panelMessage.value = ''
    try {
      const result = await createWindowSimulation({
        模拟主题: createTheme.value.trim(),
        模型类型: createModel.value.trim(),
        操作人: createOperator.value.trim(),
        站点: candidate.value.站点,
        日期: candidate.value.时窗.日期,
        开始: candidate.value.时窗.开始,
        结束: candidate.value.时窗.结束,
      })
      if (!result.ok) throw new Error(result.message)
      panelMessage.value = result.message
      candidate.value = null
      await onChanged()
    } catch (error) {
      panelMessage.value = error instanceof Error ? error.message : '发起模拟失败'
    } finally {
      creating.value = false
    }
  }

  async function refreshDetail(id: number) {
    detail.value = await loadSimulationWindowDetail(id)
  }

  async function openReceipt(row: EntryRow) {
    detailMessage.value = ''
    acting.value = true
    try {
      await refreshDetail(Number(row.id))
    } catch (error) {
      detailMessage.value = error instanceof Error ? error.message : '受理单读取失败'
    } finally {
      acting.value = false
    }
  }

  function closeReceipt() {
    detail.value = null
    detailMessage.value = ''
  }

  async function startSimulation() {
    if (!detail.value) return
    acting.value = true
    detailMessage.value = ''
    try {
      const id = Number(detail.value.entry.id)
      const result = await startWindowSimulation(id)
      detailMessage.value = result.message
      await refreshDetail(id)
      await onChanged()
    } catch (error) {
      detailMessage.value = error instanceof Error ? error.message : '开始模拟失败'
    } finally {
      acting.value = false
    }
  }

  async function confirmCandidate(choice: 'new' | 'bound') {
    if (!detail.value) return
    acting.value = true
    detailMessage.value = ''
    try {
      const id = Number(detail.value.entry.id)
      const result = await confirmWindowCandidate(id, choice)
      if (!result.ok) throw new Error(result.message)
      detailMessage.value = result.message
      await refreshDetail(id)
      await onChanged()
    } catch (error) {
      detailMessage.value = error instanceof Error ? error.message : '复确认失败'
    } finally {
      acting.value = false
    }
  }

  onMounted(loadStations)

  return {
    stations,
    filterStation,
    filterDate,
    filterStart,
    filterEnd,
    filtering,
    candidate,
    panelMessage,
    createTheme,
    createModel,
    createOperator,
    creating,
    detail,
    detailMessage,
    acting,
    filterCandidate,
    createSimulation,
    openReceipt,
    closeReceipt,
    startSimulation,
    confirmCandidate,
  }
}
