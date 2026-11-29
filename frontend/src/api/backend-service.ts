import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const path = key === 'image_access_order' ? '/api/image_access_order' : `/api/${key}`
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify({ values, ...values }),
  })
  return await response.json()
}

export async function createOrderFromPhoto(
  photoId: number,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/photo_archive/${photoId}/access_orders`, {
    method: 'POST',
    body: JSON.stringify({ values, ...values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function runOrderAction(
  id: number,
  action: string,
  values: Record<string, string> = {},
): Promise<ActionResult> {
  const response = await request(`/api/image_access_order/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, values }),
  })
  return await response.json()
}

export async function runEducationAction(
  id: number,
  action: string,
  audience: string,
  order: string,
): Promise<ActionResult> {
  const response = await request(`/api/public_education/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, audience, order }),
  })
  return await response.json()
}

export async function audienceView(
  id: number,
  audience: string,
): Promise<Record<string, unknown>> {
  const response = await request(
    `/api/image_access_order/${id}/audience/${encodeURIComponent(audience)}`)
  return await response.json()
}

export async function affectedPublications(code: string): Promise<Record<string, unknown>> {
  const response = await request(
    `/api/public_education/affected?order=${encodeURIComponent(code)}`)
  if (!response.ok) throw new Error('受影响发布读取失败')
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}
