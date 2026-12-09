"""Data & Prep and Analysis pages. They show the checks and results behind the map."""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import streamlit as st

from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

from housing import METRICS, PROFILE, PEOPLE, TYPE_COLORS
from prepare import (DATA, CRIME_START, CRIME_END, SIMILAR_FEATURES, MIN_FEATURES, N_SIMILAR, CLUSTER_FEATURES,
                     N_TYPES, TYPE_NAMES, cluster_features, run_clusters, child_regression, evaluate_similar)

CITIES = ['East Lansing', 'Lansing', 'Okemos', 'Haslett']
CITY_COLORS = dict(zip(CITIES, sns.color_palette('Set2', 4)))
CITY_MARKERS = {'East Lansing': 'o', 'Lansing': 's', 'Okemos': '^', 'Haslett': '*'}
RENT = 'Med_Gross_Rent_ACS_20_24'
CHILDREN = 'pct_HHD_PPL_Und_18_ACS_20_24'
RENTERS = 'pct_Renter_Occp_HU_ACS_20_24'

# Readable names for the column names.
LABELS = {}
for name, (column, unit) in METRICS.items():
    LABELS[column] = name
for name, (column, unit, lower_is_better) in PROFILE.items():
    LABELS[column] = name
for name, column in PEOPLE.items():
    LABELS[column] = name
LABELS['Median_Age_ACS_20_24'] = 'Median age'


@st.cache_data(show_spinner=False)
def k_choice(X):
    """Inertia and silhouette for K = 2 to 8 on the standardized cluster variables."""
    rows = []
    for k in range(2, 9):
        model = KMeans(n_clusters=k, n_init=20, random_state=42).fit(X)
        rows.append({'K': k, 'inertia': model.inertia_, 'silhouette': silhouette_score(X, model.labels_)})
    return pd.DataFrame(rows)


@st.cache_data(show_spinner=False)
def evaluate_cached(_bg):
    """The similar-search checks take a few seconds, so they are computed once."""
    return evaluate_similar(_bg)


def page_style(map_page, title):
    st.markdown('''<style>
    [data-testid="stHeader"], [data-testid="stSidebar"] {display:none;}
    .block-container {max-width:1100px;padding:1rem 1.5rem;}
    h1 {font-size:1.8rem !important;}
    h2 {font-size:1.35rem !important;margin-top:1.2rem !important;}
    </style>''', unsafe_allow_html=True)
    st.page_link(map_page, label='← Back to map')
    st.title(title)


def crime_comparable(bg):
    """Crime is compared only in Lansing and East Lansing. Okemos and Haslett coverage is incomplete."""
    frame = bg.copy()
    frame.loc[frame.area_name.isin(['Okemos', 'Haslett']), 'general_crime_count'] = np.nan
    return frame


