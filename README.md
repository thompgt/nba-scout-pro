# NBA Scout Pro 🏀

An end-to-end NBA Player Analytics & Comparison application. 

## Tech Stack

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?style=for-the-badge&logo=scikitlearn&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?style=for-the-badge&logo=pandas&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Google Gemini](https://img.shields.io/badge/Google%20Gemini-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)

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
