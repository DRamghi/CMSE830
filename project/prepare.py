"""Combine local extracts into one block-group dataset. Run: python prepare.py"""
from pathlib import Path
from time import perf_counter

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy import stats
from shapely.geometry import Point
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import KFold, cross_val_score
from sklearn.metrics.pairwise import nan_euclidean_distances
from sklearn.preprocessing import StandardScaler

from housing import MSU_LAT, MSU_LON, STUDY_RADIUS_KM, MIN_STUDY_SHARE, add_tiers, school_levels, METRICS, PROFILE, PEOPLE

BASE = Path(__file__).resolve().parent
DATA = BASE / 'data'
INPUT_FILES = ['census.csv', 'block_groups.geojson', 'schools.csv',
               'districts.geojson', 'crime.csv', 'crime_coverage.csv', 'gun_incidents.csv']
CRIME_START, CRIME_END = '2026-04-10', '2026-10-06'

# Variables used to find similar neighborhoods. These are the main variables of the analysis.
SIMILAR_FEATURES = {
    'Monthly rent': 'Med_Gross_Rent_ACS_20_24',
    'Home value': 'Med_House_Value_BG_ACS_20_24',
    'Household income': 'Med_HHD_Inc_BG_ACS_20_24',
    'Households with under 18': 'pct_HHD_PPL_Und_18_ACS_20_24',
    "Bachelor's+ (adults 25+)": 'pct_College_ACS_20_24',
    'District school average': 'district_overall_mean',
    'General crime': 'general_crime_count',
    'Distance to MSU': 'distance_msu_km',
}
MIN_FEATURES = 6      # A block group needs at least 6 of the 8 values to be compared.
N_SIMILAR = 5

# Variables for the neighborhood types (k-means; PCA is used only to plot them). Rent is excluded because it is missing in 54 block groups.
CLUSTER_FEATURES = {
    'Household income': 'Med_HHD_Inc_BG_ACS_20_24',
    "Bachelor's+ (adults 25+)": 'pct_College_ACS_20_24',
    'Households with under 18': 'pct_HHD_PPL_Und_18_ACS_20_24',
    'Poverty': 'pct_Prs_Blw_Pov_Lev_ACS_20_24',
    'Vacant housing': 'pct_Vacant_Units_ACS_20_24',
    'Distance to MSU': 'distance_msu_km',
    'District school average': 'district_overall_mean',
}
N_TYPES = 3
TYPE_NAMES = ['Student area', 'Moderate-income family area', 'Higher-income family area']


def study_boundary():
    """Use the same 10 km circle for distance limits and block-group area shares. Units are meters."""
    anchor = gpd.GeoSeries([Point(MSU_LON, MSU_LAT)], crs=4326).to_crs(26916).iloc[0]
    return anchor.buffer(STUDY_RADIUS_KM * 1000, quad_segs=128)


def schools_in_study_area(schools):
    """Limit school locations to the circle. District means use all schools in the input, including those outside it."""
    points = schools.to_crs(26916)
    return schools[points.geometry.notna() & points.geometry.intersects(study_boundary())].copy()


def clean_number(series):
    """Remove commas and currency symbols. Treat special negative Census values as missing."""
    text = series.astype('string').str.replace(r'[$,%]', '', regex=True).str.strip()
    values = pd.to_numeric(text, errors='coerce').astype(float)
    return values.where(values >= 0)


def read_schools(input_dir):
    """Read school scores and map locations from one table."""
    schools = pd.read_csv(input_dir / 'schools.csv', dtype={
        'school_id':str, 'operating_district_code':str})
    schools['operating_district_code'] = schools.operating_district_code.str.zfill(5)
    for col in ['school_index', 'proficiency_index', 'growth_index', 'el_progress_index']:
        schools[col] = pd.to_numeric(schools[col], errors='coerce')
    located = schools[['longitude','latitude']].notna().all(axis=1)
    geometry = gpd.points_from_xy(schools.longitude, schools.latitude)
    schools = gpd.GeoDataFrame(schools, geometry=geometry, crs=4326)
    schools.loc[~located, 'geometry'] = None
    schools['distance_eligible'] = schools.distance_eligible.astype('string').str.lower().eq('true').fillna(False)
    schools['levels'] = [school_levels(str(row.grades), row.school_name) for row in schools.itertuples()]
    # For schools such as grades 5-6 Intermediate, grade ranges may differ from the official school level.
    # Use the input override when it was checked against official district information.
    if 'level_override' in schools:
        for index in schools.index[schools.level_override.notna()]:
            schools.at[index,'levels'] = schools.at[index,'level_override'].split(' / ')
    return schools


