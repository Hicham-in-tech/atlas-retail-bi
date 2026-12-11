# Guide équipe – Notion & Git

Équipe : **Hicham** (chef de projet, cœur du pipeline), **Noura**, **Aicha**, **Fatim-Ezzehra**, **Sara**.

## 1. Mettre en place Notion (5 minutes)

### Option A : import manuel (tout de suite)
1. Dans Notion, créez une page **« Atlas Retail BI »**.
2. Choisissez `…` → **Importer** → **CSV**, puis sélectionnez `notion/taches.csv`. Notion crée une base de données.
3. Importez de la même façon `notion/jalons.csv`.
4. Dans la base « taches », changez le type de ces propriétés :
   - `Statut` → **Statut** (À faire / En cours / En revue / Terminé)
   - `Responsable`, `Priorité`, `Taille`, `Checkpoint`, `Branche` → **Sélection**
   - `Jour début`, `Jour fin` → **Nombre**
5. Créez ces vues :
   - **Tableau Kanban** groupé par `Statut` (le flux de travail)
   - **Par personne** : tableau filtré sur `Responsable` (une vue par membre)
   - **Planning** : tableau trié par `Jour début`
6. Invitez les 4 membres sur la page.

### Option B : connecter Notion à Claude Code (pour que Claude mette à jour les tâches)
Dans un terminal :
```powershell
claude mcp add --transport http notion https://mcp.notion.com/mcp
```
Relancez Claude Code, tapez `/mcp`, choisissez **notion** et autorisez l'accès à votre espace. Claude pourra ensuite créer et mettre à jour les tâches directement.

### Flux de travail d'une tâche
`À faire` → `En cours` (quand vous commencez) → `En revue` (Pull Request ouverte) → `Terminé` (fusionnée dans `main` par Hicham)

## 2. Branches Git

| Branche | Qui | Rôle |
|---|---|---|
| `main` | Hicham | Version stable. Toujours verte (tests OK). |
| `hicham` | Hicham + Claude | Travail principal (pipeline, entrepôt, orchestration). Poussée sur `main` régulièrement. |
| `noura` | Noura | API magasins, extracteur HTTP, page Magasins |
| `aicha` | Aicha | Extracteurs Excel + SQLite, dictionnaire, page Clients |
| `fatim-ezzehra` | Fatim-Ezzehra | Formatage, OLAP, page Produits |
| `sara` | Sara | Réconciliation export, benchmark, page Qualité, journal |

### Règle d'or pour éviter les conflits
**Chacune ne modifie QUE ses propres fichiers** (colonne `Fichiers` dans Notion). Les fichiers partagés (`pyproject.toml`, `contracts.py`, `config.py`, `dashboard/app.py`) appartiennent à Hicham. Si vous avez besoin d'un changement dans ces fichiers, demandez-le dans Notion, sans les modifier vous-même.

Les fichiers de chaque membre existent déjà sous forme de **squelettes** (avec `NotImplementedError` et un commentaire `Responsable : …`). Il suffit de les compléter.

### Commandes quotidiennes (pour chaque membre)
```powershell
# Première fois
git clone <URL-du-dépôt>
cd <dossier>
git checkout noura                     # votre branche
py -3.12 -m venv .venv ; .\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"

# Chaque jour, avant de commencer : récupérer le travail de main
git checkout noura
git pull origin main

# Après avoir travaillé
pytest                                 # les tests doivent passer
git add <vos fichiers>
git commit -m "noura: serveur API magasins"
git push origin noura
# Puis ouvrir une Pull Request noura → main sur GitHub et passer la tâche en « En revue »
```

### Hicham (intégration)
```powershell
git checkout hicham ; # ... travail ...
git push origin hicham
git checkout main ; git merge hicham ; git push origin main
# Fusion du travail d'une membre après revue :
git checkout main ; git pull ; git merge origin/noura ; pytest ; git push origin main
```

## 3. Règles de qualité (toutes les branches)
- Chaque fonction a des annotations de type et au moins un test.
- `pytest`, `ruff check .` et `mypy src` passent avant chaque push.
- Pas de chemins absolus, pas de `except:` vide, pas de `float` pour l'argent.
- Chaque membre doit pouvoir **expliquer tout le pipeline** à la soutenance, pas seulement son code.
