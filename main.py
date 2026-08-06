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

CHANNELS = [
    'Hindi_Dubbed_Movies_Hub_New', 'Dual_Audio_Movies_Zone_HD', 'Hollywood_Hindi_Dubbed_HD_Movies',
    'Bollywood_HD_Movies_BoxOffice', 'Bangla_Movies_Series_Hub', 'OTT_Release_Movies_Hub'
]

WEBSITES = [
    {"name": "movielinkbd", "url": "https://movielinkbd.li", "type": "stream"},
    {"name": "hdmovieschannel", "url": "https://hdmovieschannel.com", "type": "stream"},
    {"name": "moviesmod", "url": "https://moviesmod.zone", "type": "download"},
    {"name": "mp4cu", "url": "https://mp4cu.com", "type": "download"}
]

client = TelegramClient(StringSession(SESSION_STR), API_ID, API_HASH)

@asynccontextmanager
async def lifespan(app: FastAPI):
    if SESSION_STR: await client.connect()
    yield
    await client.disconnect()

app = FastAPI(title="Precision Movie Scraper", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Strict Matching Utility ---
def is_match(query: str, target_text: str) -> bool:
    """Checks if the query words exist in the target text (Strict Mode)."""
    query_words = re.sub(r'[^a-zA-Z0-9 ]', '', query).lower().split()
    target_lower = target_text.lower()
    # At least the first two words must match to avoid wrong movie results
    match_count = sum(1 for word in query_words if word in target_lower)
    return match_count >= min(len(query_words), 2)

# --- Scraper Logic ---
async def deep_scrape_links(page_url: str) -> List[str]:
    direct = []
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as h:
            resp = await h.get(page_url)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, 'html.parser')
                for a in soup.find_all('a', href=True):
                    href = a['href']
                    if any(key in href for key in ['drive.google', 'mega.nz', 'pixeldrain', 'terabox', 'gdtot']):
                        direct.append(href)
                    elif href.endswith(('.mp4', '.mkv')):
                        direct.append(href)
    except: pass
    return list(dict.fromkeys(direct))

async def scrape_site(site: dict, movie_name: str) -> List[Dict[str, Any]]:
    results = []
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as h:
            # Most sites use ?s= for search
            search_url = f"{site['url']}/?s={movie_name.replace(' ', '+')}"
            resp = await h.get(search_url)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, 'html.parser')
                # Find all links and validate them
                for a in soup.find_all('a', href=True):
                    title_text = a.text.strip()
                    if len(title_text) > 5 and is_match(movie_name, title_text):
                        page_url = a['href']
                        if site['url'] in page_url and "/?s=" not in page_url:
                            # Quality Check & Deep Scrape
                            d_links = await deep_scrape_links(page_url)
                            results.append({
                                "text": f"[{site['name'].upper()}] {title_text}",
                                "links": d_links if d_links else [page_url],
                                "stream_provider": page_url if site['type'] == "stream" else None,
                                "source": "website",
                                "type": site['type']
                            })
                            break # Only take the first best match per site
    except: pass
    return results

# --- Telegram Logic ---
async def search_telegram(channel: str, query: str) -> List[Dict[str, Any]]:
    res = []
    try:
        async for msg in client.iter_messages(channel, search=query, limit=5):
            if msg.text and is_match(query, msg.text):
                links = re.findall(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', msg.text)
                if links:
                    res.append({"text": msg.text[:100], "links": links, "source": "telegram"})
    except: pass
    return res

# --- Endpoints ---
@app.get("/get-telegram-movie")
async def get_movie(name: str = Query(..., description="Movie Name")):
    name = re.sub(r'\(.*?\)', '', name).strip() # Clean "(2024)" etc.

    tasks = [scrape_site(site, name) for site in WEBSITES] + [search_telegram(ch, name) for ch in CHANNELS]
    all_res = await asyncio.gather(*tasks)
    flattened = [item for sublist in all_res for item in sublist]

    if flattened:
        # Sort so that results with stream_provider or deep links come first
        sorted_res = sorted(flattened, key=lambda x: (x.get('type') == 'stream', len(x.get('links', [])) > 1), reverse=True)
        return {"status": "success", "results": sorted_res}

    return {"status": "not_found", "results": []}

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