def read_crime(input_dir, blocks):
    """Read located police records and match each point to its block group."""
    crime = pd.read_csv(input_dir / 'crime.csv', dtype={'record_id':str})
    # Remove exact duplicate records only. Do not guess matches between different agencies.
    crime = crime.drop_duplicates()
    crime['occurred_at'] = pd.to_datetime(crime.occurred_at, errors='coerce')
    end = pd.Timestamp(CRIME_END) + pd.Timedelta(days=1)
    crime = crime[crime.occurred_at.ge(CRIME_START) & crime.occurred_at.lt(end)]
    crime = crime.dropna(subset=['longitude','latitude'])
    points = gpd.GeoDataFrame(crime, geometry=gpd.points_from_xy(crime.longitude, crime.latitude), crs=4326)
    points = gpd.sjoin(points, blocks[['GEOID','geometry']], how='inner', predicate='intersects')
    # Count a record on a shared boundary in only one block group.
    points = points.sort_values('GEOID').drop_duplicates('record_id').drop(columns='index_right')
    points['x'], points['y'] = points.geometry.x, points.geometry.y
    return points


def read_gun_incidents(input_dir, blocks):
    """Read the saved GVA extract as map points, separate from general crime counts."""
    gun = pd.read_csv(input_dir / 'gun_incidents.csv', dtype={'incident_id':str})
    gun['occurred_at'] = pd.to_datetime(gun.occurred_at, errors='coerce')
    end = pd.Timestamp(CRIME_END) + pd.Timedelta(days=1)
    gun = gun[gun.occurred_at.ge(CRIME_START) & gun.occurred_at.lt(end)]
    # Keep the unlocated incident in the source CSV, but do not invent a map location.
    gun = gun.dropna(subset=['longitude','latitude']).drop_duplicates('incident_id')
    points = gpd.GeoDataFrame(gun,geometry=gpd.points_from_xy(gun.longitude,gun.latitude),crs=4326)
    points = gpd.sjoin(points,blocks[['GEOID','geometry']],how='inner',predicate='intersects')
    return points.sort_values('GEOID').drop_duplicates('incident_id').drop(columns='index_right')


