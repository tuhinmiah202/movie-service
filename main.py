import os
import asyncio
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from telethon import TelegramClient
from telethon.sessions import StringSession
from thefuzz import fuzz

# --- Configuration ---
# API Credentials
API_ID = 35570880
API_HASH = '9ddc85ba76105007bdb673f60251256f'

# IMPORTANT: On Railway, set an environment variable named 'TELEGRAM_SESSION'
# with the string you get from running the script locally once.
SESSION_STR = os.environ.get('TELEGRAM_SESSION', '')

# List of target channel usernames to search in
TARGET_CHANNELS = [
    # --- Movies & Series (Hindi/Dual Audio) ---
    'Hindi_Dubbed_Movies_HD', 'Dual_Audio_Zone', 'Hollywood_Hindi_Dubbed_Movies_HD',
    'Bollywood_HD_Movies_New', 'Hindi_HD_Movies_Hub', 'Dual_Audio_1080p_Movies',
    'Netflix_Hindi_Movies_Original', 'Hollywood_Movies_In_Hindi_Dual',
    'South_Hindi_Dubbed_Movies_HD', 'Prime_Video_Hindi_Movies',
    'Movies_Counter_Official', 'Hindi_Movies_Request', 'Hindi_HD_Movies',
    'South_Indian_Movies_Hindi', 'Netflix_Movies_WebSeries', 'Worldwide_Movies_Zone',
    'All_Movies_WebSeries_HD', 'OTT_Release_Movies_Hub', 'Movie_Station_Hindi',

    # --- Bangla Movies & Series ---
    'Bangla_Movies_HD_Link', 'Hoichoi_WebSeries_Bangla', 'Chorki_Binge_Bangla_Series',
    'Kolkata_Bangla_Movies_HD', 'Bangla_New_Movie_Series',

    # --- Anime (Hindi Dubbed & Subbed) ---
    'Anime_Library_Hindi', 'Anime_Movies_Hindi', 'Anime_Cloud_Hindi',
    'Anime_Zone_Hindi', 'Crunchyroll_Anime_Hindi', 'Anime_Series_Hindi',

    # --- K-Drama & Global Drama (Hindi Dubbed) ---
    'KDrama_Hindi_Dubbed', 'Korean_Drama_Hindi', 'Drama_World_Hindi',
    'Turkish_Drama_Hindi', 'Global_Drama_Hub'
]

# Keywords to prioritize for ranking
PRIORITY_KEYWORDS = ['Hindi', 'Dual Audio', 'Hinveng']

# --- FastAPI App Setup ---
app = FastAPI(title="Telegram Movie Search API")

# --- CORS Middleware ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Telethon Client Setup ---
# Use StringSession for persistence on Railway
client = TelegramClient(StringSession(SESSION_STR), API_ID, API_HASH)

@app.on_event("startup")
async def startup_event():
    await client.start()
    # If this is the first time running locally, it will print the session string
    if not SESSION_STR:
        print("\n" + "="*50)
        print("YOUR SESSION STRING (SAVE THIS!):")
        print(client.session.save())
        print("="*50 + "\n")
    print("Telethon client connected.")

@app.on_event("shutdown")
async def shutdown_event():
    await client.disconnect()
    print("Telethon client disconnected.")

# --- Search Logic ---
async def fetch_messages(movie_name: str) -> List[str]:
    results = []
    for channel in TARGET_CHANNELS:
        try:
            async for message in client.iter_messages(channel, search=movie_name, limit=50):
                if message.text:
                    results.append(message.text)
        except Exception as e:
            print(f"Error searching channel {channel}: {e}")
    return list(set(results))

def rank_results(query: str, candidates: List[str]) -> List[dict]:
    ranked = []
    for text in candidates:
        score = fuzz.partial_ratio(query.lower(), text.lower())
        for keyword in PRIORITY_KEYWORDS:
            if keyword.lower() in text.lower():
                score += 5
        score = min(score, 100)
        ranked.append({"message": text, "confidence": score})
    return sorted(ranked, key=lambda x: x["confidence"], reverse=True)

# --- Endpoints ---
@app.get("/get-telegram-movie")
async def get_telegram_movie(name: str = Query(..., description="The name of the movie to search for")):
    if not name:
        raise HTTPException(status_code=400, detail="Movie name is required")
    candidates = await fetch_messages(name)
    if not candidates:
        return {"results": []}
    results = rank_results(name, candidates)
    return {"results": results}

if __name__ == "__main__":
    import uvicorn
    # Get port from environment variable for Railway.app deployment
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
