<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button
          v-if="meta.key !== 'image_access_order'"
          class="btn primary"
          data-testid="open-create"
          type="button"
          @click="openCreate"
        >
          登记{{ meta.entity }}
        </button>
        <button
          v-else
          class="btn primary"
          data-testid="open-create"
          type="button"
          @click="openCreate"
        >
          新增{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <p v-if="meta.key === 'photo_archive'" class="audience-note">
      公众只能通过影像公开取用单取用派生素材；研究组可只读查看原片，公众看不到原片存储位置。
      新增取用单时按开放范围与目标受众核验，派生图单独核验，不因文件名相似自动放行。
    </p>
    <p v-if="meta.key === 'public_education'" class="audience-note">
      发布时接收影像公开取用单：回执显示发布是否成立与仍可采用的素材；未绑定取用单的文字资料按原流程发布。
      下架后可按发布回执定位受影响的发布。
    </p>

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
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in tableColumns" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in tableColumns" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in rowActions(row)"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="triggerAction(action, row)"
            >
              {{ action }}
            </button>
            <button
              v-if="meta.key === 'photo_archive' && row.status === '已归档'"
              class="link"
              type="button"
              :data-testid="`order-from-${row.id}`"
              @click="openOrderFromPhoto(row)"
            >
              新增公开取用单
            </button>
            <button
              v-if="meta.key === 'image_access_order'"
              class="link"
              type="button"
              :data-testid="`audience-${row.id}`"
              @click="checkAudience(row)"
            >
              受众核验
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="tableColumns.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>{{ meta.key === 'image_access_order' ? '新增' + meta.entity : '登记' + meta.entity }}</h3>
        <label v-for="field in createFields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input
            v-model="createValues[field]"
            :data-testid="`create-${field}`"
            :required="requiredFields.includes(field)"
          />
        </label>
        <p v-if="meta.key === 'image_access_order'" class="field-hint">
          开放范围：公开 / 内训 / 课题组内部 / 受限；素材类型：原片 / 派生图。公众受众不能直接取用原片。
        </p>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="orderDialog" class="modal-backdrop" data-testid="order-modal">
      <form class="modal" @submit.prevent="submitOrder">
        <h3>从影像档案新增公开取用单</h3>
        <p class="field-hint">
          影像：{{ orderDialog.photo['拍摄对象'] }}（{{ orderDialog.photo['影像类型'] }}），
          归档路径 {{ orderDialog.photo['存储路径'] }}
        </p>
        <label v-for="field in orderFields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input
            v-model="orderValues[field]"
            :data-testid="`order-${field}`"
            :required="field === '开放范围' || field === '目标受众'"
          />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="orderDialog = null">取消</button>
          <button class="btn primary" data-testid="submit-order" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '授权取用' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="publishDialog" class="modal-backdrop" data-testid="publish-modal">
      <form class="modal" @submit.prevent="submitPublish">
        <h3>发布宣教资料</h3>
        <p class="field-hint">
          {{ publishDialog.row['资料名称'] }} · 目标受众 {{ publishDialog.row['目标受众'] }}
        </p>
        <label class="create-field">
          <span>本次发布受众</span>
          <input v-model="publishAudience" data-testid="publish-audience" />
        </label>
        <label class="create-field">
          <span>影像公开取用单</span>
          <input v-model="publishOrder" data-testid="publish-order" placeholder="不填则按纯文字资料发布" />
        </label>
        <p class="field-hint">未绑定取用单的文字资料保留原发布流程，不会被影像规则拦截。</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="publishDialog = null">取消</button>
          <button class="btn primary" data-testid="submit-publish" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '提交发布' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="receipt" class="modal-backdrop" data-testid="receipt-modal">
      <section class="modal">
        <h3>发布回执 {{ receipt['发布回执'] }}</h3>
        <dl class="dag-detail">
          <template v-for="(value, key) in receipt" :key="String(key)">
            <dt>{{ key }}</dt>
            <dd>{{ formatReceipt(value) }}</dd>
          </template>
        </dl>
        <div class="page-actions">
          <button class="btn primary" data-testid="close-receipt" type="button" @click="receipt = null">关闭</button>
        </div>
      </section>
    </div>

    <div v-if="audienceInfo" class="modal-backdrop" data-testid="audience-modal">
      <section class="modal">
        <h3>受众核验：{{ audienceInfo.audience }}</h3>
        <dl class="dag-detail">
          <template v-for="(value, key) in audienceInfo" :key="String(key)">
            <dt>{{ key }}</dt>
            <dd>{{ formatReceipt(value) }}</dd>
          </template>
        </dl>
        <div class="page-actions">
          <button class="btn primary" type="button" data-testid="close-audience" @click="audienceInfo = null">关闭</button>
        </div>
      </section>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  audienceView,
  createEntry,
  createOrderFromPhoto,
  downloadEntries,
  listEntries,
  moduleMeta,
  runAction as applyAction,
  runEducationAction,
  runOrderAction,
} from '@/api/backend-service'
import type { ActionResult, EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const orderDialog = ref<{ photo: EntryRow } | null>(null)
const orderValues = ref<Record<string, string>>({})
const publishDialog = ref<{ row: EntryRow } | null>(null)
const publishAudience = ref('')
const publishOrder = ref('')
const receipt = ref<Record<string, unknown> | null>(null)
const audienceInfo = ref<Record<string, unknown> | null>(null)

const tableColumns = computed(() => [...meta.fields, ...(meta.extraColumns ?? [])])
const createFields = computed(() =>
  meta.key === 'image_access_order'
    ? ['影像编号', '素材类型', '所属原片', '开放范围', '目标受众', '取用编辑', '归档员', '存储路径', '取用说明', '备注说明']
    : meta.fields,
)
const requiredFields = computed(() =>
  meta.key === 'image_access_order'
    ? ['影像编号', '开放范围', '目标受众']
    : meta.fields.slice(0, 3),
)
const orderFields = ['开放范围', '目标受众', '素材类型', '所属原片', '取用编辑', '取用说明']

const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (
      meta.key === 'image_access_order' ? '已授权'
        : meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1]
    )).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function rowActions(row: EntryRow): string[] {
  if (meta.key !== 'image_access_order') return meta.actions
  return row.status === '已授权'
    ? ['收紧公开范围', '撤销公开']
    : ['重新授权']
}

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(createFields.value.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

function openOrderFromPhoto(row: EntryRow) {
  orderDialog.value = { photo: row }
  orderValues.value = {
    开放范围: '公开',
    目标受众: '公众',
    素材类型: String(row['影像类型'] ?? '').includes('原片') ? '原片' : '派生图',
    所属原片: '',
    取用编辑: '',
    取用说明: '',
  }
  errorMessage.value = ''
}

async function submitOrder() {
  if (!orderDialog.value) return
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createOrderFromPhoto(
      Number(orderDialog.value.photo.id), orderValues.value)
    if (!result.ok) throw new Error(result.message)
    orderDialog.value = null
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '新增取用单失败'
  } finally {
    creating.value = false
  }
}

