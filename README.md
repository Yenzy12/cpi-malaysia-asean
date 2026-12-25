# Malaysia's Fight Against Corruption Compared with ASEAN (2012-2025)

DSC651 Data Representation and Reporting Techniques · Group Project

An interactive data story built on Transparency International's Corruption Perceptions Index (CPI) 2025 results. It answers four questions:

1. How has Malaysia's CPI score changed from 2012 to 2025?
2. How does Malaysia's CPI score compare with other ASEAN countries?
3. Which CPI data sources give Malaysia the lowest and highest scores?
4. Which ASEAN countries showed the biggest improvement or decline since 2012?

## Open the dashboard
The page is a deck of 10 full-screen pages: Cover, What is the CPI?, The scores in 3D, Q1–Q4, Findings, Recommendations, Data & method. Turn pages with the mouse wheel, arrow keys, the → button or the Pages menu.

Double-click `index.html`. It works offline because Plotly.js and three.js are bundled in `assets/vendor/`. The font (Mona Sans, SIL Open Font License) is bundled in `assets/fonts/`, so everything works without internet.

## Design
The look comes from **songket**, the Malay cloth woven with gold thread. Gold means Malaysia on every chart. The moving cloth behind the pages is decoration. The 3D chart has its own page ("The scores in 3D"): one ribbon per country from 2012 to 2025, height = CPI score, with names, scores, years and a 0-100 scale.

The layout is responsive: phone, tablet, laptop and large screens.

## Rebuild from the raw data
```
pip install pandas plotly python-calamine
python build_dashboard.py
```
The script reads `data/CPI2025_Results.xlsx` and writes the following:
- `data/processed/asean_cpi_2012_2025.csv`: the cleaned country-year panel (11 × 14)
- `data/processed/asean_cpi_sources_long.csv`: source-level scores in long format
- `data/processed/data_dictionary.csv`: the data dictionary
- `assets/data.js`: all 15 Plotly charts (built in Python) and every headline number shown in the text

## Files
| Path | Purpose |
|---|---|
| `build_dashboard.py` | Data pipeline + all charts (Python / Plotly) |
| `index.html` | Dashboard page and data story |
| `assets/style.css` | Visual design |
| `assets/scene.js` | three.js: moving songket backdrop, and the 3D chart (one ribbon per country) |
| `assets/app.js` | Page-by-page deck (wheel / keys / swipe / menu), chart tabs, fills in the numbers |
| `assets/flags/` | Country flags (flagcdn.com), embedded into the charts by the Python script |

Data: Transparency International, Corruption Perceptions Index 2025.