def prepare_data(data_dir=DATA):
    """Calculate from local input files without live downloads or extra intermediate files."""
    input_dir, output_dir = data_dir / 'input', data_dir / 'processed'
    output_dir.mkdir(exist_ok=True)
    blocks = gpd.read_file(input_dir / 'block_groups.geojson').to_crs(4326)
    blocks['GEOID'] = blocks.GEOID.astype(str)
    blocks = blocks[~blocks.area_names.str.contains('township',case=False,na=False)].copy()
    census = pd.read_csv(input_dir / 'census.csv', dtype={'GEOID':str})
    for col in census:
        if 'ACS_' in col or 'ACSMOE_' in col or col == 'rent_moe':
            census[col] = clean_number(census[col])
    # Join Census statistics and boundaries by GEOID. Each block group must have one row.
    blocks = blocks.merge(census, on='GEOID', how='left', validate='one_to_one')
    # Keep block groups with at least 70% of their whole area inside the 10 km circle.
    # Use whole block groups for boundaries, statistics and centers. Do not clip at the circle.
    projected = blocks.to_crs(26916)
    share = projected.intersection(study_boundary()).area / projected.area
    blocks = blocks[share.ge(MIN_STUDY_SHARE)].copy()
    blocks['within_10km_pct'] = share.loc[blocks.index] * 100

    # Calculate in a meter-based coordinate system, then convert to km. Do not use degree differences as distances.
    projected = blocks.to_crs(26916)
    centers = gpd.GeoDataFrame({'GEOID':blocks.GEOID}, geometry=projected.geometry.centroid, crs=26916)
    anchor = gpd.GeoSeries([Point(MSU_LON, MSU_LAT)], crs=4326).to_crs(26916).iloc[0]
    blocks['distance_msu_km'] = centers.geometry.distance(anchor).to_numpy() / 1000
    coordinates = centers.to_crs(4326)
    blocks['centroid_lon'], blocks['centroid_lat'] = coordinates.geometry.x.to_numpy(), coordinates.geometry.y.to_numpy()

    schools = read_schools(input_dir)
    districts = gpd.read_file(input_dir / 'districts.geojson').to_crs(26916)
    districts['district_id'] = districts.district_id.astype(str).str.zfill(5)
    districts['DCODE'] = districts.DCODE.astype(str).str.zfill(5)
    # Use the district containing the block-group center as its representative district.
    # This district is a comparison reference, not a verified school assignment for each home.
    assigned = gpd.sjoin(centers, districts, how='left', predicate='within').drop_duplicates('GEOID').set_index('GEOID')
    blocks['district_id'] = blocks.GEOID.map(assigned.district_id)
    blocks['district_name'] = blocks.GEOID.map(assigned.district_name)
    blocks['district_code'] = blocks.GEOID.map(assigned.DCODE)
    school_means = schools.groupby('operating_district_code').school_index.mean()
    blocks['district_overall_mean'] = blocks.district_code.map(school_means)

    candidates = schools_in_study_area(schools)
    candidates = candidates[candidates.distance_eligible].to_crs(26916)
    nearest = gpd.sjoin_nearest(centers, candidates[['school_name','geometry']], distance_col='distance_m')
    nearest = nearest.drop_duplicates('GEOID').set_index('GEOID')
    blocks['nearest_school_km'] = blocks.GEOID.map(nearest.distance_m) / 1000
    blocks['nearest_school_name'] = blocks.GEOID.map(nearest.school_name)

    crime = read_crime(input_dir, blocks)
    coverage = pd.read_csv(input_dir / 'crime_coverage.csv', dtype={'GEOID':str}).set_index('GEOID')
    blocks['crime_coverage'] = blocks.GEOID.map(coverage.crime_coverage).fillna('Unavailable')
    counts = blocks.GEOID.map(crime.groupby('GEOID').record_id.nunique()).fillna(0)
    # An empty list in an uncovered area is not evidence of zero crime. Preserve coverage status.
    blocks['general_crime_count'] = counts.where(blocks.crime_coverage.ne('Unavailable'))
    blocks = add_tiers(blocks).sort_values(['distance_msu_km','GEOID']).reset_index(drop=True)
    blocks.to_file(output_dir / 'neighborhoods.geojson', driver='GeoJSON')
    return blocks


def analysis_columns():
    """Use numeric map, profile and population columns without duplicates."""
    columns = [col for col,_ in METRICS.values()]
    columns += [col for col,_,_ in PROFILE.values()]
    columns += list(PEOPLE.values())
    unique_columns = []
    for column in columns:
        if column not in unique_columns:
            unique_columns.append(column)
    return unique_columns


def run_analysis(data_dir=DATA):
    blocks = gpd.read_file(data_dir / 'processed/neighborhoods.geojson')
    columns = analysis_columns()
    # Save counts, medians and quartiles as well as means to describe the distributions.
    # Count means block groups with a value for this variable, not all block groups.
    rows = []
    for city, group in blocks.groupby('area_name'):
        for column in columns:
            values = pd.to_numeric(group[column], errors='coerce')
            rows.append({'city':city, 'variable':column, 'count':values.count(),
                'mean':values.mean(), 'median':values.median(),
                'q25':values.quantile(.25), 'q75':values.quantile(.75)})
    summary = pd.DataFrame(rows)
    # Keep missing values. Correlations use rows with values in both columns.
    numeric = blocks[columns].copy()
    for column in columns:
        numeric[column] = pd.to_numeric(numeric[column], errors='coerce')
    correlations = numeric.corr()
    similar = find_similar(blocks)
    output = data_dir / 'processed'
    output.mkdir(exist_ok=True)
    summary.to_csv(output / 'summary.csv', index=False)
    correlations.to_csv(output / 'correlations.csv', index_label='variable')
    similar.to_csv(output / 'similar.csv', index=False)
    return summary, correlations


