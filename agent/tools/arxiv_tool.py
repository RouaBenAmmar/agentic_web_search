import os
import json
import arxiv
import httpx
from typing import List, Dict, Optional
from pathlib import Path
from datetime import datetime, timedelta
from dataclasses import asdict
import asyncio

# Cache configuration
CACHE_DIR = Path(".arxiv_cache")
CACHE_DIR.mkdir(exist_ok=True)
CACHE_EXPIRE_DAYS = 7

class ArXivTool:
    def __init__(self):
        self.client = arxiv.Client(
            page_size=100,
            delay_seconds=3,
            num_retries=3
        )

    def _get_cache_key(self, query: str, filters: dict) -> str:
        """Generate unique cache key from query and filters"""
        filter_str = json.dumps(filters, sort_keys=True)
        return f"{query}_{filter_str}"

    def _cache_path(self, cache_key: str) -> Path:
        """Get filesystem path for cache entry"""
        safe_key = "".join(c if c.isalnum() else "_" for c in cache_key)[:100]
        return CACHE_DIR / f"{safe_key}.json"

    def _load_cache(self, cache_key: str) -> Optional[List[Dict]]:
        """Load cached results if fresh"""
        cache_file = self._cache_path(cache_key)
        
        if not cache_file.exists():
            return None

        # Check cache age
        cache_time = datetime.fromtimestamp(cache_file.stat().st_mtime)
        if datetime.now() - cache_time > timedelta(days=CACHE_EXPIRE_DAYS):
            return None

        with open(cache_file, "r") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return None

    def _save_cache(self, cache_key: str, results: List[Dict]):
        """Store results in cache"""
        with open(self._cache_path(cache_key), "w") as f:
            json.dump(results, f, indent=2)

    async def _extract_pdf_metadata(self, pdf_url: str) -> Optional[Dict]:
        """Get PDF metadata including section headers"""
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                headers = {"User-Agent": "AcademicBot/1.0"}
                response = await client.get(pdf_url, headers=headers)
                
                
                text = response.text[:5000]
                return {
                    "char_count": len(text),
                    "sample_text": text[:200] + "..." if len(text) > 200 else text
                }
        except Exception as e:
            print(f"PDF metadata extraction failed: {e}")
            return None

    def search(
        self,
        query: str,
        max_results: int = 5,
        sort_by: str = "relevance",  # or "submittedDate", "lastUpdatedDate"
        filters: Optional[Dict] = None,
        fetch_pdf_metadata: bool = False
    ) -> List[Dict]:
        """
        Search arXiv papers with advanced filtering
        
        Args:
            query: Search terms (supports arXiv advanced syntax)
            max_results: Number of papers to return
            sort_by: Sorting method
            filters: {
                "years": [2023, 2024],
                "categories": ["cs.CL", "cs.AI"],
                "authors": ["LeCun", "Bengio"]
            }
            fetch_pdf_metadata: Whether to get PDF text samples
            
        Returns:
            List of {
                "id": str,
                "title": str,
                "authors": list[str],
                "abstract": str,
                "published": str,
                "updated": str,
                "categories": list[str],
                "doi": Optional[str],
                "pdf_url": str,
                "pdf_metadata": Optional[dict]
            }
        """
        # Default filters
        filters = filters or {}
        cache_key = self._get_cache_key(query, filters)
        
        # Check cache first
        if cached := self._load_cache(cache_key):
            return cached[:max_results]

        # Build arXiv search query
        search_query_parts = [query]
        
        if "categories" in filters:
            cats = " OR ".join(f"cat:{cat}" for cat in filters["categories"])
            search_query_parts.append(f"({cats})")
            
        if "authors" in filters:
            authors = " OR ".join(f'au:"{author}"' for author in filters["authors"])
            search_query_parts.append(f"({authors})")
            
        if "years" in filters:
            year_clauses = []
            for year in filters["years"]:
                year_clauses.append(f"submittedDate:[{year}0101 TO {year}1231]")
            search_query_parts.append(f"({' OR '.join(year_clauses)})")
            
        full_query = " AND ".join(search_query_parts)

        # Execute search
        search = arxiv.Search(
            query=full_query,
            max_results=max_results * 3,  # Overfetch for filtering
            sort_by=arxiv.SortCriterion(sort_by)
        )
        
        results = []
        try:
            for paper in self.client.results(search):
                result = {
                    "id": paper.entry_id.split('/')[-1],
                    "title": paper.title,
                    "authors": [str(a) for a in paper.authors],
                    "abstract": paper.summary,
                    "published": paper.published.isoformat(),
                    "updated": paper.updated.isoformat(),
                    "categories": paper.categories,
                    "doi": paper.doi,
                    "pdf_url": paper.pdf_url
                }
                
                if fetch_pdf_metadata:
                    result["pdf_metadata"] = asyncio.run(
                        self._extract_pdf_metadata(paper.pdf_url)
                    )
                
                results.append(result)
                
                if len(results) >= max_results:
                    break
                    
        except Exception as e:
            print(f"arXiv search failed: {e}")
            return []

        # Cache results
        self._save_cache(cache_key, results)
        return results

arxiv_searcher = ArXivTool()






























"""input_text = input(": ")
if __name__ == "__main__":
    results = arxiv_searcher.search(
        query=input_text,
        max_results=5,
        sort_by="relevance",
        filters={
            "categories": ["cs.CL", "cs.AI"],
            "years": [2023, 2024]
        }
    )
    print(f"Found {len(results)} papers:")
    for i, paper in enumerate(results, 1):
        print(f"\n{i}. {paper['title']}")
        print(f"   Authors: {', '.join(paper['authors'][:3])}{'...' if len(paper['authors']) > 3 else ''}")
        print(f"   Published: {paper['published'][:10]}")
        print(f"   URL: {paper['pdf_url']}")"""


#search articles about quantum computing