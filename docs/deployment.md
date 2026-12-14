# Despliegue en Railway (T46)

Dos servicios en un proyecto de Railway:

| Servicio | Origen | Qué hace |
|---|---|---|
| `Postgres` | Plantilla PostgreSQL de Railway | Base de datos |
| `vetcare-api` | Este repo, raíz, `Dockerfile` | Compila el frontend y lo sirve Django (WhiteNoise) junto con la API en el mismo dominio, sin CORS. Al arrancar aplica las migraciones y, con `SEED_DEMO=1`, carga el seed demo (no hace nada si ya está) |

El servicio responde: `/api/...` (API, Swagger en `/api/docs/`), `/admin/`, `/static/` (admin y Swagger), los archivos del frontend, y `index.html` en cualquier otra ruta para que React Router la resuelva.

## Variables de `vetcare-api`

| Variable | Valor |
|---|---|
| `DJANGO_SECRET_KEY` | Cadena aleatoria larga (`${{secret(64)}}`) |
| `DJANGO_ALLOWED_HOSTS` | `${{RAILWAY_PUBLIC_DOMAIN}}` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://${{RAILWAY_PUBLIC_DOMAIN}}` |
| `FRONTEND_URL` | `https://${{RAILWAY_PUBLIC_DOMAIN}}` (enlaces de los correos) |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Referencias a `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` de `Postgres` |
| `PORT` | `8000` |
| `SEED_DEMO` | `1` para cargar los datos de demostración |
| `DEMO_PASSWORD` | Opcional: contraseña de las cuentas demo. Sin ella, el seed crea una aleatoria y la imprime en el log del despliegue. Si se define después, al arrancar se aplica también a las cuentas demo que ya existían (`sync_demo_passwords`) |
| `DEMO_ADMIN_PASSWORD` | Opcional: contraseña aparte para `admin@vetcare.local`, que puede desactivar cuentas y cambiar roles |

Los correos se escriben en los logs mientras no se configure SMTP (`DJANGO_EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`).

## Probar la imagen en local

```bash
docker build -t vetcare-prod .
docker run --rm --network vetcare-platform_default -p 8099:8000 \
  -e DJANGO_SECRET_KEY=local -e DJANGO_ALLOWED_HOSTS=localhost -e POSTGRES_HOST=db vetcare-prod
```

y abrir http://localhost:8099.