def render_prep(bg, map_page):
    page_style(map_page, 'Data & Preparation')
    st.write(f'One row is one Census block group (a small area of about 600–3,000 people). '
             f'The study area has {len(bg)} block groups in Lansing, East Lansing, Okemos and Haslett.')

    st.header('1. How the sources were combined')
    st.markdown(f'''
1. **Census statistics + boundaries:** joined by block-group ID (GEOID). Each block group must match exactly one row.
   Duplicate GEOIDs: **{bg.GEOID.duplicated().sum()}**.
2. **Study area:** keep block groups with at least 70% of their area within 10 km of MSU Main Library.
   Township-labeled block groups are excluded.
3. **School district:** the district that contains the block-group center (spatial join).
   The school score is the mean 2024–25 School Index of that district's schools.
4. **Police records** ({CRIME_START} to {CRIME_END}): each record is placed in the block group that contains its
   location (point-in-polygon). Exact duplicate records are removed.
5. **GVA gun incidents:** kept as a separate map layer and not added to police counts, because the
   same event may appear in both sources.
''')

    st.header('2. Missing values')
    rows = []
    for column in SIMILAR_FEATURES.values():
        rows.append({'variable': LABELS[column], 'missing': bg[column].isna().sum()})
    rows.append({'variable': LABELS[RENTERS], 'missing': bg[RENTERS].isna().sum()})
    missing = pd.DataFrame(rows)
    missing['missing %'] = missing['missing'] / len(bg) * 100
    missing = missing.sort_values('missing %')
    fig, ax = plt.subplots(figsize=(8, 3.6), layout='constrained')
    ax.barh(missing['variable'], missing['missing %'], color='#8b9098')
    for y, (pct, count) in enumerate(zip(missing['missing %'], missing['missing'])):
        ax.text(pct + .5, y, f'{count}', va='center', fontsize=9)
    ax.set_xlabel(f'Missing (% of {len(bg)} block groups) · number = block groups')
    ax.set_title('Rent is missing for about 1 in 3 block groups', loc='left', fontweight='bold')
    ax.spines[['top', 'right']].set_visible(False)
    st.pyplot(fig)
    st.caption('Crime is missing where no police feed covers the area (Okemos and Haslett). '
               'Census values are missing when the Census Bureau does not publish an estimate for a small area.')

    st.header('3. Why is rent missing?')
    frame = bg[[RENT, RENTERS]].copy()
    frame['Rent'] = np.where(frame[RENT].isna(), 'Rent missing', 'Rent available')
    groups = ['Rent available', 'Rent missing']
    counts = frame['Rent'].value_counts()
    fig, ax = plt.subplots(figsize=(8, 3.2), layout='constrained')
    sns.boxplot(data=frame, x=RENTERS, y='Rent', order=groups, color='#9ccbea', ax=ax)
    ax.set_yticks(range(2), [f'{group}\nn={counts[group]}' for group in groups])
    ax.set_xlabel('Renter households (%)')
    ax.set_ylabel('')
    ax.set_xlim(0, 100)
    ax.set_title('Rent is missing mostly where few homes are rented', loc='left', fontweight='bold')
    ax.spines[['top', 'right']].set_visible(False)
    st.pyplot(fig)
    available = frame.loc[frame.Rent.eq('Rent available'), RENTERS].median()
    missing_rent = frame.loc[frame.Rent.eq('Rent missing'), RENTERS].median()
    st.markdown(f'''
The median renter share is **{available:.0f}%** where rent is available and **{missing_rent:.0f}%** where it is
missing. Rent is missing because these areas have very few rental homes, so the Census cannot estimate a median.

**Decision:** rent is **not imputed**. A predicted rent for an area with almost no rentals would not help a family
looking for a rental, and the model would have to predict outside the range of the data. Missing rent is shown as
gray on the map and as N/A in tables, and it tells the user that this area is mostly owner-occupied.
''')

    st.header('4. Crime coverage')
    coverage = pd.crosstab(bg.area_name, bg.crime_coverage).reindex(CITIES)
    st.dataframe(coverage, width='content')
    st.markdown('''**Decision:** police data are available only for Lansing and East Lansing. Areas without coverage
are N/A, not zero. Charts that compare crime use only Lansing and East Lansing. The counts are published records,
not rates, because the number of incidents in an area is what a resident experiences.''')

    st.header('5. Preparing the variables for similarity')
    crime = bg['general_crime_count'].dropna()
    fig, axes = plt.subplots(1, 2, figsize=(9, 2.8), layout='constrained')
    axes[0].hist(crime, bins=25, color='#e87533')
    axes[0].set_title('Recorded crime count', fontsize=11)
    axes[1].hist(np.log1p(crime), bins=25, color='#448dc2')
    axes[1].set_title('log(1 + count)', fontsize=11)
    for ax in axes:
        ax.set_ylabel('Block groups')
        ax.spines[['top', 'right']].set_visible(False)
    fig.suptitle('A few block groups have very high counts; the log scale reduces their weight',
                 x=0.01, ha='left', fontweight='bold')
    st.pyplot(fig)
    st.markdown(f'''
- **Log transform:** crime counts are right-skewed, so log(1 + count) is used before scaling.
- **Standardization:** every variable is converted to a z-score (mean 0, SD 1), so dollars, percents and km have
  the same weight in the distance.
- **Minimum data:** a block group needs at least {MIN_FEATURES} of the {len(SIMILAR_FEATURES)} values to be compared.
  {(bg[list(SIMILAR_FEATURES.values())].notna().sum(axis=1) < MIN_FEATURES).sum()} block groups (mostly the MSU
  campus with few households) do not meet this.
''')


