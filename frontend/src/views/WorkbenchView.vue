<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>
    <!-- 跨模块数据看板: 仅特定模块展示 -->
    <div v-if="meta.key === 'station_register'" class="dashboard-panel">
      <h3 class="dash-title">海洋监测数据看板</h3>
      <div class="cross-chain-grid">
        <article class="chain-card" v-for="(chain, idx) in stationChains" :key="idx">
          <strong class="chain-label">{{ chain.label }}</strong>
          <span class="chain-value">{{ chain.value }}</span>
          <span class="chain-detail">{{ chain.detail }}</span>
        </article>
      </div>
    </div>
    <!-- 赤潮预警面板 -->
    <div v-if="meta.key === 'red_tide_alert'" class="redtide-panel">
      <h3 class="dash-title">赤潮预警实时状态</h3>
      <div class="redtide-header-bar">
        <div class="risk-badge" :class="redTideRisk">
          <span>总体风险: <strong>{{ redTideRisk === 'high' ? '高' : redTideRisk === 'medium' ? '中' : '低' }}</strong></span>
        </div>
        <span>活跃预警: <strong>{{ redTideData?.active_count ?? 0 }}</strong> / 总数: <strong>{{ redTideData?.total_alerts ?? 0 }}</strong></span>
      </div>
      <div v-if="redTideData?.risk_areas?.length" class="redtide-list">
        <article v-for="(area, idx) in redTideData.risk_areas" :key="idx" class="redtide-card" :class="area.severity === '严重' ? 'severe' : 'warning'">
          <div class="rt-area">
            <strong>{{ area.area }}</strong>
            <span class="rt-severity">{{ area.severity }}</span>
          </div>
          <span>藻种: {{ area.species }} | 密度: {{ area.density }}</span>
          <span>面积: {{ area.area_km2 }} | 持续: {{ area.days }}天</span>
          <span>水质记录: {{ area.quality_records }} | 营养盐: {{ area.nutrient_records }}</span>
        </article>
      </div>
    </div>
    <!-- 站点地图面板 -->
    <div v-if="meta.key === 'station_register'" class="station-map-panel">
      <h3 class="dash-title">监测站点分布地图</h3>
      <div class="station-map-grid">
        <article v-for="station in stationMapData?.stations" :key="station.station_id" class="station-card" :class="station.status === '运行中' ? 'active' : station.status === '已建站' ? 'built' : 'pending'">
          <div class="station-card-head">
            <strong>{{ station.station_name }}</strong>
            <span class="station-status-tag">{{ station.status }}</span>
          </div>
          <span class="station-coords">{{ station.coords || '未设置坐标' }}</span>
          <span>{{ station.sea_area }} | {{ station.station_type }}</span>
          <div class="station-data-grid">
            <span>水质: {{ station.water_quality }}</span>
            <span>营养盐: {{ station.nutrient }}</span>
            <span>海流: {{ station.current }}</span>
            <span>海气: {{ station.meteo }}</span>
            <span>设备: {{ station.equipment }}</span>
            <span>浮游: {{ station.plankton }}</span>
            <span>底栖: {{ station.benthos }}</span>
            <span>沉积: {{ station.sediment }}</span>
          </div>
          <span class="data-complete">数据完备度: {{ station.data_completeness }}</span>
          <span v-if="station.red_tide_risk" class="red-tide-warn">赤潮风险</span>
        </article>
      </div>
    </div>
    <!-- 模拟时窗筛选面板：仅模型模拟模块展示 -->
    <div v-if="meta.key === 'model_simulation'" class="sim-window-panel">
      <h3 class="dash-title">模拟时窗筛选</h3>
      <form class="window-filter-bar" @submit.prevent="filterCandidate">
        <label class="filter-item">
          <span>站点</span>
          <input v-model="filterStation" list="sim-station-list" data-testid="window-station" placeholder="选择或输入站点" required />
          <datalist id="sim-station-list">
            <option v-for="station in stations" :key="station" :value="station" />
          </datalist>
        </label>
        <label class="filter-item">
          <span>日期</span>
          <input v-model="filterDate" type="date" data-testid="window-date" required />
        </label>
        <label class="filter-item">
          <span>开始</span>
          <input v-model="filterStart" type="time" data-testid="window-start" required />
        </label>
        <label class="filter-item">
          <span>结束</span>
          <input v-model="filterEnd" type="time" data-testid="window-end" required />
        </label>
        <button class="btn" data-testid="window-filter" type="submit" :disabled="filtering">
          {{ filtering ? '筛选中…' : '筛选风流候选' }}
        </button>
      </form>
      <p v-if="panelMessage" class="panel-message">{{ panelMessage }}</p>
      <div v-if="candidate" class="candidate-card" data-testid="candidate-card">
        <div class="candidate-head">
          <strong>{{ candidate.站点 }} · {{ candidate.时窗.日期 }} {{ candidate.时窗.开始 }}~{{ candidate.时窗.结束 }}</strong>
          <span class="tag">版本 {{ candidate.版本 }}</span>
          <span class="tag">风速峰值 {{ candidate.风速峰值 }}</span>
          <span class="tag" :class="candidate.完整 ? 'ok' : 'bad'">
            {{ candidate.完整 ? '资料完整' : '资料不完整' }}
          </span>
        </div>
        <div class="candidate-columns">
          <div class="source-col">
            <h4>风来源行（{{ candidate.风记录数 }}）</h4>
            <table class="source-table">
              <thead><tr><th>id</th><th>观测时间</th><th>风速读数</th><th>风向数据</th></tr></thead>
              <tbody>
                <tr v-for="row in candidate.风来源行" :key="`w-${row.id}`">
                  <td>{{ row.id }}</td><td>{{ row.观测时间 }}</td><td>{{ row.风速读数 }}</td><td>{{ row.风向数据 }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="source-col">
            <h4>流来源行（{{ candidate.流记录数 }}）</h4>
            <table class="source-table">
              <thead><tr><th>id</th><th>测量时间</th><th>流速数据</th><th>流向数据</th></tr></thead>
              <tbody>
                <tr v-for="row in candidate.流来源行" :key="`c-${row.id}`">
                  <td>{{ row.id }}</td><td>{{ row.测量时间 }}</td><td>{{ row.流速数据 }}</td><td>{{ row.流向数据 }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        <form class="window-create-bar" @submit.prevent="createSimulation">
          <input v-model="createTheme" data-testid="window-theme" placeholder="模拟主题" required />
          <input v-model="createModel" data-testid="window-model" placeholder="模型类型" required />
          <input v-model="createOperator" data-testid="window-operator" placeholder="操作人" />
          <button class="btn primary" data-testid="window-create" type="submit" :disabled="creatingWindow || !candidate.完整">
            {{ creatingWindow ? '发起中…' : '凭候选发起模拟' }}
          </button>
        </form>
      </div>
    </div>
    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>
    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>
    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form><div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>跨模块链接</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="cross-links-cell"><span class="cross-link-tag" v-for="(link, lk) in extractCrossLinks(row)" :key="String(lk)">{{ link }}</span></td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <button
              v-if="meta.key === 'model_simulation' && row.风流受理单"
              class="link"
              type="button"
              :data-testid="`receipt-${row.id}`"
              @click="openReceipt(row)"
            >
              受理单
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 3" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>
    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="detail" class="modal-backdrop" data-testid="receipt-modal">
      <div class="modal receipt-modal">
        <h3>风流候选受理单 {{ detail.受理单?.受理单号 ?? '' }}</h3>
        <template v-if="detail.受理单">
          <div class="receipt-grid">
            <span>站点时窗</span>
            <strong>{{ detail.受理单.站点 }} · {{ detail.受理单.时窗.日期 }} {{ detail.受理单.时窗.开始 }}~{{ detail.受理单.时窗.结束 }}</strong>
            <span>受理单状态</span>
            <strong data-testid="receipt-status">{{ detail.受理单.状态 }}</strong>
            <span>绑定版本 / 峰值</span>
            <strong>{{ detail.受理单.绑定版本 }} / {{ detail.受理单.风速峰值 }}</strong>
            <span v-if="detail.当前候选">当前窗口版本 / 峰值</span>
            <strong v-if="detail.当前候选">{{ detail.当前候选.版本 }} / {{ detail.当前候选.风速峰值 }}</strong>
            <span>能否直接开始</span>
            <strong data-testid="receipt-can-start">{{ detail.能否直接开始 ? '可以' : '不可以' }}</strong>
          </div>
          <p class="panel-message" data-testid="receipt-hint">{{ detail.提示 }}</p>
          <div v-if="detail.受理单.实际采用" class="adopt-block" data-testid="receipt-adopted">
            <h4>运行回执 · 实际采用（版本 {{ detail.受理单.实际采用.采用版本 }}，实际峰值 {{ detail.受理单.实际采用.实际峰值 }}）</h4>
            <div class="candidate-columns">
              <div class="source-col">
                <h4>实际风来源行</h4>
                <table class="source-table">
                  <thead><tr><th>id</th><th>观测时间</th><th>风速读数</th><th>风向数据</th></tr></thead>
                  <tbody>
                    <tr v-for="row in detail.受理单.实际采用.风来源行" :key="`aw-${row.id}`">
                      <td>{{ row.id }}</td><td>{{ row.观测时间 }}</td><td>{{ row.风速读数 }}</td><td>{{ row.风向数据 }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div class="source-col">
                <h4>实际流来源行</h4>
                <table class="source-table">
                  <thead><tr><th>id</th><th>测量时间</th><th>流速数据</th><th>流向数据</th></tr></thead>
                  <tbody>
                    <tr v-for="row in detail.受理单.实际采用.流来源行" :key="`ac-${row.id}`">
                      <td>{{ row.id }}</td><td>{{ row.测量时间 }}</td><td>{{ row.流速数据 }}</td><td>{{ row.流向数据 }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
          <div v-else class="adopt-block">
            <h4>绑定候选来源行（峰值 {{ detail.受理单.风速峰值 }}）</h4>
            <div class="candidate-columns">
              <div class="source-col">
                <h4>风来源行</h4>
                <table class="source-table">
                  <thead><tr><th>id</th><th>观测时间</th><th>风速读数</th><th>风向数据</th></tr></thead>
                  <tbody>
                    <tr v-for="row in detail.受理单.风来源行" :key="`bw-${row.id}`">
                      <td>{{ row.id }}</td><td>{{ row.观测时间 }}</td><td>{{ row.风速读数 }}</td><td>{{ row.风向数据 }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div class="source-col">
                <h4>流来源行</h4>
                <table class="source-table">
                  <thead><tr><th>id</th><th>测量时间</th><th>流速数据</th><th>流向数据</th></tr></thead>
                  <tbody>
                    <tr v-for="row in detail.受理单.流来源行" :key="`bc-${row.id}`">
                      <td>{{ row.id }}</td><td>{{ row.测量时间 }}</td><td>{{ row.流速数据 }}</td><td>{{ row.流向数据 }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
          <p v-if="detailMessage" class="panel-message" data-testid="receipt-message">{{ detailMessage }}</p>
          <div class="page-actions">
            <button class="btn" type="button" @click="closeReceipt">关闭</button>
            <template v-if="detail.受理单.状态 === '待确认'">
              <button class="btn" type="button" data-testid="receipt-confirm-new" :disabled="acting" @click="confirmCandidate('new')">
                采用新候选
              </button>
              <button class="btn" type="button" data-testid="receipt-confirm-bound" :disabled="acting" @click="confirmCandidate('bound')">
                沿用原候选
              </button>
            </template>
            <button
              v-if="detail.entry.status === '待模拟'"
              class="btn primary"
              type="button"
              data-testid="receipt-start"
              :disabled="acting || detail.受理单.状态 === '待确认'"
              @click="startSimulation"
            >
              {{ acting ? '处理中…' : '开始模拟' }}
            </button>
          </div>
        </template>
        <template v-else>
          <p class="panel-message">{{ detail.提示 || '该模拟未绑定风流候选受理单' }}</p>
          <div class="page-actions">
            <button class="btn" type="button" @click="closeReceipt">关闭</button>
          </div>
        </template>
      </div>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { useSimulationWindow } from '@/composables/useSimulationWindow'
import { useWorkbench } from '@/composables/useWorkbench'

const props = defineProps<{ moduleKey: string }>()

const {
  meta,
  rows,
  total,
  errorMessage,
  filters,
  filterFields,
  showCreate,
  creating,
  createValues,
  stationMapData,
  redTideData,
  redTideRisk,
  stats,
  stationChains,
  statusSummary,
  extractCrossLinks,
  resetFilters,
  exportRows,
  openCreate,
  submitCreate,
  runAction,
  reload,
} = useWorkbench(props.moduleKey)

const {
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
  creating: creatingWindow,
  detail,
  detailMessage,
  acting,
  filterCandidate,
  createSimulation,
  openReceipt,
  closeReceipt,
  startSimulation,
  confirmCandidate,
} = useSimulationWindow(reload)
</script>

<style scoped>
.dashboard-panel,
.redtide-panel,
.station-map-panel {
  background: linear-gradient(135deg, #e8f4fd 0%, #f0f8ff 100%);
  border: 1px solid #bdd7ee;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}
.dash-title {
  margin: 0 0 12px;
  font-size: 15px;
  color: #1a5276;
  border-bottom: 2px solid #3498db;
  padding-bottom: 6px;
}
.cross-chain-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 10px;
}
.chain-card {
  background: #fff;
  border-radius: 6px;
  padding: 10px 12px;
  border-left: 3px solid #3498db;
}
.chain-label {
  font-size: 13px;
  color: #555;
}
.chain-value {
  display: block;
  font-size: 20px;
  font-weight: 700;
  color: #1a5276;
  margin: 4px 0;
}
.chain-detail {
  font-size: 11px;
  color: #888;
}
.redtide-header-bar {
  display: flex;
  gap: 16px;
  margin-bottom: 10px;
  align-items: center;
}
.risk-badge {
  padding: 4px 12px;
  border-radius: 4px;
  font-size: 13px;
}
.risk-badge.high { background: #fde8e8; color: #c0392b; border: 1px solid #e74c3c; }
.risk-badge.medium { background: #fef5e7; color: #e67e22; border: 1px solid #f39c12; }
.risk-badge.low { background: #e8f8f0; color: #27ae60; border: 1px solid #2ecc71; }
.redtide-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 8px;
}
.redtide-card {
  background: #fff;
  border-radius: 5px;
  padding: 10px;
  font-size: 12px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.redtide-card.severe { border-left: 3px solid #e74c3c; }
.redtide-card.warning { border-left: 3px solid #f39c12; }
.rt-area { display: flex; justify-content: space-between; }
.rt-severity { font-size: 11px; padding: 1px 6px; border-radius: 3px; }
.severe .rt-severity { background: #fde8e8; color: #c0392b; }
.warning .rt-severity { background: #fef5e7; color: #e67e22; }
.station-map-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 10px;
}
.station-card {
  background: #fff;
  border-radius: 6px;
  padding: 10px;
  font-size: 12px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.station-card.active { border-left: 3px solid #27ae60; }
.station-card.built { border-left: 3px solid #3498db; }
.station-card.pending { border-left: 3px solid #95a5a6; }
.station-card-head { display: flex; justify-content: space-between; align-items: center; }
.station-status-tag {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 3px;
}
.active .station-status-tag { background: #e8f8f0; color: #27ae60; }
.built .station-status-tag { background: #e8f4fd; color: #3498db; }
.pending .station-status-tag { background: #f5f5f5; color: #7f8c8d; }
.station-coords { color: #888; font-size: 11px; }
.station-data-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 2px 6px;
  font-size: 10px;
  color: #666;
}
.data-complete { color: #3498db; font-weight: 600; font-size: 11px; }
.red-tide-warn {
  background: #fde8e8;
  color: #c0392b;
  padding: 2px 6px;
  border-radius: 3px;
  font-size: 10px;
  display: inline-block;
  width: fit-content;
}
.cross-link-tag {
  display: inline-block;
  background: #e8f4fd;
  color: #2980b9;
  font-size: 10px;
  padding: 1px 5px;
  margin: 1px 2px;
  border-radius: 3px;
  white-space: nowrap;
}
.cross-links-cell {
  max-width: 180px;
  overflow: hidden;
}
.cross-links-cell .cross-link-tag {
  display: block;
  margin: 1px 0;
}
.sim-window-panel {
  background: linear-gradient(135deg, #eafaf1 0%, #f0f8ff 100%);
  border: 1px solid #a9dfbf;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}
.window-filter-bar,
.window-create-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: flex-end;
}
.window-filter-bar .filter-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: #555;
}
.window-create-bar {
  margin-top: 12px;
}
.window-create-bar input {
  padding: 6px 8px;
  border: 1px solid #ccd6dd;
  border-radius: 4px;
  min-width: 160px;
}
.panel-message {
  color: #1a5276;
  font-size: 13px;
  margin: 8px 0 0;
}
.candidate-card {
  background: #fff;
  border: 1px solid #d5e8d4;
  border-radius: 6px;
  padding: 12px;
  margin-top: 12px;
}
.candidate-head {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-bottom: 10px;
}
.tag {
  background: #e8f4fd;
  color: #2980b9;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 3px;
}
.tag.ok {
  background: #e8f8f0;
  color: #27ae60;
}
.tag.bad {
  background: #fde8e8;
  color: #c0392b;
}
.candidate-columns {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 12px;
}
.source-col h4 {
  margin: 0 0 6px;
  font-size: 13px;
  color: #1a5276;
}
.source-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.source-table th,
.source-table td {
  border: 1px solid #e3eaef;
  padding: 4px 6px;
  text-align: left;
}
.source-table th {
  background: #f4f9fc;
  color: #555;
}
.receipt-modal {
  max-width: 760px;
  width: 92vw;
  max-height: 86vh;
  overflow: auto;
}
.receipt-grid {
  display: grid;
  grid-template-columns: 140px 1fr;
  gap: 6px 12px;
  font-size: 13px;
  margin-bottom: 10px;
}
.receipt-grid span {
  color: #777;
}
.adopt-block {
  margin-top: 10px;
}
.adopt-block > h4 {
  margin: 0 0 8px;
  font-size: 13px;
  color: #1a5276;
}
</style>