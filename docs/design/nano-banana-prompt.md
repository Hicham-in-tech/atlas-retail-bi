# Prompt for Nano Banana: dashboard mock-ups

Paste one block at a time (one image per page). The prompts are in English because image models follow English best; the UI text stays in French. The data in these mock-ups is illustrative, so never copy their numbers into the report.

## Prompt 1: Executive overview (generate this one first)

```text
High-fidelity UI mockup of a desktop business-intelligence dashboard, 16:9, 1600x900, flat modern
SaaS style, crisp vector rendering, no device frame, no people, no 3D.

Product: "Atlas Retail BI", an executive dashboard for a Moroccan retail chain (electronics,
furniture, clothing, accessories; stores in Agadir, Casablanca, Marrakech, Rabat).
All UI text in French. Currency "MAD" with French number format (1 234 567,89 MAD).

Layout:
- Left sidebar, white, 260px: title "Filtres"; controls "Période" (date range 01/01/2025 – 30/11/2026),
  "Ville du magasin", "Catégorie", "Segment client" (multiselect pills), a blue outline button
  "Réinitialiser les filtres"; at the bottom a small grey caption "Données au 11/12/2026 06:00".
- Page background #f9f9f9. Main area title "Vue exécutive" (28px, near-black #191919) and a subtitle
  line in grey: "Période : 01/01/2025 – 30/11/2026 · Snapshot 20261211T060000Z".
- Two rows of four white KPI cards with a thin 1px light-grey border and 8px radius:
  "Chiffre d'affaires net 48,2 M MAD ▲ 6,1 %", "Marge brute 13,9 M MAD ▲ 4,8 %",
  "Taux de marge 28,8 %", "Commandes 22 950", "Panier moyen 2 100 MAD", "Unités vendues 101 300",
  "Clients actifs 1 000", "Taux de réachat 87,4 %". Deltas in green #006c10 or red #dc3c3d with small arrows.
- Below, a wide card (2/3 width): line chart "Chiffre d'affaires et marge brute par mois", two thin
  2px lines (blue #257de0 and dark blue #1757ac) over Jan 2025 – Nov 2026, a clear November peak,
  light horizontal gridlines only, legend top-left, a hover tooltip visible on November 2025.
- Right card (1/3 width): vertical bar chart "Croissance mensuelle (%)", bars above zero in blue
  #1757ac and below zero in red #dc3c3d, grey zero line.

Design rules: system sans-serif font (like Segoe UI / Inter), generous whitespace, 24px gutters,
no gradients, no shadows except a very subtle card shadow, no icons except tiny arrows, colours only
from: #257de0, #1757ac, #f47230, #00b894, #f2a600, #dc3c3d, #006c10, greys #191919 #666666 #e7e7e7.
```

## Prompts 2–5: other pages (same style; add this header line)

Start each prompt with: `Same visual style, sidebar and colours as the previous "Atlas Retail BI" mockup.` Then add:

- **Produits**: `Page title "Performance produits". Grouped horizontal bars "CA et marge par catégorie" with fixed category colours Electronics #257de0, Furniture #f47230, Clothing #00b894, Accessories #f2a600 and value labels. "Top 10 produits" horizontal bar list. Scatter "Quantité vs taux de marge" (bubble size = revenue, symbols circle/square/diamond/triangle per category) with a light red shaded zone "Faible marge < 5 %". Breadcrumb "Toutes catégories › Accessories".`
- **Magasins**: `Page title "Performance des magasins". Bars "CA par ville du magasin" in one blue with labels. Heatmap "Ville × Catégorie" 4x4 in a blue light-to-dark scale with values in each cell plus a totals row and column. Table comparing 8 stores (CA, marge, commandes).`
- **Clients**: `Page title "Analyse clients". Two KPI cards (Clients actifs, Taux de réachat). Bars by segment (Consumer, Small Business, Corporate). Table "Top 20 clients" with ID, segment, CA. Matrix "Résidence du client × Ville du magasin".`
- **Qualité & détail**: `Page title "Qualité des données & détail". Status badge "✓ Quality gate réussi" in green with icon. Waterfall chart "Réconciliation" : Lignes brutes 60 400 → Doublons −300 → Rejetées −1 224 → Annulées −2 390 → Acceptées 56 486 (blue totals, grey decreases). Bars "Rejets par motif". Searchable transaction table with a button "Exporter CSV".`

## How to use the result
1. Generate prompt 1, and regenerate until the layout matches the wireframe in `docs/08 §4`.
2. Share the images in Notion (Design page) so the team has one visual target.
3. If the mock-up suggests a better arrangement, update `docs/08`. The colours stay the validated ones in `theme.py`.