def correlation_chart(frame, target, title):
    """Bars show Pearson r with the target. Color shows the sign; n is the number of available pairs."""
    columns = ['Med_Gross_Rent_ACS_20_24', 'Med_House_Value_BG_ACS_20_24', 'Med_HHD_Inc_BG_ACS_20_24',
               'pct_College_ACS_20_24', CHILDREN, 'Median_Age_ACS_20_24', 'pct_Othr_Lang_ACS_20_24',
               'general_crime_count', 'district_overall_mean']
    rows = []
    for column in columns:
        if column == target:
            continue
        pair = frame[[target, column]].dropna()
        rows.append({'variable': LABELS[column], 'r': pair[target].corr(pair[column]), 'n': len(pair)})
    result = pd.DataFrame(rows).sort_values('r')
    colors = ['#448dc2' if r > 0 else '#e87533' for r in result.r]
    fig, ax = plt.subplots(figsize=(6, 3.8), layout='constrained')
    ax.barh(result.variable, result.r, color=colors)
    ax.axvline(0, color='black', linewidth=.8)
    for y, (r, n) in enumerate(zip(result.r, result.n)):
        if r >= 0:
            ax.text(r + .02, y, f'{r:.2f} (n={n})', va='center', fontsize=8)
        else:
            ax.text(r - .02, y, f'{r:.2f} (n={n})', va='center', ha='right', fontsize=8)
    ax.set_xlim(-1, 1)
    ax.set_xlabel('Pearson correlation (r)')
    ax.set_title(title, loc='left', fontweight='bold', fontsize=11)
    ax.spines[['top', 'right']].set_visible(False)
    return fig


