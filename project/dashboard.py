"""Two-column layout. Cached HTML and a fragment preserve the map view on clicks."""
from html import escape

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from housing import METRICS, PROFILE, RANK_COLORS, TYPE_COLORS, format_value, radar_svg, grade_description, PEOPLE
from prepare import CRIME_START, CRIME_END, SIMILAR_FEATURES, TYPE_NAMES, schools_in_study_area, scaled_features

FEATURE_UNITS = {'Monthly rent':'currency', 'Home value':'currency', 'Household income':'currency',
                 'Households with under 18':'percent', "Bachelor's+ (adults 25+)":'percent',
                 'District school average':'score', 'General crime':'count', 'Distance to MSU':'km'}

# Gap between two block groups on one variable, in standard deviations (z-score units).
CLOSE_GAP, NEAR_GAP = 0.25, 0.75


def gap_style(gap):
    """Color a comparison cell by how close the value is to the selected block group."""
    if pd.isna(gap):
        return 'background:#eceef0;color:#7a8088', 'not compared'
    if gap <= CLOSE_GAP:
        return 'background:#c9a6e4;color:#2c0f45;font-weight:700', 'very close'
    if gap <= NEAR_GAP:
        return 'background:#ecdff6;color:#2c0f45', 'close'
    return 'background:#ffffff;color:#3a3f44', 'different'


# Streamlit dialogs cannot be moved. This script (same-origin iframe) lets the user drag the
# dialog by its top bar and removes the dark backdrop so the map colors stay visible behind it.
DRAG_SCRIPT = '''<script>
const holder = window.frameElement && window.frameElement.closest('[data-testid="stElementContainer"]');
if (holder) holder.style.display = 'none';
const doc = window.parent.document;
const dialogs = doc.querySelectorAll('[role="dialog"]');
let box = (window.frameElement && window.frameElement.closest('[role="dialog"]')) || dialogs[dialogs.length - 1];
// role="dialog" can be an inner element. Move up to the whole white panel: the largest
// ancestor that does not cover the full screen. The full-screen ancestor is the dark backdrop.
const W = window.parent.innerWidth;
while (box && box.parentElement && box.parentElement !== doc.body &&
       box.parentElement.getBoundingClientRect().width < W * 0.97) {
  box = box.parentElement;
}
if (box && !box.dataset.draggable) {
  box.dataset.draggable = '1';
  const backdrop = box.parentElement;
  if (backdrop && backdrop !== doc.body) backdrop.style.background = 'rgba(0,0,0,0.08)';
  let x = 0, y = 0, sx = 0, sy = 0, drag = false;
  // Drag from anywhere on the popup except the close button.
  box.addEventListener('pointerdown', e => {
    if (e.button !== 0 || e.target.closest('button')) return;
    drag = true; sx = e.clientX - x; sy = e.clientY - y; e.preventDefault();
  }, true);
  doc.addEventListener('pointermove', e => {
    if (!drag) return;
    x = e.clientX - sx; y = e.clientY - sy;
    box.style.setProperty('transform', `translate(${x}px, ${y}px)`, 'important');
  }, true);
  doc.addEventListener('pointerup', () => { drag = false; }, true);
  box.style.cursor = 'move';
  box.style.userSelect = 'none';
}
</script>'''


