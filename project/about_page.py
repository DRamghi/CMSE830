"""A short page about the study area, data sources and missing values."""
import streamlit as st

from prepare import CRIME_START, CRIME_END


def render_about(bg, map_page):
    st.markdown('''<style>
    [data-testid="stHeader"], [data-testid="stSidebar"] {display:none;}
    .block-container {max-width:1050px;padding:1rem 1.5rem;}
    h1 {font-size:1.8rem !important;}
    .about-section {border:1px solid #dce4e1;border-radius:10px;padding:14px 18px;margin:12px 0;}
    .about-section h3 {font-size:18px;color:#23483e;margin:0 0 8px;padding:0;}
    .about-section p,.about-section li {font-size:14px;line-height:1.6;}
    .about-section p {margin:5px 0;}
    .about-section ul {margin:0;padding-left:20px;}
    </style>''', unsafe_allow_html=True)
    st.page_link(map_page, label='← Back to map')
    st.title('About this page')
    st.markdown(f'''<section class="about-section"><h3>Study area · {len(bg)} block groups</h3>
    <p>Lansing · East Lansing · Okemos · Haslett</p>
    <p>At least 70% of each block group's area is within 10 km of MSU Main Library.
    Whole boundaries are shown. Township-labeled block groups are excluded.</p></section>
    <section class="about-section"><h3>What is new since the midterm</h3><ul>
    <li><b>Similar neighborhoods:</b> the 5 block groups with the closest values on 8 standardized variables,
    compared in a popup and on the map.</li>
    <li><b>Evaluation</b> of the similar search against the 5 nearest block groups on the map and 5 random ones, and a check
    of how missing crime data affect it.</li>
    <li><b>Neighborhood types</b> from k-means (shown on a PCA plot), used as a map layer and filter.</li>
    <li><b>Linear regression</b> on whether the city still matters for families with children, with 5-fold
    cross-validation.</li>
    </ul></section>
    <section class="about-section"><h3>Data sources</h3><ul>
    <li><a href="https://www.census.gov/data/developers/data-sets/planning-database.html">2026 Census Planning Database</a>:
    ACS 2020–2024 housing, income, adult education and population estimates.</li>
    <li><a href="https://api.census.gov/data/2024/acs/acs5/groups/B25064.html">2024 ACS 5-Year, B25064</a>: median gross rent.</li>
    <li><a href="https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html">2025 TIGER/Line</a>:
    Census block groups and place boundaries.</li>
    <li><a href="https://gisagocss.state.mi.us/arcgis/rest/services/CSS/Schools_Districts/MapServer">Michigan school GIS</a> and
    <a href="https://gisagocss.state.mi.us/arcgis/rest/services/OpenData/michigan_geographic_framework/MapServer/10">district GIS</a>:
    public school locations and district boundaries.</li>
    <li><a href="https://www.michigan.gov/mde/services/school-performance-supports/accountability/school-index">2024–25 MDE School Index</a>:
    school scores. The district value is the mean available OverallIndex of its schools.
    The Schools tab lists the same district schools, ordered by distance.</li>
    <li><a href="https://www.lansingmi.gov/crime-mapping">Lansing Police</a> and
    <a href="https://www.cityofeastlansing.com/358/Crime-Mapping">East Lansing Police / CrimeMapping.com</a>:
    police records, {CRIME_START} to {CRIME_END}. No separate Okemos / Haslett police feed is available.</li>
    <li><a href="https://www.gunviolencearchive.org/">Gun Violence Archive</a>:
    gun incidents for the same period, saved October 7, 2026. Approximate address-based locations;
    not added to police counts. Events may appear in both sources.</li>
    </ul></section>
    <section class="about-section"><h3>Missing values</h3>
    <p>Gray map areas and N/A mean data are unavailable. Source tables and analysis keep these values blank.</p>
    <p>On the radar chart, the shape connects only axes with data. Missing axes are skipped and labeled N/A
    in orange-brown.</p>
    <p>Rent is missing mostly in areas with very few rental homes. It is not filled with a predicted value;
    see Data &amp; Prep.</p>
    <p>For crime, zero means no published records in an area with data coverage.
    Missing coverage is not treated as zero crime.</p></section>
    <section class="about-section"><h3>AI use disclosure</h3>
    <p><b>Tools and use.</b> I used ChatGPT 6.1 Sol and Claude to help find and combine datasets, write Python
    and Streamlit code, and check my analysis.</p>
    <p><b>Example prompts.</b></p><ul>
    <li>"How can I combine Census block-group statistics, block-group boundaries and school district information,
    and show them together on one map?"</li>
    <li>"Okemos and Haslett have no police data. Does this missing crime value distort the similar-neighborhood
    results? Should I drop crime or fill it with a township average?"</li>
    <li>"To test my KNN, I hide one variable, find the 5 nearest neighborhoods, and predict the hidden value from
    them. This can show that the method works. But does it really show that the 5 neighborhoods the app picks are
    similar?"</li>
    </ul>
    <p><b>How I checked the outputs.</b> I ran every notebook and the app, and compared numbers with the source
    tables. One example: the first evaluation hid one variable and searched with the other 7, so it did not test
    the 8-variable result the app actually shows. I pointed this out and changed the main evaluation to use
    8 variables that are not used in the search (renters, vacancy, poverty, other language, age groups).
    I also tested crime by running the search with and without it before deciding to keep it.</p>
    <p><b>My own work.</b> I chose the users, the questions, the study area and the data sources, and decided
    how to handle missing rent and crime, which variables to use for similar neighborhoods and how to evaluate
    them. I also designed the app from the user's point of view. Beyond checking the numbers statistically,
    I interpreted the results using the local context of the MSU area so they reflect real housing conditions.
    I reviewed and edited all interpretations, and I am responsible for all submitted work.</p></section>''', unsafe_allow_html=True)
