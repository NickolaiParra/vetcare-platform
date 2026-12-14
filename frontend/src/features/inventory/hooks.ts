import { useQuery } from '@tanstack/react-query'
import {
  getInventoryDashboard,
  listAllInventoryBatches,
  listAllInventoryItems,
  listAllSuppliers,
  listManualConsumptions,
  listStockItems,
} from '../../api/inventory'

export const inventoryQueryKeys = {
  batches: ['inventory', 'batches'] as const,
  dashboard: ['inventory', 'dashboard'] as const,
  items: ['inventory', 'items'] as const,
  suppliers: ['inventory', 'suppliers'] as const,
  stock: (itemType?: string) => ['inventory', 'stock', itemType ?? 'all'] as const,
  consumptions: ['inventory', 'consumptions'] as const,
}

/** Existencias usables hoy, para recetar o registrar un consumo. Siempre al día al abrir. */
export function useStockItems(itemType?: 'MEDICINE' | 'SUPPLY') {
  return useQuery({
    queryKey: inventoryQueryKeys.stock(itemType),
    queryFn: () => listStockItems(itemType),
    staleTime: 0,
  })
}

export function useManualConsumptions() {
  return useQuery({ queryKey: inventoryQueryKeys.consumptions, queryFn: listManualConsumptions })
}

export function useInventoryDashboard(enabled = true) {
  return useQuery({
    queryKey: inventoryQueryKeys.dashboard,
    queryFn: getInventoryDashboard,
    enabled,
  })
}

export function useInventoryBatches() {
  return useQuery({
    queryKey: inventoryQueryKeys.batches,
    queryFn: listAllInventoryBatches,
  })
}

export function useInventoryItems(enabled = true) {
  return useQuery({
    queryKey: inventoryQueryKeys.items,
    queryFn: listAllInventoryItems,
    enabled,
  })
}

export function useInventorySuppliers(enabled = true) {
  return useQuery({
    queryKey: inventoryQueryKeys.suppliers,
    queryFn: listAllSuppliers,
    enabled,
  })
}
