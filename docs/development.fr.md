# Développement

## Prérequis

- Python 3.14+, [uv](https://docs.astral.sh/uv/)
- Node.js 22+

## Backend

Depuis la racine du dépôt, où se trouve `pyproject.toml` :

```bash
uv sync --extra dev
uv run uvicorn app.main:app --app-dir backend --reload --port 8080
uv run pytest      # les tests tournent en parallèle (pytest-xdist)
```

### Migrations de la base

Le schéma est géré par [Alembic](https://alembic.sqlalchemy.org/) : l'application applique les révisions en attente (`backend/app/migrations/versions/`) au démarrage. Après avoir modifié un modèle, générez une révision depuis la racine du dépôt, relisez-la, et commitez-la avec le modèle :

```bash
uv run alembic revision --autogenerate -m "add user locale"
uv run alembic check   # plus aucune différence entre les modèles et les révisions
```

Une révision publiée n'est jamais modifiée : corrigez-la par une nouvelle.

## Frontend

```bash
cd frontend
npm install
npm run start   # proxy vers localhost:8080
```

## Ce site de documentation

Ce site est construit avec [MkDocs](https://www.mkdocs.org/) et le thème [Material for MkDocs](https://squidfunk.github.io/mkdocs-material/), à partir du répertoire `docs/` et de `mkdocs.yml` à la racine du dépôt. Les pages françaises sont les fichiers `*.fr.md` à côté des pages anglaises (plugin [mkdocs-static-i18n](https://ultrabug.github.io/mkdocs-static-i18n/)) ; une page sans traduction s'affiche en anglais.

```bash
pip install -r docs/requirements.txt
mkdocs serve      # aperçu en direct sur http://127.0.0.1:8000
mkdocs build      # site statique dans ./site
```

Les pushs sur `master` qui touchent `docs/**` ou `mkdocs.yml` sont publiés automatiquement sur GitHub Pages : voir `.github/workflows/docs.yml`.

## Intégration continue et versions

| Workflow | Déclencheur | Rôle |
| --- | --- | --- |
| `ci.yml` | push sur `dev`, pull requests | Ruff (lint et format) et tests du backend, contrôles et build de production du frontend |
| `docker.yml` | pull requests | Construit l'image et vérifie que `/api/health` répond |
| `docs.yml` | push sur `master`, pull requests qui touchent la doc | Construit ce site (`--strict`) et le publie sur GitHub Pages |
| `release-please.yml` | push sur `master` | Ouvre la pull request de version, puis lance `publish.yml` sur le nouveau tag |
| `publish.yml` | tag `X.Y.Z` | Lint, contrôle du tag et de la version, images Docker sur GHCR et Docker Hub, release GitHub |
| `stale.yml` | quotidien | Marque puis ferme les issues et pull requests inactives |
| `dependabot-automerge.yml` | pull requests de Dependabot | Active la fusion automatique des pull requests de Dependabot |

Une version est un tag `X.Y.Z` sur `master`, créé par [Release Please](https://github.com/googleapis/release-please) à partir des [Conventional Commits](https://www.conventionalcommits.org/) : `fix:` incrémente `Z`, `feat:` incrémente `Y`, `feat!:` ou un pied de page `BREAKING CHANGE:` incrémente `X`.

1. Fusionnez `dev` dans `master`.
2. Release Please ouvre (ou met à jour) la pull request de version : elle écrit `CHANGELOG.md` et fixe la version dans `pyproject.toml`, `uv.lock`, `frontend/package.json` et `frontend/package-lock.json`.
3. La fusion de cette pull request crée le tag et un brouillon de release GitHub, puis lance `publish.yml` sur le tag. Un tag créé avec le jeton du workflow ne déclenche aucun workflow : `release-please.yml` lance donc lui-même `publish.yml`, par `workflow_dispatch` sur le tag.

Après une version, `release-please.yml` fusionne `master` dans `dev` : faites un pull de `dev` avant de reprendre le travail dessus. Un tag poussé à la main déclenche toujours `publish.yml`.

La publication sur Docker Hub demande le secret de dépôt `DOCKERHUB_TOKEN` (jeton d'accès en lecture et écriture sur `cyrius44/powerdns-ui`).
