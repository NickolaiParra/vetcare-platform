# Contributing to VetCare

How the team works in this repository: branches, commits, pull requests and review. For setup see the [README](README.md); for code conventions see the [developer guide](docs/development-guide.md).

## Workflow

1. Take the task on the Jira board and move it to **In Progress**.
2. Start from an up-to-date `main`:
   ```bash
   git checkout main
   git pull
   git checkout -b feat/T20-ficha-clinica
   ```
3. Commit as you work (see [Commits](#commits)).
4. Push the branch and open a pull request against `main`. Move the task to **In Review**.
5. Another team member reviews it. When it has one approval and the CI is green, it is merged and the branch is deleted.
6. Move the task to **Done**.

Nobody pushes directly to `main`. Every change, including documentation, goes through a pull request.

## Branches

- Name: `feat/T<number>-<short-description>`, for example `feat/T20-ficha-clinica` or `feat/T08-modelos-clientes-clinica`.
- The description is short, lowercase, in Spanish, with words separated by hyphens.
- One branch per task. If a task is too big, split it on the board first.
- Keep the branch up to date with `main` while you work (`git pull origin main`) to avoid conflicts at the end.

## Commits

- Format: `T<number>: <what the commit does>`, in Spanish, for example:
  ```
  T20: agrega el modelo de la ficha clínica
  T20: valida los signos vitales según la especie
  ```
- Use one style per task: a verb (`agrega`, `corrige`, `documenta`) or a short description of the change. Do not add other prefixes such as `feat:` or `ci:`; the task number already says what the commit belongs to.
- One topic per commit. Each commit should leave the tests passing.
- Never commit `.env`, credentials or generated files (`node_modules/`, `dist/`).

## Pull requests

- Title: `T<number>: <task name>`, for example `T18: registro de propietarios y mascotas`.
- Fill in the template that GitHub loads when you open the pull request: task, what changes, how to test it and the checklist.
- One task per pull request.
- If you change code that belongs to another task, say so in the description and mention its author, for example `@usuario`.

Before opening it, run the same checks as the CI:

```bash
docker compose exec api ruff check .
docker compose exec api pytest
docker compose exec api python manage.py makemigrations --check --dry-run
docker compose exec web npm run lint
docker compose exec web npm run build
```

Also update `docs/development-guide.md` when you add or change endpoints.

## Review

- Every pull request needs **one approval** from a team member other than its author.
- The reviewer checks that:
  - the change does what the task says and nothing outside it;
  - business rules are enforced in the backend and cite their requirement (`FR_xx`, `BR_xx`);
  - there are tests for the new behavior and the CI is green;
  - user-facing text is in Spanish.
- Mark a comment as blocking only when it must be fixed before merging; anything else is a suggestion.
- The author answers each comment and pushes fixes as new commits. Request a new review when done.

## Protection of `main` (repository owner)

These rules are configured on GitHub, not in the code, so only the repository owner can apply them. Go to **Settings → Branches → Add classic branch protection rule** and set:

| Setting | Value |
|---|---|
| Branch name pattern | `main` |
| Require a pull request before merging | On |
| Require approvals | 1 |
| Dismiss stale pull request approvals when new commits are pushed | On |
| Require status checks to pass before merging | On, with the checks `backend` and `frontend` |
| Require branches to be up to date before merging | On |
| Do not allow bypassing the above settings | On |
| Allow force pushes / Allow deletions | Off |

The `backend` and `frontend` checks are the jobs of `.github/workflows/ci.yml` (T03). They appear in the search box after the CI has run at least once on GitHub.
