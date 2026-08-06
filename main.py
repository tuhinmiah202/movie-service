import os
import asyncio
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from telethon import TelegramClient
from telethon.sessions import StringSession
from thefuzz import fuzz
from contextlib import asynccontextmanager

# --- Configuration ---
API_ID = 35570880
API_HASH = '9ddc85ba76105007bdb673f60251256f'
SESSION_STR = os.environ.get('TELEGRAM_SESSION', '')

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

    # --- Anime & Cartoon (Hindi/English) ---
    'Anime_Library_Hindi', 'Anime_Movies_Hindi', 'Anime_Cloud_Hindi',
    'Anime_Zone_Hindi', 'Crunchyroll_Anime_Hindi', 'Anime_Series_Hindi',
    'Cartoon_Network_Hindi', 'Disney_Plus_Hindi', 'Anime_Universe_India',

    # --- K-Drama & Global Drama (Hindi Dubbed) ---
    'KDrama_Hindi_Dubbed', 'Korean_Drama_Hindi', 'Drama_World_Hindi',
    'Turkish_Drama_Hindi', 'Global_Drama_Hub', 'Drama_Central_Hindi',

    # --- Horror & Thriller ---
    'Horror_Movies_Hindi', 'Thriller_Movies_Zone', 'Scary_Movies_HD',
    'Hollywood_Horror_Hindi', 'Horror_World_Official',

    # --- Action & Adventure ---
    'Action_Movies_HD_Hindi', 'Adventure_Movies_Hindi', 'Marvel_DC_Hindi_HD',
    'Hollywood_Action_Zone', 'War_Movies_Hindi_HD'
]

PRIORITY_KEYWORDS = ['Hindi', 'Dual Audio', 'Hinveng']

# --- Telethon Client ---
client = TelegramClient(StringSession(SESSION_STR), API_ID, API_HASH)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup logic
    print("Connecting to Telegram...")
    try:
        # If SESSION_STR is empty, client.start() will hang on Railway.
        # So we check it first.
        if not SESSION_STR:
            print("CRITICAL ERROR: TELEGRAM_SESSION environment variable is empty!")
            print("Please run the script locally once and save the string to Railway Variables.")

        await client.connect()

        if not await client.is_user_authorized():
            print("CRITICAL ERROR: Telegram user is NOT authorized. String session might be invalid.")
        else:
            print("Telethon client connected and authorized.")

    except Exception as e:
        print(f"Startup Error: {e}")

    yield
    # Shutdown logic
    await client.disconnect()
    print("Telethon client disconnected.")

# --- FastAPI App Setup ---
app = FastAPI(title="Telegram Movie Search API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Search Logic ---
async def search_single_channel(channel: str, movie_name: str) -> List[str]:
    """Helper function to search a single channel with copyright filtering."""
    results = []
    try:
        async for message in client.iter_messages(channel, search=movie_name, limit=30):
            if message.text:
                text_lower = message.text.lower()
                # Skip messages containing copyright infringement notices
                if "copyright" in text_lower or "infringement" in text_lower:
                    continue
                results.append(message.text)
    except Exception as e:
        print(f"Error searching channel {channel}: {e}")
    return results

async def fetch_messages(movie_name: str) -> List[str]:
    """Search for messages in all target channels simultaneously using asyncio.gather."""
    if not client.is_connected():
        return []

    # Create a list of search tasks for all channels
    tasks = [search_single_channel(channel, movie_name) for channel in TARGET_CHANNELS]

    # Run all tasks in parallel
    results_list = await asyncio.gather(*tasks)

    # Flatten the list of lists and deduplicate
    all_results = [item for sublist in results_list for item in sublist]
    return list(set(all_results))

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
@app.get("/")
def health_check():
    return {"status": "running", "telegram_connected": client.is_connected()}

@app.get("/get-telegram-movie")
async def get_telegram_movie(name: str = Query(..., description="The name of the movie to search for")):
    if not name:
        raise HTTPException(status_code=400, detail="Movie name is required")

    if not client.is_connected():
         raise HTTPException(status_code=503, detail="Telegram client not connected")

    candidates = await fetch_messages(name)
    if not candidates:
        return {"status": "not_found", "results": []}
    results = rank_results(name, candidates)
    return {"results": results}

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
