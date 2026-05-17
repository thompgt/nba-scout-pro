# NBA Scout Pro 🏀

An end-to-end NBA Player Analytics & Comparison application. 

## Features
- **Data Engineering:** Automated extraction of live player statistics and shot telemetry using the `nba_api`, with ingestion into a cloud-hosted Neon PostgreSQL database.
- **Machine Learning Engine:** Calculates league-wide percentiles and performs Principal Component Analysis (PCA) with K-Means clustering to map players into distinct NBA archetypes.
- **AI Executive Analyst:** Integrates with Google Gemini to generate comprehensive, context-aware scouting reports comparing two selected players.
- **Interactive Dashboard:** A Streamlit-based UI for exploring player percentiles (spider charts), base metrics, shot density heatmaps, and archetype visualizations.

## Visualizations

### Scoring Distribution
![Scoring Distribution](scoring_dist.png)

### NBA Archetypes (PCA Clustering)
![NBA Archetypes](archetypes.png)

## Getting Started

1. Clone the repository.
2. Install dependencies: `pip install -r requirements.txt`
3. Configure your `.env` with `NEON_DATABASE_URL` and `GEMINI_API_KEY`.
4. Run the data ingestion: `python database.py`
5. Start the Streamlit app: `streamlit run app.py`