def scaled_features(blocks):
    """Standardize the similarity variables so dollars, percents and km have the same weight."""
    columns = list(SIMILAR_FEATURES.values())
    values = blocks[columns].apply(pd.to_numeric, errors='coerce').astype(float)
    # Crime counts are strongly right-skewed (a few block groups have over 100 records).
    # log(1 + count) keeps those few areas from dominating the distance.
    values['general_crime_count'] = np.log1p(values['general_crime_count'])
    # StandardScaler ignores missing values when it calculates the mean and SD, and keeps them missing.
    scaled = StandardScaler().fit_transform(values)
    return pd.DataFrame(scaled, index=blocks.GEOID.astype(str), columns=columns)


def find_similar(blocks):
    """For each block group, list the 5 closest block groups in the standardized variable space."""
    scaled = scaled_features(blocks)
    enough = scaled.notna().sum(axis=1) >= MIN_FEATURES
    scaled = scaled[enough]
    # nan_euclidean_distances uses only the variables both block groups have.
    # A missing rent (for example, in an area with very few renters) is not imputed.
    distances = nan_euclidean_distances(scaled.values)
    geoids = scaled.index.tolist()
    rows = []
    for i, geoid in enumerate(geoids):
        order = np.argsort(distances[i])
        rank = 0
        for j in order:
            if j == i or np.isnan(distances[i, j]):
                continue
            rank += 1
            rows.append({'GEOID': geoid, 'rank': rank, 'similar_GEOID': geoids[j],
                         'distance': round(float(distances[i, j]), 3)})
            if rank == N_SIMILAR:
                break
    return pd.DataFrame(rows, columns=['GEOID', 'rank', 'similar_GEOID', 'distance'])


HOLDOUT = {
    'Renter households': 'pct_Renter_Occp_HU_ACS_20_24',
    'Vacant housing': 'pct_Vacant_Units_ACS_20_24',
    'Poverty': 'pct_Prs_Blw_Pov_Lev_ACS_20_24',
    'Other language at home': 'pct_Othr_Lang_ACS_20_24',
    'Aged 18–24': 'pct_Pop_18_24_ACS_20_24',
    'Aged 25–44': 'pct_Pop_25_44_ACS_20_24',
    'Aged 45–64': 'pct_Pop_45_64_ACS_20_24',
    'Aged 65+': 'pct_Pop_65plus_ACS_20_24',
}


def closest_rows(dist):
    """Row numbers of the 5 smallest distances in each row, leaving out the row itself."""
    dist = np.where(np.isnan(dist), np.inf, dist)
    np.fill_diagonal(dist, np.inf)
    return np.argsort(dist, axis=1)[:, :N_SIMILAR]


def mean_error(y, neighbors):
    """Mean absolute error when the mean of the 5 neighbors predicts the value. Missing values are skipped."""
    errors = []
    for i, rows in enumerate(neighbors):
        known = y[rows][~np.isnan(y[rows])]
        if not np.isnan(y[i]) and len(known) > 0:
            errors.append(abs(known.mean() - y[i]))
    return np.mean(errors)


def mean_gap(y, neighbors):
    """Mean absolute gap between a block group and each of its 5 neighbors. Missing values are skipped."""
    gaps = []
    for i, rows in enumerate(neighbors):
        known = y[rows][~np.isnan(y[rows])]
        if not np.isnan(y[i]) and len(known) > 0:
            gaps.append(np.abs(known - y[i]).mean())
    return np.mean(gaps)


