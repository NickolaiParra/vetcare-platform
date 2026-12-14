# Despliegue en Railway (T46)

Tres servicios en un proyecto de Railway:

| Servicio | Origen | Qué hace |
|---|---|---|
| `Postgres` | Plantilla PostgreSQL de Railway | Base de datos |
| `api` | Este repo, carpeta `backend`, `Dockerfile.prod` | Django + gunicorn. Al arrancar aplica las migraciones y, si `DEMO_PASSWORD` está definida, carga el seed demo (no hace nada si ya está) |
| `web` | Este repo, carpeta `frontend`, `Dockerfile.prod` | React compilado servido por nginx. Reenvía `/api`, `/admin` y `/static` a `api` por la red privada, así el navegador usa un solo dominio y no hace falta CORS |

Solo `web` necesita dominio público. A `api` se le puede generar uno para ver `/api/docs/` directamente.

## Variables

`api`:

| Variable | Valor |
|---|---|
| `RAILWAY_DOCKERFILE_PATH` | `Dockerfile.prod` |
| `DJANGO_SECRET_KEY` | Cadena aleatoria larga |
| `DJANGO_ALLOWED_HOSTS` | Dominio de `web` (y el de `api` si tiene), separados por coma |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://<dominio de web>` |
| `FRONTEND_URL` | `https://<dominio de web>` (enlaces de los correos) |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Referencias a `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` de `Postgres` |
| `PORT` | `8000` |
| `DEMO_PASSWORD` | Opcional: contraseña de las cuentas demo |

`web`:

| Variable | Valor |
|---|---|
| `RAILWAY_DOCKERFILE_PATH` | `Dockerfile.prod` |
| `API_UPSTREAM` | `${{api.RAILWAY_PRIVATE_DOMAIN}}:8000` |

Los correos se escriben en los logs de `api` mientras no se configure SMTP (`DJANGO_EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`).

## Probar las imágenes en local

```bash
docker build -f backend/Dockerfile.prod -t vetcare-api-prod backend
docker build -f frontend/Dockerfile.prod -t vetcare-web-prod frontend
docker run -d --rm --name vc-api-prod --network vetcare-platform_default \
  -e DJANGO_SECRET_KEY=local -e DJANGO_ALLOWED_HOSTS=localhost -e POSTGRES_HOST=db vetcare-api-prod
docker run -d --rm --name vc-web-prod --network vetcare-platform_default -p 8099:8080 \
  -e API_UPSTREAM=vc-api-prod:8000 -e DNS_RESOLVER=127.0.0.11 vetcare-web-prod
```

y abrir http://localhost:8099.
