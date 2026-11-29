## Tarea

T__ · KAN-__ · Historia de usuario o requisitos: <!-- p. ej. US_RECEPTIONIST_01, FR_16, BR_08 -->

## Qué cambia

-

## Cómo probarlo

```bash
docker compose exec api python manage.py migrate
docker compose exec api pytest
```

<!-- Si toca la interfaz, di en qué pantalla y con qué rol se ve el cambio. -->

## Lista de chequeo

- [ ] La rama sale de `main` actualizado y se llama `feat/T<nn>-...`
- [ ] Los commits empiezan con `T<nn>: `
- [ ] Pasan `ruff check .`, `pytest` y `makemigrations --check --dry-run`
- [ ] Pasan `npm run lint` y `npm run build` (si toca el frontend)
- [ ] `docs/development-guide.md` está al día si cambian los endpoints
- [ ] Si toca código de otra tarea, se explica abajo y se menciona a quien la hizo

## Notas para quien revisa

<!-- Decisiones que tomaste, dudas o cosas que quedan para otra tarea. -->
