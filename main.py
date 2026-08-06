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

# Full Active Channel List
CHANNELS = [
    'Hindi_Dubbed_Movies_Hub_New', 'Dual_Audio_Movies_Zone_HD', 'Hollywood_Hindi_Dubbed_HD_Movies',
    'Bollywood_HD_Movies_BoxOffice', 'Bangla_Movies_Series_Hub', 'OTT_Release_WebSeries_Free',
    'All_Movies_Database_4K', 'Horror_Thriller_Hindi_Dubbed', 'K_Drama_Korean_Hindi',
    'Anime_Hindi_Dubbed_Zone', 'South_Hindi_Dubbed_HD_Movies', 'SciFi_Action_Hollywood_Hindi',
    'Premium_WebSeries_Hindi_Hub', 'New_Release_Movies_Link', 'Hollywood_Hindi_Dual_Audio_4K',
    'Bollywood_New_Movies_HD', 'Bangla_Premium_Movies_Hub', 'Hoichoi_Chorki_Binge_Free',
    'Worldwide_HD_Movies_Collector', 'OTT_Movies_WebSeries_Latest'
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

app = FastAPI(title="Ultimate Movie Scraper API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Utilities ---
def clean_query(query: str) -> str:
    query = re.sub(r'\(.*?\)|\[.*?\]', '', query)
    query = re.sub(r'\b\d{4}\b', '', query)
    query = re.sub(r'[:\-()!@#$%^&*]', ' ', query)
    return " ".join(query.split()).lower()

def extract_links(text: str) -> List[str]:
    return re.findall(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', text)

# --- Telegram Search ---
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
                    results.append({"text": message.text[:200] + "...", "links": links, "source": "telegram"})
    except Exception as e:
        print(f"Telegram error in {channel}: {e}")
    return results

# --- Deep Website Scraping ---
async def get_direct_links(page_url: str) -> List[str]:
    direct_links = []
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as h_client:
            response = await h_client.get(page_url)
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, 'html.parser')
                all_links = soup.find_all('a', href=True)
                tiers = ["720p", "480p", "1080p", "Download", "Direct"]
                found_by_tier = {tier: [] for tier in tiers}

                for a in all_links:
                    href = a['href']
                    text = a.text.lower()
                    if any(x in href for x in ['/category/', '/tag/', 'facebook', 'twitter']): continue
                    for tier in tiers:
                        if tier.lower() in text or tier.lower() in href.lower():
                            if any(cloud in href for cloud in ['drive.google', 'mega.nz', 'terabox', 'gdtot', 'hubcloud', '.mp4', '.mkv']):
                                found_by_tier[tier].append(href)
                for tier in tiers:
                    if found_by_tier[tier]:
                        direct_links.extend(found_by_tier[tier])
                        if len(direct_links) >= 3: break
    except Exception as e:
        print(f"Deep Scrape Error: {e}")
    return list(dict.fromkeys(direct_links))

async def scrape_site_results(site: dict, query: str) -> List[Dict[str, Any]]:
    results = []
    try:
        search_url = f"{site['url']}/?s={query.replace(' ', '+')}"
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as h_client:
            resp = await h_client.get(search_url)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, 'html.parser')
                articles = soup.find_all(['article', 'div'], class_=re.compile(r'post|item'))[:3]
                for article in articles:
                    link_tag = article.find('a', href=True)
                    if link_tag:
                        direct_links = await get_direct_links(link_tag['href'])
                        if direct_links:
                            results.append({
                                "text": f"{site['name'].upper()} - {link_tag.text.strip()}",
                                "links": direct_links,
                                "stream_provider": site['url'],
                                "source": "website"
                            })
    except Exception as e:
        print(f"Site error {site['name']}: {e}")
    return results

# --- Endpoints ---
@app.get("/get-telegram-movie")
async def get_movie(name: str = Query(..., description="Movie Name")):
    cleaned_name = clean_query(name)

    # 1. Search Telegram (Parallel)
    tg_tasks = [search_telegram_channel(ch, cleaned_name) for ch in CHANNELS]
    # 2. Search Websites (Parallel)
    web_tasks = [scrape_site_results(site, cleaned_name) for site in WEBSITES]

    # Run ALL searches in parallel for maximum speed and results
    all_results_lists = await asyncio.gather(*(tg_tasks + web_tasks))
    all_results = [item for sublist in all_results_lists for item in sublist]

    if all_results:
        # Sort results: prioritize website (deep links) then telegram
        sorted_results = sorted(all_results, key=lambda x: x.get('source') == 'website', reverse=True)
        return {"status": "success", "results": sorted_results}

    return {"status": "not_found", "results": []}

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
