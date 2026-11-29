import { useState, type ReactNode } from 'react'
import { Button } from './Button'
import { Modal } from './Modal'

/** Texto de la política de tratamiento de datos y términos de uso (Ley 1581 de 2012). */
function PolicyContent() {
  return (
    <div className="policy">
      <p className="muted">
        VetCare es un proyecto académico del curso Ingeniería de Software II de la Universidad Nacional
        de Colombia, sede Bogotá. Este texto describe cómo se tratarían los datos en la clínica que use
        el sistema.
      </p>

      <h3>1. Responsable del tratamiento</h3>
      <p>
        La clínica veterinaria que opera VetCare es la responsable de los datos personales que registras
        en el sistema, conforme a la Ley 1581 de 2012 y el Decreto 1377 de 2013.
      </p>

      <h3>2. Datos que recogemos</h3>
      <ul>
        <li>Tus datos de identificación y contacto: nombre, cédula, correo, teléfono y canal preferido.</li>
        <li>Los datos de tus mascotas y su historia clínica.</li>
        <li>Los datos de uso del sistema: inicios de sesión y acciones sobre las historias clínicas.</li>
      </ul>

      <h3>3. Para qué los usamos</h3>
      <ul>
        <li>Crear y gestionar tu cuenta y la de tus mascotas.</li>
        <li>Agendar citas y enviarte confirmaciones y recordatorios por el canal que elijas.</li>
        <li>Prestar la atención veterinaria y llevar la historia clínica.</li>
        <li>Cumplir obligaciones legales y mantener la seguridad del sistema.</li>
      </ul>
      <p>No vendemos ni compartimos tus datos con terceros para fines comerciales.</p>

      <h3>4. Tus derechos</h3>
      <p>
        Puedes conocer, actualizar y rectificar tus datos, pedir prueba de esta autorización, revocarla o
        solicitar que se supriman tus datos cuando no exista un deber legal de conservarlos, y presentar
        quejas ante la Superintendencia de Industria y Comercio.
      </p>

      <h3>5. Términos de uso</h3>
      <ul>
        <li>Tu cuenta es personal: no compartas tu contraseña.</li>
        <li>La información que registras debe ser verdadera y estar actualizada.</li>
        <li>
          Las historias clínicas no se borran; las correcciones quedan como versiones nuevas, por
          seguridad del paciente.
        </li>
      </ul>

      <h3>6. Contacto</h3>
      <p>
        Para ejercer tus derechos o resolver dudas, escribe al correo de contacto de la clínica o acércate
        a la recepción.
      </p>
    </div>
  )
}

/** Enlace que abre la política en una ventana modal. */
export function PrivacyLink({ children = 'Política de privacidad y términos' }: { children?: ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" className="link-button" onClick={() => setOpen(true)}>
        {children}
      </button>
      {open && (
        <Modal
          title="Política de tratamiento de datos y términos de uso"
          onClose={() => setOpen(false)}
          footer={<Button onClick={() => setOpen(false)}>Entendido</Button>}
        >
          <PolicyContent />
        </Modal>
      )}
    </>
  )
}

interface TermsCheckboxProps {
  checked: boolean
  onChange: (checked: boolean) => void
  error?: string
}

/** Casilla obligatoria de aceptación al crear o activar una cuenta. */
export function TermsCheckbox({ checked, onChange, error }: TermsCheckboxProps) {
  return (
    <div className={`field terms-field ${error ? 'field-invalid' : ''}`}>
      <label className="terms-check">
        <input
          type="checkbox"
          checked={checked}
          onChange={(event) => onChange(event.target.checked)}
          aria-invalid={Boolean(error)}
        />
        <span>
          Acepto la <PrivacyLink>política de tratamiento de datos y los términos de uso</PrivacyLink>.
        </span>
      </label>
      {error && <p className="field-error">{error}</p>}
    </div>
  )
}
