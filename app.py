import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from database import get_shot_coordinates as _get_shot_coordinates
from gold_data import CLUSTER_FEATURES, list_seasons, load_season
from ml_engine import run_clustering_pipeline, get_player_profile
from ai_analyst import generate_scouting_report

# Page Config
st.set_page_config(page_title="NBA Scout Pro", layout="wide", initial_sidebar_state="expanded")

# --- DATA LOADING (Neon gold schema, published by `python -m pipeline run`) ---
@st.cache_data(ttl=3600)
def get_seasons():
    return list_seasons()

@st.cache_data(ttl=3600)
def load_data(season):
    # Gold already excludes small samples (is_qualified) and computes per-100 rates and percentiles.
    df, pct_df = load_season(season)
    cluster_df = run_clustering_pipeline(df, features=CLUSTER_FEATURES)
    return df, pct_df, cluster_df

@st.cache_data
def get_shot_coordinates(player_id, season):
    return _get_shot_coordinates(player_id, season=season)

# --- SIDEBAR ---
st.sidebar.title("🏀 NBA Scout Pro")
st.sidebar.markdown("End-to-end Player Analytics & Comparison")

try:
    seasons = get_seasons()
    if not seasons:
        st.error("No gold data found. Run `python -m pipeline run` to build and publish it.")
        st.stop()
    season = st.sidebar.selectbox("Season", seasons)
    stats_df, pct_df, cluster_df = load_data(season)
except Exception as e:
    st.error(f"Failed to load gold data from Neon ({type(e).__name__}). Check NEON_DATABASE_URL and run the pipeline.")
    st.stop()

all_players = sorted(stats_df['player_name'].unique())
player_a_name = st.sidebar.selectbox("Select Player A", all_players, index=all_players.index("LeBron James") if "LeBron James" in all_players else 0)
player_b_name = st.sidebar.selectbox("Select Player B", all_players, index=all_players.index("Stephen Curry") if "Stephen Curry" in all_players else 1)

per_36 = st.sidebar.toggle("Normalize Stats (Per 36 Minutes)", value=False)

# --- PROCESSING ---
p_a_profile = get_player_profile(player_a_name, stats_df, cluster_df, pct_df)
p_b_profile = get_player_profile(player_b_name, stats_df, cluster_df, pct_df)

# --- DASHBOARD UI ---
p_a_image = stats_df[stats_df['player_name'] == player_a_name]['image_url'].iloc[0] if 'image_url' in stats_df.columns else None
p_b_image = stats_df[stats_df['player_name'] == player_b_name]['image_url'].iloc[0] if 'image_url' in stats_df.columns else None

head_col1, head_col2, head_col3 = st.columns([1, 2, 1])
with head_col1:
    if p_a_image:
        st.image(p_a_image, width=150)
with head_col2:
    st.markdown(f"<h1 style='text-align: center;'>{player_a_name} <br>vs<br> {player_b_name}</h1>", unsafe_allow_html=True)
with head_col3:
    if p_b_image:
        st.image(p_b_image, width=150)

col1, col2 = st.columns([1, 1])

# 1. Spider Chart (Percentiles)
with col1:
    st.subheader("Percentile Comparison")
    metrics = ['Scoring Volume', 'TS%', 'AST%', 'USG%', 'OREB%', 'DREB%', 'STL/100', 'BLK/100']

    fig_spider = go.Figure()
    fig_spider.add_trace(go.Scatterpolar(
        r=[p_a_profile['percentiles'][m] for m in metrics],
        theta=metrics, fill='toself', name=player_a_name, line_color='#38bdf8'
    ))
    fig_spider.add_trace(go.Scatterpolar(
        r=[p_b_profile['percentiles'][m] for m in metrics],
        theta=metrics, fill='toself', name=player_b_name, line_color='#f472b6'
    ))
    fig_spider.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        template="plotly_dark", height=450
    )
    st.plotly_chart(fig_spider, use_container_width=True)

