import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import { createSupplier, updateSupplier, type Supplier, type SupplierInput } from '../../api/inventory'
import { Button } from '../../components/Button'
import { Alert } from '../../components/Feedback'
import { Form, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { inventoryQueryKeys } from './hooks'

interface Props {
  supplier?: Supplier
  onClose: () => void
}

export function SupplierFormModal({ supplier, onClose }: Props) {
  const queryClient = useQueryClient()
  const [input, setInput] = useState<SupplierInput>({
    name: supplier?.name ?? '',
    contact_name: supplier?.contact_name ?? '',
    email: supplier?.email ?? '',
    phone: supplier?.phone ?? '',
    address: supplier?.address ?? '',
  })
  const [errors, setErrors] = useState<Record<string, string>>({})
  const creating = !supplier

  const save = useMutation({
    mutationFn: () =>
      supplier ? updateSupplier(supplier.id, input) : createSupplier(input),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.suppliers }),
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.batches }),
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.dashboard }),
      ])
      onClose()
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const set = <K extends keyof SupplierInput>(key: K, value: SupplierInput[K]) =>
    setInput((current) => ({ ...current, [key]: value }))

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setErrors({})
    if (!input.name?.trim()) {
      setErrors({ name: 'Escribe el nombre del proveedor.' })
      return
    }
    save.mutate()
  }

  const generalError =
    save.isError && Object.keys(apiFieldErrors(save.error)).length === 0
      ? apiErrorMessage(save.error)
      : null

  return (
    <Modal
      title={creating ? 'Nuevo proveedor' : 'Editar proveedor'}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="supplier-form" loading={save.isPending}>
            {creating ? 'Crear proveedor' : 'Guardar cambios'}
          </Button>
        </>
      }
    >
      {generalError && <Alert tone="error">{generalError}</Alert>}
      <Form id="supplier-form" onSubmit={submit}>
        <TextField
          label="Nombre"
          value={input.name ?? ''}
          onChange={(event) => set('name', event.target.value)}
          error={errors.name}
          maxLength={150}
          autoFocus
        />
        <div className="form-row">
          <TextField
            label="Persona de contacto"
            value={input.contact_name ?? ''}
            onChange={(event) => set('contact_name', event.target.value)}
            error={errors.contact_name}
            maxLength={100}
          />
          <TextField
            label="Correo electrónico"
            type="email"
            value={input.email ?? ''}
            onChange={(event) => set('email', event.target.value)}
            error={errors.email}
            maxLength={255}
          />
        </div>
        <div className="form-row">
          <TextField
            label="Teléfono"
            type="tel"
            value={input.phone ?? ''}
            onChange={(event) => set('phone', event.target.value)}
            error={errors.phone}
            maxLength={20}
          />
          <TextField
            label="Dirección"
            value={input.address ?? ''}
            onChange={(event) => set('address', event.target.value)}
            error={errors.address}
            maxLength={255}
          />
        </div>
      </Form>
    </Modal>
  )
}
