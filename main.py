import os
import asyncio
import re
from typing import List, Dict, Any
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from telethon import TelegramClient
from telethon.sessions import StringSession
from bs4 import BeautifulSoup
import httpx
from contextlib import asynccontextmanager

# --- Configuration ---
API_ID = 35570880
API_HASH = '9ddc85ba76105007bdb673f60251256f'
SESSION_STR = os.environ.get('TELEGRAM_SESSION', '')

# Comprehensive Channel List
CHANNELS = [
    'Hindi_Dubbed_Movies_Hub_New', 'Dual_Audio_Movies_Zone_HD', 'Hollywood_Hindi_Dubbed_HD_Movies',
    'Bollywood_HD_Movies_BoxOffice', 'Bangla_Movies_Series_Hub', 'OTT_Release_Movies_Hub',
    'All_Movies_Database_4K', 'New_Release_Movies_Link', 'Worldwide_HD_Movies_Collector',
    'Hindi_Dubbed_Movies_HD', 'Dual_Audio_Zone', 'Hollywood_Hindi_Dubbed_Movies_HD',
    'Bollywood_HD_Movies_New', 'Hindi_HD_Movies_Hub', 'Dual_Audio_1080p_Movies',
    'Netflix_Hindi_Movies_Original', 'Hollywood_Movies_In_Hindi_Dual',
    'South_Hindi_Dubbed_Movies_HD', 'Prime_Video_Hindi_Movies',
    'Bangla_Movies_HD_Link', 'Hoichoi_WebSeries_Bangla', 'Chorki_Binge_Bangla_Series',
    'Kolkata_Bangla_Movies_HD', 'Bangla_New_Movie_Series',
    'Anime_Library_Hindi', 'Anime_Movies_Hindi', 'Anime_Cloud_Hindi',
    'Anime_Zone_Hindi', 'Crunchyroll_Anime_Hindi', 'Anime_Series_Hindi',
    'KDrama_Hindi_Dubbed', 'Korean_Drama_Hindi', 'Drama_World_Hindi',
    'Turkish_Drama_Hindi', 'Global_Drama_Hub'
]

WEBSITES = [
    {"name": "movielinkbd", "url": "https://movielinkbd.li"},
    {"name": "themoviebox", "url": "https://themoviebox.xyz"},
    {"name": "fojik", "url": "https://fojik.site"}
]

client = TelegramClient(StringSession(SESSION_STR), API_ID, API_HASH)

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Connecting to Telegram...")
    try:
        await client.connect()
        if not await client.is_user_authorized():
            print("Telegram NOT authorized. Check SESSION_STR.")
        else:
            print("Telegram Connected Successfully.")
    except Exception as e:
        print(f"Connection Error: {e}")
    yield
    await client.disconnect()

app = FastAPI(title="Reliable Movie Scraper API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Utilities ---
def extract_links(text: str) -> List[str]:
    return re.findall(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', text)

# --- Telegram Search ---
async def search_telegram(channel: str, movie_name: str) -> List[Dict[str, Any]]:
    results = []
    try:
        async for message in client.iter_messages(channel, search=movie_name, limit=20):
            if message.text:
                text_l = message.text.lower()
                if "copyright" in text_l or "infringement" in text_l:
                    continue
                links = extract_links(message.text)
                if links:
                    results.append({"text": message.text[:200], "links": links, "source": "telegram"})
    except Exception as e:
        print(f"Error in {channel}: {e}")
    return results

# --- Website Search ---
async def search_website(site: dict, movie_name: str) -> List[Dict[str, Any]]:
    results = []
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as h:
            search_url = f"{site['url']}/?s={movie_name.replace(' ', '+')}"
            resp = await h.get(search_url)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, 'html.parser')
                links = soup.find_all('a', href=True)
                for a in links:
                    if movie_name.lower().split()[0] in a.text.lower():
                        results.append({
                            "text": f"{site['name'].upper()}: {a.text.strip()}",
                            "links": [a['href']],
                            "stream_provider": site['url'],
                            "source": "website"
                        })
    except Exception as e:
        print(f"Error in {site['name']}: {e}")
    return results

# --- Endpoint ---
@app.get("/get-telegram-movie")
async def get_movie(name: str = Query(..., description="Movie Name")):
    if not name:
        return {"status": "error", "message": "Name is empty"}

    print(f"Searching for: {name}")

    # Run all searches in parallel for speed
    tg_tasks = [search_telegram(ch, name) for ch in CHANNELS]
    web_tasks = [search_website(site, name) for site in WEBSITES]

    all_res = await asyncio.gather(*(tg_tasks + web_tasks))
    flattened = [item for sublist in all_res for item in sublist]

    if flattened:
        return {"status": "success", "results": flattened}

    return {"status": "not_found", "results": []}

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
