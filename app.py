import os
import asyncio
import re
from typing import List, Dict, Any
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from telethon import TelegramClient, events
from telethon.sessions import StringSession
from bs4 import BeautifulSoup
import httpx
from contextlib import asynccontextmanager

# --- Configuration ---
API_ID = 35570880
API_HASH = '9ddc85ba76105007bdb673f60251256f'
SESSION_STR = os.environ.get('TELEGRAM_SESSION', '')

# Target Torrent Mirror Bots
MIRROR_BOTS = [
    '@torrentdownloaderbottest_bot',
    '@abouquet_torrent_downloader_bot',
    '@Torrent_link_bot',
    '@Movie_Torrent_Downloader_Bot'
]

# Standard Search Channels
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

app = FastAPI(title="Hybrid Movie & Mirror Scraper", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Logic: Torrent Mirroring (New) ---

async def get_torrent_magnet(movie_name: str) -> str:
    """Fetches a magnet link from Torrentio/Jackett (Simplified for demo)."""
    # In a real scenario, you'd fetch this from a torrent API.
    # For now, we'll return a placeholder or search logic if needed.
    return f"magnet:?xt=urn:btih:SEARCH_STUB_FOR_{movie_name.replace(' ', '_')}"

async def mirror_via_bots(magnet: str) -> Dict[str, Any]:
    """Tries to mirror a magnet link using a list of Telegram bots."""
    for bot in MIRROR_BOTS:
        try:
            print(f"Trying to mirror via {bot}...")
            # Send mirror command
            await client.send_message(bot, f"/mirror {magnet}")

            # Wait for response using a temporary event listener
            loop = asyncio.get_event_loop()
            future = loop.create_future()

            @client.on(events.NewMessage(from_users=bot))
            async def handler(event):
                msg_text = event.message.text
                if "http" in msg_text:
                    links = re.findall(r'https?://[^\s]+', msg_text)
                    if links:
                        future.set_result(links)
                        client.remove_event_handler(handler)

            try:
                # Wait 40 seconds for bot to reply
                links = await asyncio.wait_for(future, timeout=40.0)
                return {"source": "mirror_bot", "bot": bot, "links": links}
            except asyncio.TimeoutError:
                client.remove_event_handler(handler)
                continue # Try next bot
        except Exception as e:
            print(f"Error with bot {bot}: {e}")
            continue
    return None

# --- Logic: Standard Scraping ---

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
    except: pass
    return list(dict.fromkeys(direct))

async def scrape_site(site: dict, movie_name: str) -> List[Dict[str, Any]]:
    results = []
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as h:
            search_url = f"{site['url']}/?s={movie_name.replace(' ', '+')}"
            resp = await h.get(search_url)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, 'html.parser')
                for a in soup.find_all('a', href=True):
                    if movie_name.lower().split()[0] in a.text.lower() and len(a.text) > 10:
                        page_url = a['href']
                        if site['url'] in page_url:
                            d_links = await deep_scrape_links(page_url)
                            results.append({
                                "text": f"[{site['name'].upper()}] {a.text.strip()}",
                                "links": d_links if d_links else [page_url],
                                "stream_provider": page_url if site['type'] == "stream" else None,
                                "source": "website"
                            })
                            break
    except: pass
    return results

# --- Endpoints ---

@app.get("/get-telegram-movie")
async def get_movie(name: str = Query(..., description="Movie Name")):
    # 1. Parallel Standard Search (Telegram + Websites)
    tasks = [scrape_site(site, name) for site in WEBSITES]
    all_res = await asyncio.gather(*tasks)
    standard_results = [item for sublist in all_res for item in sublist]

    # 2. Mirror Bot Search (Optional Fallback or Additional Option)
    # We trigger this in the background or as part of results
    # To avoid blocking, we can search standard first, then mirror.
    # For now, let's include it if magnet is available.

    # response structure
    final_response = {
        "status": "success",
        "standard_results": standard_results,
        "mirror_results": []
    }

    # Optional: Try Mirror Bots for high-quality direct links
    magnet = await get_torrent_magnet(name)
    mirror_res = await mirror_via_bots(magnet)
    if mirror_res:
        final_response["mirror_results"] = [mirror_res]

    if not standard_results and not final_response["mirror_results"]:
        return {"status": "not_found", "results": []}

    return final_response

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
