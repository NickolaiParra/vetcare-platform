import { api } from './client'

export type InventoryItemType = 'MEDICINE' | 'VACCINE' | 'SUPPLY'

export interface Supplier {
  id: number
  name: string
  contact_name: string
  email: string
  phone: string
  address: string
  is_active: boolean
}

export interface SupplierInput {
  name: string
  contact_name?: string
  email?: string
  phone?: string
  address?: string
  is_active?: boolean
}

export interface InventoryItem {
  id: string
  name: string
  item_type: InventoryItemType
  sku: string
  minimum_threshold: number
  supplier: number
  is_active: boolean
  /** Solo vacunas: días hasta la siguiente dosis; null si es de dosis única o no es vacuna. */
  revaccination_interval_days: number | null
  /** Solo vacunas: enfermedad que previene; null si no es vacuna. */
  target_disease: string | null
}

export interface InventoryItemInput {
  name: string
  item_type: InventoryItemType
  sku?: string
  minimum_threshold?: number
  supplier: number
  is_active?: boolean
  revaccination_interval_days?: number | null
  target_disease?: string
}

export interface PurchaseReceiptLineInput {
  item: InventoryItem['id']
  lot_number: string
  expiration_date: string
  quantity_received: number
}

export interface PurchaseReceiptInput {
  supplier: number
  receipt_number: string
  notes?: string
  items: PurchaseReceiptLineInput[]
}

export interface InventoryBatch {
  id: string
  item: InventoryItem['id']
  item_name: string
  item_type: InventoryItemType
  item_is_active: boolean
  supplier_id: number
  supplier_name: string
  minimum_threshold: number
  lot_number: string
  expiration_date: string
  quantity_received: number
  quantity_remaining: number
}

export type InventoryAlertType = 'LOW_STOCK' | 'EXPIRATION'

export interface ExpiringBatchAlert {
  lot_number: string
  expiration_date: string
  quantity_remaining: number
  days_until_expiration: number
}

export interface InventoryAlert {
  id: string
  alert_type: InventoryAlertType
  generated_at: string
  item: InventoryItem['id']
  item_name: string
  item_type: InventoryItemType
  available_quantity: number
  minimum_threshold: number
  supplier: Pick<Supplier, 'name' | 'contact_name' | 'email' | 'phone' | 'address'>
  expiration_batch: ExpiringBatchAlert | null
}

export interface InventoryDashboard {
  low_stock_count: number
  /** Ítems con un lote ya vencido que aún tiene unidades: hay que retirarlo. */
  expired_count: number
  /** Ítems con un lote que vence en los próximos 30 días. */
  expiration_count: number
  alerts: InventoryAlert[]
}

export interface PurchaseReceipt {
  id: string
  supplier: number
  receipt_number: string
  received_by: number
  received_at: string
  notes: string
  batches: InventoryBatch[]
}

export interface InventoryPage<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

const SUPPLIERS_URL = '/inventory/suppliers/'
const ITEMS_URL = '/inventory/items/'
const BATCHES_URL = '/inventory/batches/'
const DASHBOARD_URL = '/inventory/dashboard/'
const RECEIPTS_URL = '/inventory/receipts/'

export async function listSuppliers(): Promise<InventoryPage<Supplier>> {
  const { data } = await api.get<InventoryPage<Supplier>>(SUPPLIERS_URL)
  return data
}

async function listAll<T>(url: string): Promise<T[]> {
  const results: T[] = []
  let page = 1
  let hasNext = true
  while (hasNext) {
    const { data } = await api.get<InventoryPage<T>>(url, { params: { page } })
    results.push(...data.results)
    hasNext = data.next !== null
    page += 1
  }
  return results
}

export async function listAllSuppliers(): Promise<Supplier[]> {
  return listAll<Supplier>(SUPPLIERS_URL)
}

