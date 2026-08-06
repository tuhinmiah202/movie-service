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

WEBSITES = [
    {"name": "movielinkbd", "url": "https://movielinkbd.li"},
    {"name": "themoviebox", "url": "https://themoviebox.xyz"},
    {"name": "fojik", "url": "https://fojik.site"}
]

client = TelegramClient(StringSession(SESSION_STR), API_ID, API_HASH)

@asynccontextmanager
async def lifespan(app: FastAPI):
    if SESSION_STR:
        await client.connect()
    yield
    await client.disconnect()

app = FastAPI(title="Deep Movie Scraper API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Deep Scraping Logic ---

async def get_direct_links(page_url: str) -> List[str]:
    """Scrapes a specific movie page for direct download links with quality priority."""
    direct_links = []
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as h_client:
            response = await h_client.get(page_url)
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, 'html.parser')

                # We look for common download patterns (G-Drive, Mega, Direct Servers)
                # This logic looks for buttons/links containing quality labels
                all_links = soup.find_all('a', href=True)

                # Quality Priority Tiers
                tiers = ["720p", "480p", "1080p", "Download", "Direct"]

                found_by_tier = {tier: [] for tier in tiers}

                for a in all_links:
                    href = a['href']
                    text = a.text.lower()

                    # Filter out internal site links
                    if any(x in href for x in ['/category/', '/tag/', 'facebook.com', 'twitter.com']):
                        continue

                    for tier in tiers:
                        if tier.lower() in text or tier.lower() in href.lower():
                            # Only keep likely direct links or high-speed cloud links
                            if any(cloud in href for cloud in ['drive.google', 'mega.nz', 'terabox', 'gdtot', 'hubcloud', '.mp4', '.mkv']):
                                found_by_tier[tier].append(href)

                # Collect results based on priority
                for tier in tiers:
                    if found_by_tier[tier]:
                        direct_links.extend(found_by_tier[tier])
                        if len(direct_links) >= 2: break # We only need the best few

    except Exception as e:
        print(f"Deep Scrape Error for {page_url}: {e}")
    return list(dict.fromkeys(direct_links)) # Deduplicate

async def scrape_site_results(site: dict, query: str) -> List[Dict[str, Any]]:
    results = []
    try:
        search_query = query.replace(' ', '+')
        search_url = f"{site['url']}/?s={search_query}"

        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as h_client:
            resp = await h_client.get(search_url)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, 'html.parser')
                # Find the first few movie posts
                articles = soup.find_all(['article', 'div'], class_=re.compile(r'post|item'))[:3]

                for article in articles:
                    link_tag = article.find('a', href=True)
                    if link_tag:
                        page_url = link_tag['href']
                        # Perform Deep Scrape
                        direct_links = await get_direct_links(page_url)
                        if direct_links:
                            results.append({
                                "text": f"{site['name'].upper()} - {link_tag.text.strip()}",
                                "links": direct_links,
                                "stream_provider": site['url'] # To help frontend player
                            })
    except Exception as e:
        print(f"Site search error {site['name']}: {e}")
    return results

# --- Endpoints ---

@app.get("/get-telegram-movie")
async def get_movie(name: str = Query(..., description="Movie Name")):
    # 1. Start website searches in parallel (High Quality Priority)
    tasks = [scrape_site_results(site, name) for site in WEBSITES]
    web_results_list = await asyncio.gather(*tasks)
    web_results = [item for sublist in web_results_list for item in sublist]

    if web_results:
        # Sort so that results with 720p or more links appear first
        return {"status": "success", "source": "website", "results": web_results}

    return {"status": "not_found", "results": []}

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
