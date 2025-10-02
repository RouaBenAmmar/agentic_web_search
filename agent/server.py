import logging
from mcp.server.fastmcp import FastMCP
from tools.web_search import web_searcher
from tools.arxiv_tool import arxiv_searcher
import anyio


logging.basicConfig(level=logging.INFO)

mcp = FastMCP("ai-agent")

@mcp.tool()
async def websearch(query: str, max_results: int = 5, include_page_text: bool = False):
    logging.info(f"web_search tool called with query={query}")
    return await web_searcher.search(query, max_results=max_results, include_page_text=include_page_text)

@mcp.tool()
async def arxiv_search(topic: str, max_results: int = 5):
    logging.info(f"arxiv_search tool called with topic={topic}")
    return await arxiv_searcher.search(topic, max_results=max_results)

print("server is runnig...")

if __name__ == "__main__":
    mcp.run(transport='stdio')












"""@mcp.tool()
async def websearch(query: str, max_results: int = 5, include_page_text: bool = False):
    logging.info(f"web_search tool called with query={query}")
    return await web_searcher.search(query, max_results=max_results, include_page_text=include_page_text)

@mcp.tool()
async def arxiv_search(topic: str, max_results: int = 5):
    logging.info(f"arxiv_search tool called with topic={topic}")
    return await arxiv_searcher.search(topic, max_results=max_results)

print("server is runnig...")

if __name__ == "__main__":
    mcp.run(transport='stdio')"""












"""if __name__ == "__main__":
    #mcp.run()
    #print("inside the main")
    mcp.run(transport='stdio')
    #anyio.run(lambda: mcp.run(transport="stdio"))"""