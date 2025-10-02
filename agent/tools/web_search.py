import json
import asyncio
from pathlib import Path
from typing import List, Dict, Optional
import httpx
from bs4 import BeautifulSoup
from ddgs import DDGS
from datetime import datetime, timedelta
import mcp
from mcp import Tool

# Cache setup
CACHE_DIR = Path(".search_cache")
CACHE_DIR.mkdir(exist_ok=True)
CACHE_EXPIRE_HOURS = 24

class WebSearchTool:
    def __init__(self, providers: List[str] = ["duckduckgo"], test_mode: bool = False):
        """
        Initialize with search providers.
        Supported providers: duckduckgo, searx (self-hosted)
        """
        self.providers = providers
        self.test_mode = test_mode

    def _get_cache_path(self, query: str) -> Path:
        """Generate cache file path from query"""
        safe_query = "".join(c if c.isalnum() else "_" for c in query)
        return CACHE_DIR / f"{safe_query[:50]}.json"

    def _load_from_cache(self, query: str) -> Optional[List[Dict]]:
        """Check for valid cached results"""
        cache_file = self._get_cache_path(query)
        if not cache_file.exists():
            return None

        cache_time = datetime.fromtimestamp(cache_file.stat().st_mtime)
        if datetime.now() - cache_time > timedelta(hours=CACHE_EXPIRE_HOURS):
            return None

        with open(cache_file, "r") as f:
            return json.load(f)

    def _save_to_cache(self, query: str, results: List[Dict]):
        """Store results in cache"""
        with open(self._get_cache_path(query), "w") as f:
            json.dump(results, f, indent=2)

    async def _fetch_page_text(self, url: str) -> str:
        """Fetch and clean page text content"""
        if self.test_mode:
            return "Mock page content for testing"
            
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept": "text/html,application/xhtml+xml",
            }
            
            async with httpx.AsyncClient() as client:
                resp = await client.get(url, headers=headers, follow_redirects=True)
                resp.raise_for_status()
                
                soup = BeautifulSoup(resp.text, 'html.parser')
                
                # Remove unwanted elements
                for element in soup(["script", "style", "nav", "footer", "iframe"]):
                    element.decompose()
                    
                # Get clean text
                text = soup.get_text(separator=" ", strip=True)
                return text[:5000]  # Limit to first 5000 chars
                
        except Exception as e:
            return f"[Failed to fetch page: {str(e)}]"

    def _search_duckduckgo(self, query: str, max_results: int = 5) -> List[Dict]:
        """Search using DuckDuckGo"""
        if self.test_mode:
            return [{
                "title": "Test Result",
                "url": "https://example.com",
                "snippet": "This is a test search result",
                "source": "duckduckgo"
            }]
            
        with DDGS() as ddgs:
            return [
                {
                    "title": r["title"],
                    "url": r["href"],
                    "snippet": r["body"],
                    "source": "duckduckgo"
                }
                for r in ddgs.text(query, max_results=max_results)
            ]

    async def _search_searx(self, query: str, instance_url: str, max_results: int = 5) -> List[Dict]:
        """Search using a self-hosted Searx instance"""
        if self.test_mode:
            return [{
                "title": "Searx Test Result",
                "url": "https://example.com/searx",
                "snippet": "Test result from Searx",
                "source": "searx"
            }]
            
        params = {
            "q": query,
            "format": "json",
            "language": "en",
            "safesearch": 1,
            "pageno": 1
        }
        
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{instance_url.rstrip('/')}/search",
                    params=params,
                    timeout=15.0
                )
                resp.raise_for_status()
                results = resp.json().get("results", [])[:max_results]
                return [{
                    "title": r.get("title", ""),
                    "url": r.get("url", ""),
                    "snippet": r.get("content", ""),
                    "source": "searx"
                } for r in results]
        except Exception as e:
            print(f"Searx search failed: {e}")
            return []

    async def search(
        self,
        query: str,
        max_results: int = 5,
        include_page_text: bool = False
    ) -> List[Dict]:
        """
        Perform web search with optional page content fetching
        """
        if not query.strip():
            return []

        # Check cache first
        if cached := self._load_from_cache(query):
            return cached[:max_results]

        results = []
        
        # Try providers in order
        for provider in self.providers:
            if provider == "duckduckgo":
                results.extend(self._search_duckduckgo(query, max_results))
            elif provider.startswith("searx:"):
                instance_url = provider.split(":", 1)[1]
                searx_results = await self._search_searx(query, instance_url, max_results)
                results.extend(searx_results)
            
            if len(results) >= max_results:
                break

        # Deduplicate results
        seen_urls = set()
        unique_results = []
        for r in results:
            if r["url"] not in seen_urls:
                seen_urls.add(r["url"])
                unique_results.append(r)
        results = unique_results[:max_results]

        # Optionally fetch page text
        if include_page_text:
            tasks = [self._fetch_page_text(r["url"]) for r in results]
            page_texts = await asyncio.gather(*tasks)
            
            for result, text in zip(results, page_texts):
                result["page_text"] = text

        # Cache before returning
        self._save_to_cache(query, results)
        return results

# Singleton instance for easy import
web_searcher = WebSearchTool()

async def main():
    query = input("web search query: ")
    
    # Basic search
    print("\n=== Results ===")
    results = await web_searcher.search(query, max_results=2)
    for i, result in enumerate(results, 1):
        print(f"\nResult {i}:")
        print(f"Title: {result['title']}")
        print(f"URL: {result['url']}")
        print(f"Snippet: {result['snippet'][:100]}...")
    
    # With page text
    print("\n=== Page Content Example ===")
    detailed = await web_searcher.search(query, include_page_text=True, max_results=1)
    if detailed and 'page_text' in detailed[0]:
        print("\nPage content preview:")
        print(detailed[0]['page_text'][:200] + "...")

if __name__ == "__main__":
    asyncio.run(main())



#Python 3.12 features