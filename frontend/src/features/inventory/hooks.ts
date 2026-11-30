import { useQuery } from '@tanstack/react-query'
import {
  listAllInventoryBatches,
  listAllInventoryItems,
  listAllSuppliers,
} from '../../api/inventory'

export const inventoryQueryKeys = {
  batches: ['inventory', 'batches'] as const,
  items: ['inventory', 'items'] as const,
  suppliers: ['inventory', 'suppliers'] as const,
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
