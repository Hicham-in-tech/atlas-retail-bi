You are helping the lead of a 5-person student team keep their Notion task board in sync with their code project. You have access to their Notion workspace. Work carefully, in French for all Notion content, and report what you changed.

## 1. The project (context only)
Atlas Retail BI: a Master Big Data & AI "Advanced Python Programming" capstone (15 days, graded on a 20-point rubric). Four synthetic data sources go through a quality-gated ETL into a DuckDB star schema, shown in a 6-page Streamlit dashboard, orchestrated with Prefect, tested with pytest. The repository is at `C:\Users\Programation\Desktop\dataASNS-prj` (private GitHub repo `atlas-retail-bi`). You do NOT need to change any code.

Team (one owner per file, one Git branch per person):
- Hicham (lead): branch `hicham`; core pipeline, warehouse, orchestration, executive page, exports, design system.
- Noura (`noura`): stores API, HTTP extractor, Stores page, report sources section.
- Aicha (`aicha`): Excel and SQLite extractors, data dictionary script, Customers page.
- Fatim-Ezzehra (`fatim-ezzehra`): formatting module, OLAP operations, Products page.
- Sara (`sara`): export reconciliation script, benchmark, Data-quality page, contribution log.

## 2. What is in Notion now
The lead imported two CSV files as databases. Their current content is OUTDATED (everything after day 2 still says "À faire"):
- Database **taches.csv** (the task board). Properties: Tâche (title), Responsable, Statut, Priorité, Taille, Jour début, Jour fin, Checkpoint, Branche, Fichiers, Dépendances, Description, Critères d'acceptation. Some properties were imported as text, some as select (Statut, Priorité, Taille) and some as numbers (Jour début, Jour fin); keep the types that exist.
- Database **jalons.csv** (milestones CP1 to CP4). Properties: Jalon (title), Jour, Statut, Preuve attendue, Responsable.
Other pages in the sidebar (get started with php, Classroom Home, New page) are unrelated. Do not touch them.

## 3. Source of truth
The up-to-date data is in two files in the repository (already committed):
- `C:\Users\Programation\Desktop\dataASNS-prj\notion\taches.csv` (42 rows)
- `C:\Users\Programation\Desktop\dataASNS-prj\notion\jalons.csv` (4 rows)
Read them as UTF-8. The first column of each is the title and the unique key. Expected totals in taches.csv: 35 Terminé, 1 En cours, 6 À faire.

## 4. What to do
1. Check that you can read and write the two databases. If you cannot, STOP and tell the lead exactly what is missing (do not improvise another route).
2. Sync `taches.csv` into the **taches.csv** database:
   - Match each row by the exact title (Tâche). Update every property that differs.
   - Create the rows that do not exist yet (8 new ones, titles starting with "J10-11", "J11", "J11-12", "J12").
   - Allowed values: Statut = `À faire` | `En cours` | `Terminé` (add the option `En cours` if it is missing); Priorité = `Haute` | `Moyenne` | `Basse`; Taille = `S` | `M` | `L`; Jour début / Jour fin are numbers.
   - NEVER delete a row or page. If a row exists in Notion but not in the CSV, leave it and list it in your report.
3. Sync `jalons.csv` into the **jalons.csv** database the same way (CP1 and CP2 are `Terminé`, the others `À faire`).
4. Improve the usability of the task board without changing its data:
   - Rename the databases to "Tâches" and "Jalons".
   - Add views: **Tableau par statut** (board grouped by Statut), **Par personne** (grouped by Responsable), **Calendrier de jours** (sorted by Jour début), and one filtered view per member (Responsable = that person, Statut ≠ Terminé).
   - Add a short page "Pilotage Atlas Retail BI" with: the 4 milestones and their status, the count of tasks per Statut, and a link to each database. Write it in French.
5. Create a page "Guide équipe : Notion et Git" from `notion\GUIDE-NOTION-ET-GIT.md` (copy its content, in French, keep the code blocks).
6. Keep sharing settings unchanged: do not publish anything to the web and do not invite anyone.

## 5. Rules
- Use French for everything you write in Notion. Keep accents and the "–" character in titles exactly as in the CSV.
- Make no change that is not listed above. When unsure, do nothing and ask.
- Do not put passwords, tokens or e-mail addresses anywhere.

## 6. Report back (short)
List: rows updated, rows created, rows left untouched because they are only in Notion, views created, pages created, and anything you could not do with the reason. Then verify and state the final counts per Statut (expect 35 / 1 / 6) and the 4 milestones.

## 7. Later updates (the lead will ask again)
When the lead says "sync Notion", re-read the two CSV files and repeat sections 4.2 and 4.3 only. When a teammate's pull request is merged, the lead may instead tell you "task X is done": set that row's Statut to `Terminé` and nothing else.
