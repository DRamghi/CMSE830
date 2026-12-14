# Find your family's neighborhood near MSU

CMSE 830 final project · Jinhwan Kim

[![Open app](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://find-neighborhood-near-msu.streamlit.app/)

A Streamlit app for international students who come to MSU with children. It compares 172 Census block groups
near MSU (Lansing, East Lansing, Okemos and Haslett) on rent, schools, crime and residents, groups them into
neighborhood types, and shows 5 similar neighborhoods for any block group.

- **Live app:** https://find-neighborhood-near-msu.streamlit.app/
- **All project files are in [`project/`](project/).**
  - [`project/README.md`](project/README.md): data sources, methods, how to run, AI-use disclosure
  - [`project/analysis_final.ipynb`](project/analysis_final.ipynb): analysis notebook
  - [`project/app.py`](project/app.py): Streamlit app
  - [`project/prepare.py`](project/prepare.py): data cleaning, joining and models

## Run locally

Use Python 3.11 or newer.

```bash
git clone https://github.com/DRamghi/CMSE830.git
cd CMSE830/project
python -m pip install -r requirements.txt
streamlit run app.py
```
