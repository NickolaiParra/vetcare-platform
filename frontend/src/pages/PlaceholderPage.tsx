import { Card } from '../components/Feedback'
import { PageHeader } from '../components/PageHeader'

/** Pantalla temporal para los módulos que aún no se construyen. */
export function PlaceholderPage({ title, description }: { title: string; description: string }) {
  return (
    <>
      <PageHeader title={title} subtitle={description} />
      <Card>
        <p className="muted">Esta pantalla está en construcción.</p>
      </Card>
    </>
  )
}