function triggerAction(action: string, row: EntryRow) {
  if (meta.key === 'public_education' && action === '发布资料') {
    publishDialog.value = { row }
    publishAudience.value = String(row['目标受众'] ?? '')
    publishOrder.value = String(row['影像公开取用单'] ?? '')
    errorMessage.value = ''
    return
  }
  if (meta.key === 'image_access_order') {
    void runAccessAction(action, row)
    return
  }
  void runAction(action, row)
}

async function runAccessAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    let latest: ActionResult
    if (action === '收紧公开范围') {
      const scope = window.prompt(
        '收紧为哪个公开范围？（公开 / 内训 / 课题组内部 / 受限）', '课题组内部')
      if (!scope) return
      latest = await runOrderAction(Number(row.id), 'scope', { 开放范围: scope })
    } else {
      latest = await runOrderAction(Number(row.id), action === '撤销公开' ? 'revoke' : 'restore')
    }
    if (!latest.ok) throw new Error(latest.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function submitPublish() {
  if (!publishDialog.value) return
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await runEducationAction(
      Number(publishDialog.value.row.id), '发布资料',
      publishAudience.value.trim(), publishOrder.value.trim())
    publishDialog.value = null
    receipt.value = result.receipt ?? { 发布成立: result.ok, 说明: result.message }
    if (!result.ok) errorMessage.value = result.message
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '发布失败'
  } finally {
    creating.value = false
  }
}

async function checkAudience(row: EntryRow) {
  const audience = window.prompt(
    '按哪个受众核验可见素材？（公众 / 内训 / 研究组）', String(row['目标受众'] ?? '公众'))
  if (!audience) return
  errorMessage.value = ''
  try {
    audienceInfo.value = await audienceView(Number(row.id), audience)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '核验失败'
  }
}

function formatReceipt(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'object') return JSON.stringify(value, null, 2)
  return String(value)
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    receipt.value = result.receipt ?? null
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
