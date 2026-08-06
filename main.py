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
    'Bollywood_HD_Movies_BoxOffice', 'Bangla_Movies_Series_Hub', 'OTT_Release_Movies_Hub',
    'All_Movies_Database_4K', 'New_Release_Movies_Link', 'Worldwide_HD_Movies_Collector'
]

# Prioritized Websites for Deep Scraping & Direct Links
WEBSITES = [
    {"name": "movielinkbd", "url": "https://movielinkbd.li", "type": "stream"},
    {"name": "hdmovieschannel", "url": "https://hdmovieschannel.com", "type": "stream"},
    {"name": "moviesmod", "url": "https://moviesmod.zone", "type": "download"},
    {"name": "mp4cu", "url": "https://mp4cu.com", "type": "download"},
    {"name": "fojik", "url": "https://fojik.site", "type": "download"}
]

client = TelegramClient(StringSession(SESSION_STR), API_ID, API_HASH)

@asynccontextmanager
async def lifespan(app: FastAPI):
    if SESSION_STR:
        await client.connect()
    yield
    await client.disconnect()

app = FastAPI(title="Ultimate Movie Deep Scraper", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Logic: Deep Scrape for Direct Links ---

async def deep_scrape_download(page_url: str) -> List[str]:
    """Tries to find direct download links inside a movie details page."""
    direct_links = []
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as h:
            resp = await h.get(page_url)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, 'html.parser')
                # Target buttons/links that likely contain direct or cloud links
                links = soup.find_all('a', href=True)
                for a in links:
                    href = a['href']
                    text = a.text.lower()
                    # Filter for high-speed/direct sources
                    if any(key in href for key in ['drive.google', 'mega.nz', 'gdtot', 'hubcloud', 'vcloud', 'pixeldrain', 'terabox']):
                        direct_links.append(href)
                    elif '.mp4' in href or '.mkv' in href:
                        direct_links.append(href)
                    # Priority for 720p/1080p labeled buttons
                    if "720p" in text or "1080p" in text:
                         if "download" in href or "link" in href:
                             direct_links.insert(0, href) # Move to top
    except Exception:
        pass
    return list(dict.fromkeys(direct_links))[:5]

async def scrape_site(site: dict, movie_name: str) -> List[Dict[str, Any]]:
    results = []
    try:
        search_url = f"{site['url']}/?s={movie_name.replace(' ', '+')}"
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as h:
            resp = await h.get(search_url)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, 'html.parser')
                # Find post links
                items = soup.find_all('a', href=True)
                count = 0
                for item in items:
                    if count >= 2: break
                    if movie_name.lower().split()[0] in item.text.lower() and len(item.text) > 5:
                        page_url = item['href']
                        if site['url'] in page_url and "/?s=" not in page_url:
                            # Deep Scrape the detail page
                            d_links = await deep_scrape_download(page_url)
                            results.append({
                                "text": f"{site['name'].upper()}: {item.text.strip()}",
                                "links": d_links if d_links else [page_url],
                                "stream_provider": page_url if site['type'] == "stream" else site['url'],
                                "source": "website",
                                "type": site['type']
                            })
                            count += 1
    except Exception:
        pass
    return results

# --- Logic: Telegram ---
async def search_telegram(channel: str, query: str) -> List[Dict[str, Any]]:
    res = []
    try:
        async for msg in client.iter_messages(channel, search=query, limit=10):
            if msg.text and ("copyright" not in msg.text.lower()):
                links = re.findall(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', msg.text)
                if links:
                    res.append({"text": msg.text[:150], "links": links, "source": "telegram"})
    except: pass
    return res

# --- Endpoint ---
@app.get("/get-telegram-movie")
async def get_movie(name: str = Query(..., description="Movie Name")):
    # Parallel Search
    tasks = [scrape_site(site, name) for site in WEBSITES] + [search_telegram(ch, name) for ch in CHANNELS]
    all_res = await asyncio.gather(*tasks)
    flattened = [item for sublist in all_res for item in sublist]

    if flattened:
        # Prioritize results with direct links and correct source type
        return {"status": "success", "results": flattened}

    return {"status": "not_found", "results": []}

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
