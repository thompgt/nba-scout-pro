import os
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

# Gemini Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    # We won't raise error here to allow the app to boot, but will handle in the function
    print("Warning: GEMINI_API_KEY not found.")

genai.configure(api_key=GEMINI_API_KEY)

def generate_scouting_report(player_a, player_b):
    """Generates a 2-paragraph scouting report comparing two players."""
    if not GEMINI_API_KEY:
        return "AI Scouting Report unavailable: GEMINI_API_KEY not set."

    model = genai.GenerativeModel('gemini-flash-latest')
    
    # Constructing the profiles as markdown strings
    def format_profile(p):
        return f"""
        ### {p['name']} ({p['archetype']})
        - **Key Percentiles**: { {k: f"{v:.1f}%" for k, v in p['percentiles'].items() if k not in ['player_id', 'player_name']} }
        - **Box Stats**: PTS: {p['base_stats']['pts']}, REB: {p['base_stats']['reb']}, AST: {p['base_stats']['ast']}
        """

    prompt = f"""
    You are an elite NBA General Manager and Quantitative Scout. 
    Analyze the following two players based on their statistical profiles and archetypes.

    {format_profile(player_a)}
    {format_profile(player_b)}

    Return a strict two-paragraph output:
    1. **Tactical Playstyle Assessment**: Contrast their relative strengths and on-court tactical trade-offs based strictly on the data.
    2. **Strategic Acquisition Context**: Define the precise roster construction, team identity, or scheme environment where each player maximizes their value.
    
    Keep the tone professional, objective, and data-driven.
    """

    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"Error generating report: {e}"
