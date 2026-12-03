/** 海洋监测数据看板、赤潮预警、站点地图等前端组件的类型定义 */

/** 业务模块配置：工作台按此渲染字段、状态与动作 */
export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  hold: unknown
  actionTargets: Record<string, string>
  metrics: string[]
}

/** 通用业务记录行：中文字段名作为键，跨模块链接以 _link_ 前缀附加 */
export type EntryRow = {
  id: number | string
  status?: string
  [key: string]: unknown
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | null
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 模拟时窗：日期 + 起止时刻（HH:MM） */
export type WindowSpec = {
  日期: string
  开始: string
  结束: string
}

export type WindSourceRow = {
  id: number
  观测时间: string
  风速读数: string
  风向数据: string
}

export type CurrentSourceRow = {
  id: number
  测量时间: string
  流速数据: string
  流向数据: string
}

/** 风流候选：选中站在时窗内的海气/海流快照，带版本指纹与风速峰值 */
export type WindCurrentCandidate = {
  站点: string
  时窗: WindowSpec
  版本: string
  完整: boolean
  风速峰值: number
  风记录数: number
  流记录数: number
  风来源行: WindSourceRow[]
  流来源行: CurrentSourceRow[]
}

/** 实际采用：一次实际开始锁定的同一候选的风和流 */
export type ActualAdoption = {
  采用版本: string
  实际峰值: number
  风来源行: WindSourceRow[]
  流来源行: CurrentSourceRow[]
  开始时间: string
}

/** 风流候选受理单：状态在 待开始/待确认/运行 间流转 */
export type WindCurrentReceipt = {
  受理单号: string
  站点: string
  时窗: WindowSpec
  绑定版本: string
  确认版本: string
  风速峰值: number
  风来源行: WindSourceRow[]
  流来源行: CurrentSourceRow[]
  状态: string
  当前版本?: string
  当前风速峰值?: number
  实际采用: ActualAdoption | null
  确认历史: { 选择: string; 时间: string; 确认时窗口版本: string }[]
}

export type SimulationWindowDetail = {
  entry: EntryRow
  受理单: WindCurrentReceipt | null
  当前候选: WindCurrentCandidate | null
  能否直接开始: boolean
  提示: string
}

export type WindowStartResult = {
  ok: boolean
  started: boolean
  message: string
  entry?: EntryRow | null
  回执?: WindCurrentReceipt | null
}

export type DashboardData = {
  system: string
  version: string
  modules: number
  stations: number
  active_stations: number
  total_records: number
  red_tide_active: number
  deployed_equipment: number
  published_assessments: number
  active_voyages: number
  data_chains: Record<string, boolean>
  generated_at: string
}

export type StationMapData = {
  stations: StationMapItem[]
  total: number
}

export type StationMapItem = {
  station_id: number
  station_name: string
  station_code: string
  sea_area: string
  coords: string
  station_type: string
  status: string
  water_quality: number
  nutrient: number
  current: number
  meteo: number
  equipment: number
  plankton: number
  benthos: number
  sediment: number
  red_tide_risk: boolean
  data_completeness: string
}

export type RedTidePanelData = {
  active_count: number
  total_alerts: number
  risk_areas: RedTideArea[]
  overall_risk: string
}

export type RedTideArea = {
  area: string
  species: string
  density: string
  area_km2: string
  days: string
  quality_records: number
  nutrient_records: number
  severity: string
}

export type ChainData = {
  station: string
  quality_records: number
  nutrient_records: number
  red_tide_alerts: number
  risk_level: string
}

export type BioChainData = {
  area: string
  plankton: number
  benthos: number
  sediment: number
  biodiversity: number
  assessment: number
  avg_shannon: number
  health: string
}

export type HealthIndex = {
  station: string
  total_score: number
  grade: string
  breakdown: {
    water_quality: number
    nutrient: number
    biology: number
    pollution: number
  }
  data_records: number
}

export type OutlierData = {
  total_abnormal: number
  total_pending: number
  module_details: Record<string, {
    total: number
    abnormal: number
    pending: number
    anomaly_rate: string
  }>
  system_status: string
}

export type BiodiversityHotspot = {
  area: string
  shannon: number
  simpson: number
  species_count: number
  status: string
  plankton_records: number
  benthos_records: number
  health_score: number
  grade: string
}

export type PollutionRisk = {
  area: string
  pollution_types: string[]
  confirmed: number
  pending: number
  quality_records: number
  nutrient_records: number
  risk_level: string
}

export type EquipmentStatus = {
  total_equipment: number
  deployed: number
  with_calibration: number
  without_calibration: number
  calibration_coverage: string
  by_type: Record<string, number>
  calibration_summary: Record<string, number>
  equipment_list: {
    equipment_id: string
    type: string
    station: string
    status: string
    calibrations: number
    quality_data: number
    nutrient_data: number
    last_calibration?: string
  }[]
}

export type DependencyMap = {
  modules: string[]
  total_modules: number
  dependencies: Record<string, {
    provides_to: string[]
    depends_on: string[]
    role: string
  }>
}