def evaluate_similar(blocks):
    """The three checks of the similar search against two baselines (nearest on map, random), in SD units."""
    scaled = scaled_features(blocks)
    scaled = scaled[scaled.notna().sum(axis=1) >= MIN_FEATURES]
    n = len(scaled)
    knn = closest_rows(nan_euclidean_distances(scaled.values))
    centers = blocks.set_index(blocks.GEOID.astype(str)).loc[scaled.index].to_crs(26916).geometry.centroid
    xy = np.column_stack([centers.x, centers.y])
    near = closest_rows(np.sqrt(((xy[:, None, :] - xy[None, :, :]) ** 2).sum(axis=2)))
    rng = np.random.default_rng(830)
    draws = [np.array([rng.choice(np.delete(np.arange(n), i), N_SIMILAR, replace=False) for i in range(n)])
             for _ in range(20)]

    def compare(score, values, own):
        return {'Similar search': score(values, own), 'Nearest on map': score(values, near),
                'Random': np.mean([score(values, d) for d in draws])}

    raw = blocks.set_index(blocks.GEOID.astype(str)).loc[scaled.index, list(HOLDOUT.values())]
    holdout = StandardScaler().fit_transform(raw.apply(pd.to_numeric, errors='coerce'))
    external = pd.DataFrame({name: compare(mean_error, holdout[:, j], knn) for j, name in enumerate(HOLDOUT)}).T
    hidden = pd.DataFrame({name: compare(mean_error, scaled[col].values,
                                         closest_rows(nan_euclidean_distances(scaled.drop(columns=col).values)))
                           for name, col in zip(SIMILAR_FEATURES, scaled.columns)}).T
    compact = pd.DataFrame({name: compare(mean_gap, scaled[col].values, knn)
                            for name, col in zip(SIMILAR_FEATURES, scaled.columns)}).T
    summary = pd.DataFrame({'External hold-out variables (main)': external.mean(),
                            'Hide one variable and predict it': hidden.mean(),
                            'Compactness on the 8 search variables': compact.mean()}).T
    return summary, external


def cluster_features(blocks):
    """Standardized cluster variables. PCA and k-means need complete rows, so only those are kept."""
    columns = list(CLUSTER_FEATURES.values())
    values = blocks[columns].apply(pd.to_numeric, errors='coerce')
    values.index = blocks.GEOID.astype(str)
    values = values.dropna()
    scaled = StandardScaler().fit_transform(values)
    return pd.DataFrame(scaled, index=values.index, columns=list(CLUSTER_FEATURES))


REGRESSION_FEATURES = {
    'Household income ($10k)': 'Med_HHD_Inc_BG_ACS_20_24',
    "Bachelor's+ (%)": 'pct_College_ACS_20_24',
    'Distance to MSU (km)': 'distance_msu_km',
    'District school average': 'district_overall_mean',
}


def linear_fit(y, X):
    """Ordinary least squares with an intercept. Returns coefficients, p-values and R²."""
    design = np.column_stack([np.ones(len(X)), X.values])
    beta = np.linalg.lstsq(design, y, rcond=None)[0]
    residual = y - design @ beta
    dof = len(y) - design.shape[1]
    se = np.sqrt(np.diag(residual @ residual / dof * np.linalg.inv(design.T @ design)))
    p = 2 * stats.t.sf(np.abs(beta / se), dof)
    r2 = 1 - residual @ residual / ((y - y.mean()) @ (y - y.mean()))
    return pd.DataFrame({'coef': beta, 'p': p}, index=['Intercept'] + list(X.columns)), r2


