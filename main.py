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

# Updated 20 Active Telegram Channels
CHANNELS = [
    'Hindi_Dubbed_Movies_Hub_New', 'Dual_Audio_Movies_Zone_HD', 'Hollywood_Hindi_Dubbed_HD_Movies',
    'Bollywood_HD_Movies_BoxOffice', 'Bangla_Movies_Series_Hub', 'OTT_Release_WebSeries_Free',
    'All_Movies_Database_4K', 'Horror_Thriller_Hindi_Dubbed', 'K_Drama_Korean_Hindi',
    'Anime_Hindi_Dubbed_Zone', 'South_Hindi_Dubbed_HD_Movies', 'SciFi_Action_Hollywood_Hindi',
    'Premium_WebSeries_Hindi_Hub', 'New_Release_Movies_Link', 'Hollywood_Hindi_Dual_Audio_4K',
    'Bollywood_New_Movies_HD', 'Bangla_Premium_Movies_Hub', 'Hoichoi_Chorki_Binge_Free',
    'Worldwide_HD_Movies_Collector', 'OTT_Movies_WebSeries_Latest'
]

# Fallback Websites
WEBSITES = [
    "https://movielinkbd.li",
    "https://themoviebox.xyz",
    "https://fojik.site",
    "https://hdmovieschannel.com",
    "https://mp4cu.com",
    "https://www.filmyzilla52.com",
    "https://moviesmod.zone"
]

# --- Initialization ---
client = TelegramClient(StringSession(SESSION_STR), API_ID, API_HASH)

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Connecting Telethon...")
    if SESSION_STR:
        await client.connect()
    yield
    await client.disconnect()

app = FastAPI(title="Bulletproof Movie Scraper API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Utilities ---
def clean_query(query: str) -> str:
    """Removes special characters and years for better matching."""
    query = re.sub(r'\(.*?\)|\[.*?\]', '', query) # Remove brackets
    query = re.sub(r'\b\d{4}\b', '', query) # Remove years
    query = re.sub(r'[:\-()!@#$%^&*]', ' ', query) # Remove symbols
    return " ".join(query.split()).lower()

def extract_links(text: str) -> List[str]:
    """Extracts URLs from text."""
    return re.findall(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', text)

# --- Telegram Search Logic ---
async def search_telegram_channel(channel: str, query: str) -> List[Dict[str, Any]]:
    results = []
    try:
        async for message in client.iter_messages(channel, search=query, limit=15):
            if message.text:
                text_lower = message.text.lower()
                if "copyright" in text_lower or "infringement" in text_lower:
                    continue

                links = extract_links(message.text)
                if links:
                    results.append({
                        "text": message.text[:200] + "...",
                        "links": links
                    })
    except Exception as e:
        print(f"Telegram error in {channel}: {e}")
    return results

async def telegram_fallback_search(query: str) -> List[Dict[str, Any]]:
    cleaned = clean_query(query)
    tasks = [search_telegram_channel(ch, cleaned) for ch in CHANNELS]
    results_list = await asyncio.gather(*tasks)
    return [item for sublist in results_list for item in sublist]

# --- Web Scraper Logic ---
async def scrape_website(url: str, query: str) -> List[Dict[str, Any]]:
    """Generic async scraper for movie websites."""
    results = []
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client_http:
            # Note: This is a simplified example. Real scraping requires specific logic for each site.
            # Most sites use search parameters like ?s=movie_name
            search_url = f"{url}/?s={query.replace(' ', '+')}"
            response = await client_http.get(search_url)

            if response.status_code == 200:
                soup = BeautifulSoup(response.text, 'html.parser')
                # Find all links that look like movie pages
                for a in soup.find_all('a', href=True):
                    if query.split()[0] in a.text.lower():
                        results.append({
                            "text": f"Found on {url}: {a.text.strip()}",
                            "links": [a['href']]
                        })
    except Exception as e:
        print(f"Scraper error for {url}: {e}")
    return results

async def global_web_search(query: str) -> List[Dict[str, Any]]:
    cleaned = clean_query(query)
    tasks = [scrape_website(site, cleaned) for site in WEBSITES]
    results_list = await asyncio.gather(*tasks)
    return [item for sublist in results_list for item in sublist]

# --- Endpoints ---
@app.get("/get-telegram-movie")
async def get_movie(name: str = Query(..., description="Movie Name")):
    # 1. Try Telegram first
    telegram_results = await telegram_fallback_search(name)
    if telegram_results:
        return {"status": "success", "source": "telegram", "results": telegram_results}

    # 2. If no telegram results, fallback to Web Scrapers
    print(f"No results in Telegram for '{name}', trying web fallback...")
    web_results = await global_web_search(name)

    if web_results:
        return {"status": "success", "source": "website", "results": web_results[:20]}

    return {"status": "not_found", "results": []}

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
