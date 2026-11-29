import { api } from './client'

export type InventoryItemType = 'MEDICINE' | 'VACCINE' | 'SUPPLY'

export interface Supplier {
  id: number
  name: string
  contact_name: string
  email: string
  phone: string
  address: string
}

export interface SupplierInput {
  name: string
  contact_name?: string
  email?: string
  phone?: string
  address?: string
}

export interface InventoryItem {
  id: string
  name: string
  item_type: InventoryItemType
  sku: string
  minimum_threshold: number
  supplier: number
  is_active: boolean
}

export interface InventoryItemInput {
  name: string
  item_type: InventoryItemType
  sku?: string
  minimum_threshold?: number
  supplier: number
  is_active?: boolean
}

export interface InventoryPage<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

const SUPPLIERS_URL = '/inventory/suppliers/'
const ITEMS_URL = '/inventory/items/'

export async function listSuppliers(): Promise<InventoryPage<Supplier>> {
  const { data } = await api.get<InventoryPage<Supplier>>(SUPPLIERS_URL)
  return data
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
