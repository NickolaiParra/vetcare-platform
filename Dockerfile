# Imagen de producción (Railway, T46): un solo servicio. Compila el frontend con Vite y lo sirve
# Django (WhiteNoise) junto con la API, en el mismo dominio y sin CORS. Para desarrollo se usa
# docker-compose.yml con los Dockerfile de backend/ y frontend/.

FROM node:22-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod \
    FRONTEND_DIST=/app/frontend_dist \
    PORT=8000
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /frontend/dist ./frontend_dist

# collectstatic no usa la base de datos ni la clave real.
RUN DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput

EXPOSE 8000
# Migra al arrancar y, con SEED_DEMO=1, carga los datos de demostración (no hace nada si ya están;
# la contraseña es DEMO_PASSWORD o una aleatoria que se imprime en el log). Si DEMO_PASSWORD está
# definida, también se la pone a las cuentas demo que ya existían (el admin usa
# DEMO_ADMIN_PASSWORD si está definida).
CMD ["sh", "-c", "python manage.py migrate --noinput && if [ \"$SEED_DEMO\" = 1 ]; then python manage.py seed_demo; fi && if [ -n \"$DEMO_PASSWORD$DEMO_ADMIN_PASSWORD\" ]; then python manage.py sync_demo_passwords; fi && exec gunicorn config.wsgi:application --bind [::]:${PORT} --workers ${WEB_CONCURRENCY:-2} --access-logfile -"]