@st.dialog('Similar neighborhoods', width='medium')
def similar_dialog(selected, reference, similar, scaled):
    """Show the selected block group and its 5 matches side by side, one row per variable."""
    components.html(DRAG_SCRIPT, height=0)
    matches = similar[similar.GEOID.eq(selected)].sort_values('rank')
    rows = reference.set_index(reference.GEOID.astype(str))
    ids = [selected] + matches.similar_GEOID.tolist()
    # Two header rows: the rank (#1-#5) and the area name with its block group ID, both in the rank color.
    rank_row, name_row = '<th rowspan="2"></th>', ''
    for rank, geoid in enumerate(ids):
        label = 'Selected' if rank == 0 else f'#{rank}'
        style = '' if rank == 0 else f' style="background:{RANK_COLORS[(rank - 1) % len(RANK_COLORS)]}"'
        rank_row += f'<th{style} class="sim-rank">{label}</th>'
        name_row += (f'<th{style}><div>{escape(str(rows.loc[geoid].area_names))}</div>'
                     f'<div class="sim-id">{escape(geoid)}</div></th>')
    head = f'{rank_row}</tr><tr>{name_row}'
    body = ''
    for name, col in SIMILAR_FEATURES.items():
        body += f'<tr><td class="sim-var">{escape(name)}</td>'
        base = scaled.loc[selected, col] if selected in scaled.index else float('nan')
        for rank, geoid in enumerate(ids):
            value = format_value(rows.loc[geoid].get(col), FEATURE_UNITS[name])
            if rank == 0:
                body += f'<td class="sim-selected">{escape(value)}</td>'
                continue
            other = scaled.loc[geoid, col] if geoid in scaled.index else float('nan')
            style, tip = gap_style(abs(base - other))
            body += f'<td style="{style}" title="{tip}">{escape(value)}</td>'
        body += '</tr>'
    close_counts = '<tr><td class="sim-var">Very close / close</td><td class="sim-selected">–</td>'
    for geoid in ids[1:]:
        gaps = (scaled.loc[selected] - scaled.loc[geoid]).abs()
        close_counts += (f'<td><b>{int((gaps <= CLOSE_GAP).sum())}</b> / '
                         f'{int(((gaps > CLOSE_GAP) & (gaps <= NEAR_GAP)).sum())}</td>')
    body += close_counts + '</tr>'
    st.markdown(f'<div class="sim-wrap"><table class="sim-table"><thead><tr>{head}</tr></thead>'
                f'<tbody>{body}</tbody></table></div>', unsafe_allow_html=True)
    st.markdown('<div class="sim-legend">'
        '<span style="background:#c9a6e4"></span>very close (within 0.25 SD) '
        '<span style="background:#ecdff6"></span>close (within 0.75 SD) '
        '<span style="background:#ffffff;border:1px solid #ccc"></span>different '
        '<span style="background:#eceef0"></span>not compared (missing)</div>', unsafe_allow_html=True)




def facts_html(items):
    html = ''
    for name, value in items:
        html += f'<div class="fact"><span>{escape(name)}</span><b>{escape(value)}</b></div>'
    return html


def rent_label(value):
    if value is None:
        return 'No limit'
    return f'${value:,}/mo'