# 2. Comparative Bar Chart
with col2:
    st.subheader("Base Metric Comparison (Per 36)" if per_36 else "Base Metric Comparison (Per Game)")
    base_metrics = ['pts', 'reb', 'ast', 'stl', 'blk']

    def get_stats(profile, metrics, per_36):
        vals = [profile['base_stats'][m] for m in metrics]
        if per_36:
            minutes = profile['base_stats']['min']
            factor = 36 / minutes if minutes else 0
            vals = [v * factor for v in vals]
        return vals

    comparison_data = pd.DataFrame({
        'Metric': [m.upper() for m in base_metrics] * 2,
        'Value': get_stats(p_a_profile, base_metrics, per_36) + get_stats(p_b_profile, base_metrics, per_36),
        'Player': [player_a_name] * len(base_metrics) + [player_b_name] * len(base_metrics)
    })

    fig_bar = px.bar(comparison_data, x='Metric', y='Value', color='Player', barmode='group',
                     color_discrete_map={player_a_name: '#38bdf8', player_b_name: '#f472b6'},
                     template="plotly_dark", height=450)
    st.plotly_chart(fig_bar, use_container_width=True)

# 3. Shot Heatmaps
st.divider()
st.subheader("Shooting Density Maps")
h_col1, h_col2 = st.columns(2)

def draw_court(fig):
    # Basic NBA Court Shapes
    fig.add_shape(type="rect", x0=-250, y0=-47.5, x1=250, y1=422.5, line_color="gray", layer="below") # Outer
    fig.add_shape(type="circle", x0=-60, y0=-60, x1=60, y1=60, line_color="gray", layer="below") # Hoop
    fig.add_shape(type="rect", x0=-80, y0=-47.5, x1=80, y1=142.5, line_color="gray", layer="below") # Paint
    return fig

for p_name, p_profile, col in [(player_a_name, p_a_profile, h_col1), (player_b_name, p_b_profile, h_col2)]:
    with col:
        st.write(f"**{p_name}**")
        shots = get_shot_coordinates(int(p_profile['base_stats']['player_id']), season)
        if not shots.empty:
            fig_shot = px.density_contour(shots, x='LOC_X', y='LOC_Y',
                                          title=f"{p_name} Shot Density",
                                          template="plotly_dark",
                                          range_x=[-250, 250], range_y=[-50, 450])
            fig_shot = draw_court(fig_shot)
            fig_shot.update_layout(height=500, xaxis_visible=False, yaxis_visible=False)
            st.plotly_chart(fig_shot, use_container_width=True)
        else:
            st.info("No shot data available for this player.")

# 4. Clustering & PCA Visualization
st.divider()
st.subheader("League Landscape (PCA Clustering)")
fig_pca = px.scatter(cluster_df, x='PC1', y='PC2', color='cluster_label',
                     hover_data=['player_name'], opacity=0.4,
                     template="plotly_dark", height=600,
                     title="NBA Archetype Mapping (8 Distinct Clusters)")

# Highlight Player A and B
for p_name, color, symbol in [(player_a_name, '#38bdf8', 'star'), (player_b_name, '#f472b6', 'diamond')]:
    p_pca = cluster_df[cluster_df['player_name'] == p_name].iloc[0]
    fig_pca.add_trace(go.Scatter(
        x=[p_pca['PC1']], y=[p_pca['PC2']],
        mode='markers', name=p_name,
        marker=dict(size=20, color=color, symbol=symbol, line=dict(width=2, color='white')),
        text=[p_name], hoverinfo='text'
    ))

st.plotly_chart(fig_pca, use_container_width=True)

# 5. AI Executive Summary
st.divider()
st.subheader("Executive Scouting Report (AI Generated)")
if st.button("Generate Front-Office Analysis"):
    with st.spinner("Analyzing tape and raw telemetry via Gemini..."):
        report = generate_scouting_report(p_a_profile, p_b_profile)
        st.info(report)
else:
    st.write("Click the button above to generate a 2-paragraph tactical and strategic scout report.")