export async function getSupplier(id: number): Promise<Supplier> {
  const { data } = await api.get<Supplier>(`${SUPPLIERS_URL}${id}/`)
  return data
}

export async function createSupplier(input: SupplierInput): Promise<Supplier> {
  const { data } = await api.post<Supplier>(SUPPLIERS_URL, input)
  return data
}

export async function updateSupplier(id: number, input: Partial<SupplierInput>): Promise<Supplier> {
  const { data } = await api.patch<Supplier>(`${SUPPLIERS_URL}${id}/`, input)
  return data
}

export async function deleteSupplier(id: number): Promise<void> {
  await api.delete(`${SUPPLIERS_URL}${id}/`)
}

export async function listInventoryItems(): Promise<InventoryPage<InventoryItem>> {
  const { data } = await api.get<InventoryPage<InventoryItem>>(ITEMS_URL)
  return data
}

export async function listAllInventoryItems(): Promise<InventoryItem[]> {
  return listAll<InventoryItem>(ITEMS_URL)
}

export async function listAllInventoryBatches(): Promise<InventoryBatch[]> {
  return listAll<InventoryBatch>(BATCHES_URL)
}

export async function getInventoryDashboard(): Promise<InventoryDashboard> {
  const { data } = await api.get<InventoryDashboard>(DASHBOARD_URL)
  return data
}

export async function getInventoryItem(id: string): Promise<InventoryItem> {
  const { data } = await api.get<InventoryItem>(`${ITEMS_URL}${id}/`)
  return data
}

export async function createInventoryItem(input: InventoryItemInput): Promise<InventoryItem> {
  const { data } = await api.post<InventoryItem>(ITEMS_URL, input)
  return data
}

export async function updateInventoryItem(
  id: string,
  input: Partial<InventoryItemInput>,
): Promise<InventoryItem> {
  const { data } = await api.patch<InventoryItem>(`${ITEMS_URL}${id}/`, input)
  return data
}

export async function deleteInventoryItem(id: string): Promise<void> {
  await api.delete(`${ITEMS_URL}${id}/`)
}

export async function listPurchaseReceipts(): Promise<InventoryPage<PurchaseReceipt>> {
  const { data } = await api.get<InventoryPage<PurchaseReceipt>>(RECEIPTS_URL)
  return data
}

export async function getPurchaseReceipt(id: string): Promise<PurchaseReceipt> {
  const { data } = await api.get<PurchaseReceipt>(`${RECEIPTS_URL}${id}/`)
  return data
}

export async function createPurchaseReceipt(
  input: PurchaseReceiptInput,
): Promise<PurchaseReceipt> {
  const { data } = await api.post<PurchaseReceipt>(RECEIPTS_URL, input)
  return data
}

/** Ítem con las unidades que se pueden usar hoy (sin lotes vencidos). */
export interface StockItem {
  id: string
  name: string
  item_type: InventoryItemType
  sku: string
  available: number
}

/** Medicamentos (para recetar) o, sin tipo, insumos y medicamentos (consumo manual). */
export async function listStockItems(itemType?: 'MEDICINE' | 'SUPPLY'): Promise<StockItem[]> {
  const { data } = await api.get<StockItem[]>('/inventory/stock/', { params: itemType ? { item_type: itemType } : {} })
  return data
}

/** Una fila por lote usado en un consumo registrado a mano. */
export interface StockConsumption {
  id: string
  item: string
  item_name: string
  lot_number: string
  quantity: number
  consumed_by: string
  consumed_at: string
  notes: string
}

export interface ManualConsumptionInput {
  item: string
  quantity: number
  notes?: string
}

export async function listManualConsumptions(): Promise<StockConsumption[]> {
  const { data } = await api.get<StockConsumption[]>('/inventory/consumptions/')
  return data
}

export async function registerManualConsumption(input: ManualConsumptionInput): Promise<StockConsumption[]> {
  const { data } = await api.post<StockConsumption[]>('/inventory/consumptions/', input)
  return data
}