def render_analysis(bg, map_page):
    page_style(map_page, 'Analysis')
    frame = crime_comparable(bg)

    with st.container(border=True):
        st.markdown('''**Key findings**
- **Families with children:** Okemos has the highest share of households with children, and East Lansing has
  the lowest because many students live there. Areas with higher household income also tend to have more
  families with children. This does not mean income itself brings families: households with children often
  have two adults, and two working parents can make household income higher, so other factors may be at work.
- **Schools:** school scores are generally higher in Okemos, East Lansing and Haslett, while Lansing has lower
  scores that differ a lot between its schools. These are district averages, so they do not tell which school
  a child will actually be assigned to.
- **Rent:** rent is only weakly related to the other area statistics, so it is hard to guess rent from them.
  Okemos looks highest, but many of its rent values are missing, and the median rent does not separate
  apartment types or show current listing prices.
- **Crime:** Lansing generally has more recorded crime than East Lansing, and a few Lansing block groups have
  especially many records. These are counts of published records, not rates per person, so busy areas can
  look higher. Okemos and Haslett could not be analyzed because no police data are available there.''')

    st.header('1. What goes with higher rent and more families with children?')
    left, right = st.columns(2)
    with left:
        st.pyplot(correlation_chart(frame, RENT, 'Rent is only weakly related to other variables'))
    with right:
        st.pyplot(correlation_chart(frame, CHILDREN, 'Families with children: mostly higher-income areas'))
    st.caption('Blue = positive, orange = negative. Each correlation uses the block groups that have both values (n). '
               'Crime uses Lansing and East Lansing only.')
    st.markdown('''Median rent has only weak correlations (all |r| < 0.3), so rent cannot be guessed well from the
other area statistics. The share of households with children has a moderate positive correlation with household
income (r ≈ 0.46) and only weak correlations with the other variables. Correlation does not show cause.''')

    st.header('2. How do the four areas differ?')
    panels = [(CHILDREN, 'Households with children under 18', 'Households (%)', CITIES),
              (RENT, 'Median gross rent', 'Monthly rent ($)', CITIES),
              ('general_crime_count', 'Recorded crime (180 days) · Lansing & East Lansing only',
               'Records per block group', ['East Lansing', 'Lansing'])]
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout='constrained')
    axes = axes.flatten()
    for ax, (column, title, unit, order) in zip(axes[:3], panels):
        sns.boxplot(data=frame, x='area_name', y=column, order=order, hue='area_name',
                    palette=CITY_COLORS, legend=False, ax=ax)
        counts = [frame.loc[frame.area_name.eq(city), column].notna().sum() for city in order]
        ax.set_xticks(range(len(order)), [f'{city}\nn={n}' for city, n in zip(order, counts)])
        ax.set_xlabel('')
        ax.set_ylabel(unit)
        ax.set_title(title, loc='left', fontsize=11, fontweight='bold')
        ax.spines[['top', 'right']].set_visible(False)
    # Schools are compared as individual schools in each city's public school district.
    schools = pd.read_csv(DATA / 'input' / 'schools.csv')
    district_cities = {'East Lansing School District': 'East Lansing', 'Lansing Public School District': 'Lansing',
                       'Okemos Public Schools': 'Okemos', 'Haslett Public Schools': 'Haslett'}
    schools['city'] = schools.operating_district.map(district_cities)
    sns.boxplot(data=schools, x='city', y='school_index', order=CITIES, hue='city',
                palette=CITY_COLORS, legend=False, ax=axes[3])
    counts = [schools.loc[schools.city.eq(city), 'school_index'].notna().sum() for city in CITIES]
    axes[3].set_xticks(range(4), [f'{city}\nn={n} schools' for city, n in zip(CITIES, counts)])
    axes[3].set_xlabel('')
    axes[3].set_ylabel('2024–25 School Index (/100)')
    axes[3].set_title('School scores by public school district', loc='left', fontsize=11, fontweight='bold')
    axes[3].spines[['top', 'right']].set_visible(False)
    st.pyplot(fig)
    st.markdown('''Okemos has the highest share of households with children. Its rent box is based on few block
groups because many of its rent values are missing. Lansing has more recorded crime than East Lansing, with a few high-count block groups.
School scores are generally higher in Okemos, East Lansing and Haslett; Lansing has lower scores and more
variation across schools. The school panel compares individual schools, while the other panels compare block
groups. Haslett and Okemos have few block groups, so their boxes are less certain.''')

    st.subheader('Does the city still matter? (linear regression)')
    table, r2, cv = child_regression(bg)
    st.markdown("""Okemos has the most families with children and East Lansing the fewest. Is that because of the
city itself, or because of the area's income, education and distance to MSU? Three linear regressions predict the
share of households with children (%). Lansing is the baseline city, so a city coefficient is the difference from
Lansing. * means p < 0.05. 5-fold CV R² is measured on block groups the model did not see when it was fitted.""")
    st.dataframe(table, width='stretch')
    st.markdown(f"""With the city alone, Okemos is about 9 percentage points higher than Lansing and East Lansing about
7 points lower (R² = {r2['City only']:.2f}). With income, education, distance and school score, R² rises to
{r2['Area features']:.2f}: each extra $10,000 of household income goes with about 2 points more households with
children. When the city is added to these features, no city difference is significant any more and R² rises only
to {r2['Area features + city']:.2f}. In 5-fold cross-validation the area features still explain more than the city
alone ({cv['Area features']:.2f} vs {cv['City only']:.2f}), and adding the city does not improve the prediction
({cv['Area features + city']:.2f}). So the city differences in families are mostly explained by income, education
and distance, not by the city name. The school score is close to a city label (one value per district), so its own
effect cannot be separated well. This shows association, not cause.""")

    st.header('3. Neighborhood types (PCA + k-means)')
    scores, loadings, explained = run_clusters(bg)
    X = cluster_features(bg)
    blocks = bg.set_index('GEOID').loc[scores.GEOID]
    scores['area_name'] = blocks.area_name.values
    scores['type_name'] = [TYPE_NAMES[t] for t in scores.type]
    names = ', '.join(name[0].lower() + name[1:] for name in CLUSTER_FEATURES)
    st.markdown(f"""**Method.** k-means groups block groups into types using {len(CLUSTER_FEATURES)} standardized
variables: {names}. Rent is left out because it is missing in 54 block groups and is only weakly related to the
other variables. k-means and PCA need complete rows, so **{len(scores)}** of {len(bg)} block groups are used; the
others are gray on the map. PCA is used to show the types on one plot and to explain how they differ.""")

    curve = k_choice(X)
    left, right = st.columns([1, 1.35])
    with left:
        fig, axes = plt.subplots(1, 2, figsize=(5.2, 2.6), layout='constrained')
        for ax, column in zip(axes, ['inertia', 'silhouette']):
            ax.plot(curve.K, curve[column], 'o-', color='#23483e')
            ax.axvline(N_TYPES, color='#e8743b', linestyle='--', linewidth=1)
            ax.set_xlabel('K')
            ax.set_title(column.capitalize(), fontsize=10)
            ax.spines[['top', 'right']].set_visible(False)
        st.pyplot(fig)
    with right:
        st.markdown(f"""**Choosing K.** Inertia goes down smoothly, so there is no clear elbow. The silhouette score
is highest at **K = {N_TYPES}** ({curve.set_index('K').silhouette[N_TYPES]:.2f}), so three types are used.
A silhouette near 0.3 means the types are real but their borders are not sharp: some block groups sit between
two types.""")

    left, right = st.columns([1.25, 1])
    with left:
        fig, ax = plt.subplots(figsize=(6, 4.6), layout='constrained')
        for kind, color in enumerate(TYPE_COLORS):
            for city in CITIES:
                part = scores[scores.type.eq(kind) & scores.area_name.eq(city)]
                ax.scatter(part.PC1, part.PC2, color=color, marker=CITY_MARKERS[city],
                           s=70 if city == 'Haslett' else 42, edgecolor='white', linewidth=.5)
        ax.axhline(0, color='#cccccc', linewidth=.8, zorder=0)
        ax.axvline(0, color='#cccccc', linewidth=.8, zorder=0)
        ax.set_xlabel(f'PC1 ({explained.iloc[0]:.0%}): higher income and education →')
        ax.set_ylabel(f'PC2 ({explained.iloc[1]:.0%}): farther from MSU, more families →')
        ax.set_title('Three neighborhood types', loc='left', fontweight='bold', fontsize=11)
        type_handles = [plt.Line2D([], [], marker='o', linestyle='', color=color, label=name)
                        for color, name in zip(TYPE_COLORS, TYPE_NAMES)]
        city_handles = [plt.Line2D([], [], marker=CITY_MARKERS[city], linestyle='', color='#555555', label=city)
                        for city in CITIES]
        first = ax.legend(handles=type_handles, title='Color = type', fontsize=7.5, title_fontsize=8,
                          loc='upper left', frameon=False)
        ax.add_artist(first)
        ax.legend(handles=city_handles, title='Shape = city', fontsize=7.5, title_fontsize=8,
                  loc='lower right', frameon=False)
        ax.spines[['top', 'right']].set_visible(False)
        st.pyplot(fig)
    with right:
        fig, axes = plt.subplots(1, 2, figsize=(5, 4.6), sharey=True, layout='constrained')
        for ax, component in zip(axes, ['PC1', 'PC2']):
            values = loadings[component]
            colors = ['#448dc2' if value > 0 else '#e87533' for value in values]
            ax.barh(loadings.index, values, color=colors)
            ax.axvline(0, color='black', linewidth=.8)
            ax.set_xlim(-.8, .8)
            ax.set_title(component, fontsize=11)
            ax.spines[['top', 'right']].set_visible(False)
        axes[0].invert_yaxis()
        fig.suptitle('What each component measures', x=0.01, ha='left', fontweight='bold', fontsize=11)
        st.pyplot(fig)

    profile = blocks[list(CLUSTER_FEATURES.values())].apply(pd.to_numeric, errors='coerce').groupby(scores.type.values).mean()
    profile.columns = list(CLUSTER_FEATURES)
    profile.insert(0, 'Block groups', np.bincount(scores.type))
    profile.index = TYPE_NAMES
    st.markdown('**Average values of each type**')
    st.dataframe(profile.style.format({'Block groups': '{:.0f}', 'Household income': '${:,.0f}',
                                       'Distance to MSU': '{:.1f} km', 'District school average': '{:.1f}'},
                                      precision=1), width='stretch')
    cities = pd.crosstab(scores.type_name, scores.area_name).reindex(index=TYPE_NAMES, columns=CITIES, fill_value=0)
    st.markdown('**Number of block groups by city**')
    st.dataframe(cities, width='stretch')
    lansing_high = int(cities.loc[TYPE_NAMES[2], 'Lansing'])
    st.markdown(f"""**PC1** is high where household income, adult education and school scores are high and poverty
is low. **PC2** is high farther from MSU and where more households have children, and low near campus, where
education, poverty and district school scores are high. The three types are:
- **Student area:** near MSU, low household income, high poverty and very few families with children. Most are
  in East Lansing.
- **Moderate-income family area:** farther from MSU, more families with children, lower school scores. Almost all
  are in Lansing.
- **Higher-income family area:** high income and education, the most families with children and high school
  scores. Mostly Okemos, Haslett and East Lansing, but also {lansing_high} Lansing block groups.

The types follow city lines quite closely. Where a city falls almost entirely into one type (Lansing in the
moderate-income family type), the type describes that city's identity. Where a city is split (East Lansing into
student and higher-income family areas), the type shows that one city contains areas with different characters.
The few cross-city cases, such as Lansing block groups in the higher-income type, show areas that resemble
another city more than their own.
High poverty in the student type is likely because many students report low income, so here it does not
only mean low-income families.""")

    st.markdown(f"""**Limitation:** {len(bg) - len(scores)} block groups are missing a value and have no type, and a
silhouette near 0.3 means some block groups are close to the border between two types.""")

    st.header('4. Finding similar neighborhoods')
    names = ', '.join(name[0].lower() + name[1:] for name in SIMILAR_FEATURES)
    st.markdown(f'''
The types give the big picture, but one type can hold many block groups (85 in the moderate-income family type),
so they cannot point a family to specific block groups that resemble the one it likes. The similar-neighborhood search finds the
{N_SIMILAR} closest block groups for each block group.

**Method.** Each block group is described by {len(SIMILAR_FEATURES)} variables: {names}.
The variables are standardized (see Data & Prep), and the distance between two block groups is the Euclidean
distance between their z-scores. The {N_SIMILAR} closest block groups are shown as "similar" on the map.
If a value is missing (for example rent), the distance uses only the variables both block groups have
(`nan_euclidean_distances` in scikit-learn), so a missing value is not replaced by a guess.
''')

    similar = pd.read_csv(DATA / 'processed' / 'similar.csv', dtype={'GEOID': str, 'similar_GEOID': str})
    area = bg.set_index('GEOID').area_name
    same_city = (similar.GEOID.map(area) == similar.similar_GEOID.map(area)).mean()
    st.markdown(f'''**Check.** {similar.GEOID.nunique()} block groups have similar neighborhoods. City is **not** one of
the variables, yet {same_city:.0%} of the matches are in the same city, which suggests the variables capture real
differences between areas. The other {1 - same_city:.0%} are cross-city matches that a family might not have
considered.''')

    st.subheader('How good are the similar neighborhoods?')
    summary, external = evaluate_cached(bg)
    st.markdown('''There is no answer key for "similar", so the 5 recommended block groups are compared with two
simpler ways of choosing 5: **Nearest on map** (the 5 block groups next door) and **Random** (average of 20 random
draws). Numbers are mean errors in standard-deviation units; **lower is better**.
- **External hold-out variables (main):** how well the mean of the 5 matches the selected block group on 8 variables
  that the search never uses (renters, vacancy, poverty, other language, four age groups).
- **Hide one variable and predict it:** one search variable is hidden, the 5 are found with the other 7, and their
  mean predicts the hidden value. This tests the method, not the exact 8-variable result.
- **Compactness:** the gap on the 8 search variables themselves. The search wins this by design, so it only shows
  the size of the difference.''')
    st.dataframe(summary.style.format('{:.2f}').highlight_min(axis=1, color='#d8eee3'), width='stretch')
    with st.expander('External hold-out variables, one by one'):
        st.dataframe(external.style.format('{:.2f}').highlight_min(axis=1, color='#d8eee3'), width='stretch')
    st.markdown(f'''On variables it never used, the search is closest ({summary.iloc[0, 0]:.2f} vs
{summary.iloc[0, 1]:.2f} next door and {summary.iloc[0, 2]:.2f} random), so the recommended areas also tend to
have similar residents. The gain over next door is small. Next door is better for values tied to location, such as
the school district and distance to MSU (second row), so check those on the map.
**Failure case:** for the share of households speaking another language at home, next door does slightly better
({external.loc["Other language at home", "Nearest on map"]:.2f} vs
{external.loc["Other language at home", "Similar search"]:.2f}); check this value in the People tab.''')
