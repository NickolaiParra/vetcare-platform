# Frontend VetCare

React + TypeScript con Vite. Ver el README de la raíz para levantar todo con Docker.

```bash
npm install
npm run dev     # http://localhost:5173 (redirige /api al backend en :8000)
npm run lint
npm run build
```

Carpetas:

- `src/api/`: cliente HTTP (axios) y llamadas a la API.
- `src/features/`: un módulo por dominio (auth, clients, scheduling, inventory…).
- `src/components/`: componentes reutilizables (Form, Tabla, Botón…).
- `src/pages/`: pantallas enrutadas.