def render_app(bg, schools, districts, similar, versions, get_html, map_component, school_table, pages):
    st.markdown('''<style>
    [data-testid="stHeader"], [data-testid="stSidebar"] {display:none;}
    .block-container {padding:.8rem 1.2rem .2rem;max-width:1800px;}
    [data-testid="stVerticalBlock"] {gap:.45rem;}
    [data-testid="stElementContainer"] {height:auto !important;flex-shrink:0 !important;}
    [data-testid="stHorizontalBlock"] {flex-wrap:nowrap !important;}
    [data-testid="stColumn"] {min-width:0 !important;}
    h1 {font-size:1.7rem !important;letter-spacing:-.5px;padding:0 0 .7rem !important;}
    h3 {font-size:1.2rem !important;padding:.1rem 0 !important;}
    p {margin:0 0 .25rem;line-height:1.4;}
    [data-testid="stCaptionContainer"] {font-size:12px;line-height:1.4;}
    [data-testid="stWidgetLabel"] p {font-size:14px;font-weight:650;}
    [data-baseweb="select"] > div {min-height:34px;}
    .st-key-main_controls [data-testid="stPopoverButton"] {padding:5px;min-height:36px;}
    .st-key-main_controls [data-testid="stPopoverButton"] p {white-space:nowrap;}
    .variable-label {font:600 14px Arial;white-space:nowrap;}
    .st-key-main_controls [data-testid="stWidgetLabel"] p {white-space:nowrap;}
    .st-key-title_row h1 {white-space:nowrap;}
    .st-key-filter_row {column-gap:32px !important;}
    .st-key-main_controls [data-testid="stElementContainer"]:has(> .stMarkdown .variable-label) {
      width:fit-content !important;flex:0 0 auto !important;height:40px !important;
      display:flex;align-items:center;}
    .st-key-main_controls .stMarkdown:has(.variable-label) {height:16px !important;}
    .st-key-main_controls [data-testid="stElementContainer"]:has([data-testid="stPageLink"]) {
      height:40px !important;display:flex;align-items:center;}
    .fact {display:flex;justify-content:space-between;font:14.7px Arial;line-height:1.45;
      padding:6px 0;border-bottom:1px solid #e0e3e5;gap:5px;}
    .fact b {white-space:nowrap;}
    .district {font:14.7px Arial;margin:8px 0;line-height:1.5;}
    .st-key-details {height:calc(100dvh - 32px) !important;max-height:calc(100dvh - 32px) !important;
      min-height:0 !important;flex:0 0 auto !important;overflow-y:auto;overflow-x:hidden;padding-right:5px;}
    .st-key-details [data-testid="stCaptionContainer"] {font-size:13.7px;}
    .neighborhood-heading h3 {padding:0 !important;margin:0;line-height:1.35;}
    .block-group-id {font:12.5px Arial;line-height:1.4;color:#6b7771;margin:10px 0 10px;}
    .guide {padding-top:6px;}
    .guide h3.guide-title {font-size:22px !important;margin:0 0 18px;padding:0 !important;}
    .guide p,.guide li {font-size:16.2px;line-height:1.7;}
    .guide p {margin:0 0 14px;}
    .guide ol {padding-left:22px;margin:0 0 14px;}
    .guide li {margin:0 0 10px;}
    .guide-note {color:#6b7771;font-size:15.2px !important;margin-top:6px !important;}
    .nb-type {font:15px Arial;color:#33413c;margin:0 0 14px;padding:6px 10px;border-left:4px solid;
              background:#f6f8f7;border-radius:4px;}
    .nb-type b {font-size:16px;}
    .layer-section {font:700 16.7px Arial;line-height:1.4;margin:16px 0 10px;}
    .layer-note {font:12px Arial;line-height:1.5;margin:0 0 10px 27px;color:#53635d;}
    .layer-note strong {color:#8b2929;}
    .st-key-details [data-testid="stExpander"] p {font-size:14.7px !important;line-height:1.6;}
    .st-key-details [data-testid="stTabs"] [role="tab"] p {font-size:15px;}
    .school-note {font:13.7px Arial;line-height:1.5;margin:0 0 16px;color:#53635d;}
    .school-facts {font:18.7px Arial;line-height:1.65;padding-left:18px;}
    .school-facts li {margin:9px 0;}
    [data-testid="stTabs"] [role="tablist"] {gap:12px;}
    .sim-wrap {overflow-x:auto;}
    .st-key-similar_row {margin-top:28px;}
    .sim-none {margin-top:12px;padding:10px 12px;border-radius:6px;background:#fff4e5;
               border-left:4px solid #e87533;font:15px Arial;color:#5a3a12;}
    .sim-none b {display:block;font-size:16px;margin-bottom:2px;}
    .sim-none span {font-size:12.5px;color:#7a5a32;}
    div[role="dialog"]:has(.sim-table) {width:fit-content !important;max-width:96vw !important;}
    .sim-table td {cursor:default;}
    .sim-table {border-collapse:collapse;width:auto;font:13.5px Arial;background:#ffffff;}
    .sim-table th, .sim-table td {border:1px solid #e0e3e5;padding:5px 7px;text-align:center;vertical-align:middle;}
    .sim-table td {padding-top:8px;padding-bottom:8px;}
    .sim-table th.sim-rank {border-bottom:1px solid #ffffff99;}
    .sim-table th {background:#f6f4f9;color:#111;font-weight:600;font-size:13px;}
    .sim-table td.sim-var {text-align:left;font-weight:600;background:#fafafa;white-space:nowrap;}
    .sim-table td.sim-selected {background:#ffffff;color:#111;font-weight:700;}
    .sim-rank {font-size:14px;font-weight:700;}
    .sim-id {font-size:11px;opacity:.75;font-weight:400;}
    .sim-legend {font:12px Arial;color:#53635d;margin-top:6px;}
    .sim-legend span {display:inline-block;width:12px;height:12px;margin:0 4px 0 10px;vertical-align:-2px;}
    @media(max-width:800px) {
      .block-container {padding:.5rem .6rem;}
      h1 {font-size:1.1rem !important;}
      h3 {font-size:1rem !important;}
      .variable-label {font-size:11px;}
      [data-testid="stWidgetLabel"] p {font-size:12px;}
      [data-baseweb="select"],button p {font-size:11px !important;}
      .fact {font-size:12.7px;flex-wrap:wrap;padding:5px 0;}
      .school-note {font:13.7px Arial;line-height:1.5;margin:0 0 16px;color:#53635d;}
    .school-facts {font-size:16.7px;}
      [data-testid="stColumn"]:has(.st-key-details) {min-width:170px !important;}
      .st-key-details [data-testid="stTabs"] [role="tablist"] {gap:6px;}
      .st-key-details [data-testid="stTabs"] [role="tab"] p {font-size:13.7px !important;}
      .st-key-details {height:calc(100dvh - 28px) !important;max-height:calc(100dvh - 28px) !important;}
    }
    </style>''',unsafe_allow_html=True)
    reference = bg
    map_schools = schools_in_study_area(schools)
    metrics = METRICS.copy()
    metrics['General crime'] = ('general_crime_count','count')
    metrics['Neighborhood type'] = ('neighborhood_type','type')
    scaled = scaled_features(reference)
    if 'selected_bg' not in st.session_state:
        st.session_state.selected_bg = None

    # Split the page into columns first so the details panel starts at the top.
    @st.fragment
    def workspace():
        main, details = st.columns([4.2,1.15],gap='small')
        with main:
            with st.container(key='main_controls'):
                with st.container(horizontal=True,vertical_alignment='center',gap='medium',key='title_row'):
                    st.title("Find your family's neighborhood near MSU",width='content')
                    for name, page in pages.items():
                        if st.button(name):
                            st.switch_page(page)
                # Keep filters in one row to leave more vertical space for the map.
                with st.container(horizontal=True,vertical_alignment='center',gap='medium',key='filter_row'):
                    with st.container(horizontal=True,vertical_alignment='center',gap='small',width=354):
                        st.markdown('<div class="variable-label">Select Variables :</div>',unsafe_allow_html=True,width=118)
                        label = st.selectbox('Select Variables',list(metrics),index=1,label_visibility='collapsed',width=225)
                    column,unit = metrics[label]
                    with st.container(horizontal=True,vertical_alignment='center',gap='small',width=295):
                        st.markdown('<div class="variable-label">Median rent limit :</div>',unsafe_allow_html=True,width=130)
                        budget = st.selectbox('Median rent limit',[None,800,1000,1200,1500,1800,2000,2500,3000],
                            format_func=rent_label,
                            label_visibility='collapsed',width=150)
                    with st.container(horizontal=True,vertical_alignment='center',gap='small',width=395):
                        st.markdown('<div class="variable-label">Neighborhood type :</div>',unsafe_allow_html=True,width=140)
                        type_choice = st.selectbox('Neighborhood type',[None,0,1,2],
                            format_func=lambda value: 'All types' if value is None else TYPE_NAMES[value],
                            label_visibility='collapsed',width=245,key='type_filter')
                    with st.popover('Layers & area'):
                        st.markdown('<div class="layer-section" style="margin-top:4px">Area</div>',unsafe_allow_html=True)
                        # Read the four study areas from the data. Preprocessing excludes Township block groups.
                        area_options = []
                        for names in reference.area_names:
                            for area in str(names).split(' / '):
                                if area not in area_options:
                                    area_options.append(area)
                        area_options.sort()
                        areas = st.multiselect('Area',area_options,default=area_options,
                            label_visibility='collapsed',key='map_areas')
                        st.markdown('<div class="layer-section">Layers</div>',unsafe_allow_html=True)
                        show_bg = st.checkbox('Census block groups',True)
                        with st.container(horizontal=True,vertical_alignment='center',gap='small'):
                            show_schools = st.checkbox('Public schools',True)
                            school_layers = st.multiselect('School marker levels',['Elementary','Middle','High'],
                                default=['Elementary','Middle','High'],label_visibility='collapsed',
                                key='school_marker_levels',
                                help='Choose the levels shown on the map. Combined schools appear if a selected level is offered.')
                        show_districts = st.checkbox('School district boundaries',False)
                        show_rings = st.checkbox('MSU & distance rings',True)
                        period = f'{pd.Timestamp(CRIME_START):%b %d} ~ {pd.Timestamp(CRIME_END):%b %d, %Y}'
                        show_crime = st.checkbox(f'Crime incident locations ({period})',value=column == 'general_crime_count')
                        st.markdown('<div class="layer-note">'
                            '<strong>Lansing and East Lansing only.<br>Okemos / Haslett police data unavailable.</strong></div>',
                            unsafe_allow_html=True)
                        show_gun = st.checkbox(f'GVA gun incident locations ({period})',False,
                            key='show_gun_locations')
                        st.markdown('<div class="layer-note">Approximate address-based locations.<br>'
                            'Not added to General crime; events may also appear in police records.</div>',unsafe_allow_html=True)
            mask = []
            for names in reference.area_names:
                selected_area = False
                for area in str(names).split(' / '):
                    if area in areas:
                        selected_area = True
                        break
                mask.append(selected_area)
            filtered = reference[mask].copy()
            if budget is not None:
                filtered = filtered[filtered[METRICS['Monthly rent'][0]].le(budget)]
            if type_choice is not None:
                # Show only the block groups of the chosen PCA + k-means type.
                filtered = filtered[filtered.neighborhood_type.eq(type_choice)]
            # School-level filters affect map markers only. The details tab lists the whole district.
            school_mask = []
            for levels in map_schools.levels:
                selected_level = False
                for level in levels:
                    if level in school_layers:
                        selected_level = True
                        break
                school_mask.append(selected_level)
            visible_schools = map_schools[school_mask]
            if st.session_state.selected_bg not in filtered.GEOID.tolist():
                st.session_state.selected_bg = None
            if filtered.empty:
                st.info('No matching block groups. Choose an area, increase the rent limit or choose another type.')
            # Reuse the cached HTML on block-group clicks to preserve the iframe and map view.
            crime_max = 1
            if reference[column].notna().any():
                crime_max = max(1, float(reference[column].max()))
            html = get_html(filtered,districts,visible_schools,column,show_bg,show_schools,show_districts,show_rings,
                show_crime,show_gun,crime_max,
                float(reference[column].mean()),float(reference[column].std(ddof=0)),unit,
                cache_key=(versions,tuple(filtered.GEOID),tuple(visible_schools.school_name)))
            # Similar block groups of the selected one get dashed outlines on the map.
            similar_ids = (similar[similar.GEOID.eq(st.session_state.selected_bg)]
                           .sort_values('rank').similar_GEOID.tolist())
            result = map_component(html=html,similar=similar_ids,key='housing_map',default=None)
            if result and result.get('geoid') in filtered.GEOID.values:
                if result['geoid'] != st.session_state.selected_bg:
                    # Run the map part again so the new similar outlines are sent to the map.
                    st.session_state.selected_bg = result['geoid']
                    st.rerun(scope='fragment')
        with details,st.container(key='details'):
            selected = st.session_state.selected_bg
            if selected is None:
                st.markdown('''<div class="guide">
                <h3 class="guide-title">How to use</h3>
                <p>For international students and researchers moving to MSU with children, to compare
                neighborhoods before choosing where to look for housing.</p>
                <ol>
                <li><b>Color the map</b> with <i>Select Variables</i> (rent, income, schools, crime,
                neighborhood type …). For most variables blue is the preferred side; gray means no data.</li>
                <li><b>Narrow it down</b> with the rent limit, the neighborhood type or <i>Layers &amp; area</i>.</li>
                <li><b>Click a block group</b> to see its profile, district schools and residents.</li>
                <li><b>Compare 5 similar neighborhoods</b> to find areas with similar rent, income, families,
                schools, crime and distance to MSU, including ones in other cities.</li>
                </ol>
                <p class="guide-note">One block group is a Census area of about 600–3,000 people. Values are
                estimates; see <i>Data &amp; Prep</i> and <i>Analysis</i> for sources, checks and limitations.</p>
                </div>''', unsafe_allow_html=True)
                return
            row = reference[reference.GEOID.eq(selected)].iloc[0]
            # area_names lists places in descending order of overlap with the whole block group.
            # Keep both lines in one HTML block so the ID follows the full height of the title.
            type_html = ''
            if pd.notna(row.get('neighborhood_type')):
                kind = int(row.neighborhood_type)
                type_html = (f'<div class="nb-type" style="border-color:{TYPE_COLORS[kind]}">Type: '
                             f'<b style="color:{TYPE_COLORS[kind]}">{TYPE_NAMES[kind]}</b></div>')
            st.markdown(f'<div class="neighborhood-heading"><h3>City : {escape(str(row.area_names))}</h3>'
                f'<div class="block-group-id">Block group {escape(str(row.GEOID))}</div>{type_html}</div>',
                unsafe_allow_html=True)
            profile_tab,schools_tab,people_tab = st.tabs(['Profile','Schools','People'])
            with profile_tab:
                st.image(radar_svg(row,7),width='stretch')
                profile_facts = []
                for name, (col, kind, lower_is_better) in PROFILE.items():
                    profile_facts.append((name, format_value(row.get(col), kind)))
                st.markdown(facts_html(profile_facts),unsafe_allow_html=True)
            with schools_tab:
                district_schools = school_table(row,schools)
                district_name = row.district_name if pd.notna(row.district_name) else 'Unknown district'
                st.markdown(f'<div class="school-note"><b>{escape(str(district_name))}</b> · '
                    f'{len(district_schools)} schools.<br>'
                    'All schools in the district containing the block-group center. '
                    'This list does not confirm which school a child would be assigned to.</div>',unsafe_allow_html=True)
                if district_schools.empty:
                    st.info('No district school information is available for this block group.')
                for _,school in district_schools.iterrows():
                    with st.expander(school.school_name):
                        if pd.notna(school.distance_km):
                            distance = f'{school.distance_km:.2f} km'
                        elif 'FTVirtual' in str(school.educational_settings):
                            distance = 'N/A (online school)'
                        else:
                            distance = 'N/A (location unavailable)'
                        items = [grade_description(school.grades),f'Distance: {distance}',
                                 f'District: {school.operating_district}']
                        for name,col in [('Overall','school_index'),('Proficiency','proficiency_index'),('Growth','growth_index'),('EL progress','el_progress_index')]:
                            value = school[col]
                            if pd.isna(value):
                                score = 'No data'
                            else:
                                score = f'{value:.1f}/100'
                            items.append(f'{name}: {score}')
                        school_html = '<ul class="school-facts">'
                        for value in items:
                            school_html += f'<li>{escape(value)}</li>'
                        school_html += '</ul>'
                        st.markdown(school_html,unsafe_allow_html=True)
            with people_tab:
                st.caption('ACS 2020–2024 estimates.')
                people_facts = []
                for name, col in PEOPLE.items():
                    people_facts.append((name, format_value(row.get(col), 'percent')))
                st.markdown(facts_html(people_facts),unsafe_allow_html=True)
            # The compare button sits below the tabs, where the panel has free space.
            if similar.GEOID.eq(selected).any():
                with st.container(horizontal=True,horizontal_alignment='center',key='similar_row'):
                    clicked = st.button('**Compare 5 similar neighborhoods**',type='primary',width='content',
                                        key='open_similar')
                if clicked:
                    similar_dialog(selected, reference, similar, scaled)
            else:
                have = int(scaled.loc[selected].notna().sum()) if selected in scaled.index else 0
                st.markdown('<div class="sim-none"><b>Similar neighborhoods not calculated</b>'
                            f'<span>Only {have} of {len(SIMILAR_FEATURES)} values available '
                            '(at least 6 needed)</span></div>', unsafe_allow_html=True)
    workspace()