def child_regression(blocks):
    """Share of households with children: city only, area features only, and both (Lansing is the baseline city)."""
    columns = ['pct_HHD_PPL_Und_18_ACS_20_24'] + list(REGRESSION_FEATURES.values())
    data = blocks[columns].apply(pd.to_numeric, errors='coerce')
    data['area_name'] = blocks.area_name.values
    data = data.dropna()
    y = data['pct_HHD_PPL_Und_18_ACS_20_24'].values
    features = data[list(REGRESSION_FEATURES.values())].copy()
    features.columns = list(REGRESSION_FEATURES)
    features['Household income ($10k)'] = features['Household income ($10k)'] / 10000
    cities = pd.get_dummies(data.area_name, dtype=float).drop(columns='Lansing')
    cities = cities[[city for city in ['East Lansing', 'Okemos', 'Haslett'] if city in cities]]
    cities.columns = [f'City: {city}' for city in cities.columns]
    models = {'City only': cities, 'Area features': features,
              'Area features + city': pd.concat([features, cities], axis=1)}
    table = pd.DataFrame(index=['Intercept'] + list(features.columns) + list(cities.columns))
    r2 = {}
    for name, X in models.items():
        result, r2[name] = linear_fit(y, X)
        table[name] = ''
        table.loc[result.index, name] = [f"{c:.2f}{' *' if p < .05 else ''}" for c, p in zip(result.coef, result.p)]
    table.loc['R²'] = [f'{r2[name]:.2f}' for name in models]
    # 5-fold cross-validation: R² on block groups the model did not see when it was fitted.
    folds = KFold(n_splits=5, shuffle=True, random_state=830)
    cv = {name: cross_val_score(LinearRegression(), X.values, y, cv=folds, scoring='r2').mean()
          for name, X in models.items()}
    table.loc['5-fold CV R²'] = [f'{cv[name]:.2f}' for name in models]
    table.loc['Block groups'] = [str(len(y))] * len(models)
    return table, r2, cv


def run_clusters(blocks, k=N_TYPES):
    """PCA for the view and k-means for the neighborhood types, on the same standardized variables."""
    scaled = cluster_features(blocks)
    pca = PCA()
    pcs = pca.fit_transform(scaled)
    labels = KMeans(n_clusters=k, n_init=20, random_state=42).fit_predict(scaled)
    # Number the types from the lowest to the highest mean household income, so the names stay fixed.
    income = pd.Series(scaled['Household income'].values).groupby(labels).mean().sort_values()
    order = {old: new for new, old in enumerate(income.index)}
    scores = pd.DataFrame({'GEOID': scaled.index, 'PC1': pcs[:, 0], 'PC2': pcs[:, 1],
                           'type': [order[label] for label in labels]})
    loadings = pd.DataFrame(pca.components_[:2].T, index=list(CLUSTER_FEATURES), columns=['PC1', 'PC2'])
    explained = pd.Series(pca.explained_variance_ratio_,
                          index=[f'PC{i + 1}' for i in range(len(pca.explained_variance_ratio_))])
    return scores, loadings, explained


def needs_update(outputs, inputs):
    """Rebuild if outputs are missing or inputs and calculation code are newer."""
    output_times = []
    for path in outputs:
        if not path.exists():
            return True
        output_times.append(path.stat().st_mtime_ns)
    input_times = []
    for path in inputs:
        input_times.append(path.stat().st_mtime_ns)
    return max(input_times) > min(output_times)


def ensure_data(progress=None, data_dir=DATA):
    """Share this pipeline between the app and notebook. The callback reports progress."""
    inputs = []
    missing = []
    for name in INPUT_FILES:
        path = data_dir / 'input' / name
        inputs.append(path)
        if not path.exists():
            missing.append(name)
    if missing:
        raise FileNotFoundError('Missing input files: ' + ', '.join(missing))
    processed = data_dir / 'processed' / 'neighborhoods.geojson'
    reports = [data_dir / 'processed' / name for name in ['summary.csv','correlations.csv','similar.csv']]
    # Use file modification times for the two pipeline stages.
    stages = [
        ('Preprocessing', [processed], inputs + [BASE/'prepare.py', BASE/'housing.py']),
        ('Analysis', reports, [processed, BASE/'prepare.py', BASE/'housing.py']),
    ]
    result = {}
    for name, outputs, sources in stages:
        needed = needs_update(outputs, sources)
        start = perf_counter()
        if progress:
            if needed:
                progress(name, 'running', 0)
            else:
                progress(name, 'cached', 0)
        if needed:
            if name == 'Preprocessing':
                prepare_data(data_dir)
            else:
                run_analysis(data_dir)
        seconds = perf_counter() - start
        result[name] = {'ran':needed, 'seconds':seconds}
        if progress and needed:
            progress(name, 'complete', seconds)
    return result


def print_progress(stage, state, seconds):
    """Print the pipeline status when running this file or the notebook."""
    print(f'{stage}: {state} ({seconds:.2f}s)')


if __name__ == '__main__':
    print(ensure_data(print_progress))
