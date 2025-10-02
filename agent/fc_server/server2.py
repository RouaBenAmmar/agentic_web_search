from mcp import StdioServerParameters
import os
from dotenv import load_dotenv
load_dotenv()



server_params = StdioServerParameters(
    command="npx",
    env={
        "FIRECRAWL_API_KEY": os.getenv("FIRECRAWL_API_KEY"),
    },
    args=["firecrawl-mcp"]
)

