# Neighborhoods near MSU

[![Open app](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://find-neighborhood-near-msu.streamlit.app/)

[Open the live app](https://find-neighborhood-near-msu.streamlit.app/) — no installation needed.

This project helps international families compare housing, schools and recorded crime near MSU.
It covers 172 Census block groups near MSU in Lansing, East Lansing, Okemos and Haslett.

## What is new since the midterm

- **Similar neighborhoods:** for each block group, the 5 block groups with the closest values on 8 standardized
  variables (KNN with a distance that allows missing values), shown in a comparison popup and on the map.
- **Evaluation of the similar search** against two baselines (the 5 nearest block groups on the map and 5 random ones):
  external hold-out variables, hiding one variable, and compactness. A check of how missing crime data affect it.
- **Neighborhood types (k-means):** 3 types chosen with the elbow and silhouette, shown on a PCA plot and as
  a map layer and filter.
- **Linear regression:** whether the city still matters for the share of families with children after income,
  education and distance are included, with 5-fold cross-validation.
- **App:** key findings and analysis pages, a how-to guide, neighborhood type filter, and a fuller AI disclosure.

## How to read the information

- **Schools are a comparison reference, not a confirmed school assignment.** For each block group, the app uses all schools in the school district containing its center point. The school score is their mean available OverallIndex. This does not confirm which district or school an individual home or child would be assigned to.
- **Rent combines housing types and sizes.** It is the Census median gross rent for rental homes paying cash rent, without separating apartments from houses or small homes from large homes. It is not a comparison of similar-sized homes or a current listing price.
- **Missing data:** The datasets used in this analysis contain missing values, shown in gray on the map. Crime comparisons in the notebook use only Lansing and East Lansing because Okemos and Haslett have incomplete coverage.
- **Census estimates:** The ACS statistics are based on a sample survey and have sampling error. They are estimates, not exact values for every household or resident.
- Recorded crime counts are published records, not population-adjusted crime rates. GVA gun incidents are a separate map layer and are not added to police counts.

## Run locally

Use Python 3.11 or newer.

```bash
git clone https://github.com/DRamghi/CMSE830.git
cd CMSE830/project
python -m pip install -r requirements.txt
streamlit run app.py
```

The app automatically prepares missing results and uses saved results when available.
No API key or data download is needed.

## Project files

The following 20 files are in `project/`:

```text
.gitignore
README.md
requirements.txt
app.py                      Start the app
prepare.py                  Clean, join and analyze data
analysis_final.ipynb        Data checks, analysis, evaluation and interpretation
housing.py                  Variables and radar tiers
map_utils.py                Map colors, markers and popups
dashboard.py                Controls and neighborhood details
analysis_page.py            Data & Prep and Analysis pages
about_page.py               Data information and AI disclosure
.streamlit/config.toml      Theme
map_component/index.html    Map view and clicks
data/input/census.csv
data/input/block_groups.geojson
data/input/schools.csv
data/input/districts.geojson
data/input/crime.csv
data/input/crime_coverage.csv
data/input/gun_incidents.csv
```

**Input data → prepare.py → analysis and Streamlit.**
The app creates its results in `data/processed/`. Open `analysis_final.ipynb` for the analysis questions.

## Similar neighborhoods

Click a block group and press **Compare 5 similar neighborhoods** to see the 5 block groups with the closest values on rent,
home value, household income, households with children, adult education, district school score, recorded crime
and distance to MSU. Values are standardized (crime counts are log-transformed first), and the distance uses only
the variables both block groups have, so missing rent is not imputed. The **Analysis** page compares
the results with the 5 nearest block groups on the map and 5 random ones.

## Neighborhood types

k-means groups the block groups into 3 types (student area, moderate-income family area, higher-income family
area) using 7 standardized variables: household income, adult education, households with children, poverty,
vacant housing, distance to MSU and district school score. Rent is excluded because it is missing in 54 block
groups. Choose **Neighborhood type** in **Select Variables** to color the map by type. The **Analysis** page shows
the types on a PCA plot, how K was chosen and the checks.

## Data sources

The input files are local study-area extracts.

| File in data/input | Source and contents |
| --- | --- |
| census.csv | [2026 Census Planning Database](https://www.census.gov/data/developers/data-sets/planning-database.html): ACS 2020–2024 housing, income, education, household and population estimates. Median gross rent: [2024 ACS 5-Year B25064](https://api.census.gov/data/2024/acs/acs5/groups/B25064.html). |
| block_groups.geojson | [2025 TIGER/Line](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html): block-group boundaries and place names. |
| schools.csv | [Michigan school GIS](https://gisagocss.state.mi.us/arcgis/rest/services/CSS/Schools_Districts/MapServer/0): school locations; [2024–25 MDE School Index](https://www.michigan.gov/mde/services/school-performance-supports/accountability/school-index): school scores. |
| districts.geojson | [Michigan district GIS](https://gisagocss.state.mi.us/arcgis/rest/services/OpenData/michigan_geographic_framework/MapServer/10): school district boundaries. |
| crime.csv | [Lansing Police](https://www.lansingmi.gov/crime-mapping) and [East Lansing Police / CrimeMapping.com](https://www.cityofeastlansing.com/358/Crime-Mapping): published records for April 10–October 6, 2026. |
| crime_coverage.csv | Coverage labels based on overlap with provider cities: available, partial or unavailable. |
| gun_incidents.csv | [Gun Violence Archive](https://www.gunviolencearchive.org/): incidents for April 10–October 6, 2026, with approximate locations. |

## AI use disclosure

**Tools and use.** I used ChatGPT 6.1 Sol and Claude to help find and combine datasets, write Python and Streamlit code, and check my analysis.

**Example prompts.**
- "How can I combine Census block-group statistics, block-group boundaries and school district information, and show them together on one map?"
- "Okemos and Haslett have no police data. Does this missing crime value distort the similar-neighborhood results? Should I drop crime or fill it with a township average?"
- "To test my KNN, I hide one variable, find the 5 nearest neighborhoods, and predict the hidden value from them. This can show that the method works. But does it really show that the 5 neighborhoods the app picks are similar?"

**How I checked the outputs.** I ran every notebook and the app, and compared numbers with the source tables. One example: the first evaluation hid one variable and searched with the other 7, so it did not test the 8-variable result the app actually shows. I pointed this out and changed the main evaluation to use 8 variables that are not used in the search (renters, vacancy, poverty, other language, age groups). I also tested crime by running the search with and without it before deciding to keep it.

**My own work.** I chose the users, the questions, the study area and the data sources, and decided how to handle missing rent and crime, which variables to use for similar neighborhoods and how to evaluate them. I also designed the app from the user's point of view. Beyond checking the numbers statistically, I interpreted the results using the local context of the MSU area so they reflect real housing conditions. I reviewed and edited all interpretations, and I am responsible for all submitted work.
