
import os
import json
import asyncio
import uuid
from typing import List, Dict, Any, Optional, Tuple
from contextlib import AsyncExitStack

from dotenv import load_dotenv
from groq import Groq

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from db import init_db, save_message, get_conversation

MAIN_SERVER_SCRIPT = os.path.join("server.py")


GROQ_MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = (
    "You are a capable multi-server assistant. "
    "You can answer from knowledge or call tools. "
    "Tools are **namespaced** as '<server>.<tool>' (e.g., 'firecrawl.scrape_url'). "
    "If you call a tool, ensure arguments follow its JSON schema. "
    "Prefer:\n"
    "- 'main' server tools for your custom project logic.\n"
    "- 'firecrawl' tools for crawling/scraping/searching the web."
)

load_dotenv()

SESSION_ID = str(uuid.uuid4()) # new session whenever we run


def namespace_tools(mcp_tools: List[Any], server_name: str) -> List[Dict[str, Any]]:
    """
    Convert MCP tool descriptors to OpenAI-style function tools, namespaced (to avoid collisions).
    """
    tools: List[Dict[str, Any]] = []
    for t in mcp_tools:
        tools.append({
            "type": "function",
            "function": {
                "name": f"{server_name}.{t.name}",
                "description": t.description or "",
                "parameters": t.inputSchema
            }
        })
    return tools


def parse_tool_call(tool_call) -> Tuple[str, str, Dict[str, Any]]:
    """
    Return (server_name, bare_tool_name, args_dict) from an OpenAI-style tool call.
    Tool name format is '<server>.<tool>'.
    """
    full_name = tool_call.function.name
    try:
        server_name, bare = full_name.split(".", 1)
    except ValueError:
        # If the model failed to namespace, fall back to "main"
        server_name, bare = "main", full_name
        

    args: Dict[str, Any] = {}
    raw_args = tool_call.function.arguments
    try:
        if isinstance(raw_args, str):
            args = json.loads(raw_args) if raw_args.strip() else {}
        elif isinstance(raw_args, dict) or raw_args is None:
            args = raw_args or {}
    except json.JSONDecodeError:
        args = {}

    return server_name, bare, args



# Multi-server agent

class MultiServerReactAgent:
    """
    A Reason+Act agent that connects to multiple MCP servers:
        - 'main'  -> your existing Python MCP server (server.py)
        - 'firecrawl' -> Firecrawl MCP server via npx

    It merges the tool lists (namespaced) and routes tool calls to the right session.
    """
    def __init__(self, model: str = GROQ_MODEL):
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError("GROQ_API_KEY is not set in your environment or .env")
        self.llm = Groq(api_key=api_key)
        self.model = model

        self.exit_stack: Optional[AsyncExitStack] = None
        self.sessions: Dict[str, ClientSession] = {}

    async def __aenter__(self):
        self.exit_stack = AsyncExitStack()
        await self.exit_stack.__aenter__()
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.close()

    async def connect_all(self):
        """
        Start/attach to BOTH servers:
            - main: python server.py
            - firecrawl: npx firecrawl-mcp (needs FIRECRAWL_API_KEY)
        """
        # --- main server  ---
        if not os.path.exists(MAIN_SERVER_SCRIPT):
            raise FileNotFoundError(f"MCP server not found: {MAIN_SERVER_SCRIPT}")

        main_params = StdioServerParameters(
            command="python",
            args=[MAIN_SERVER_SCRIPT],
        )
        
        main_read, main_write = await self.exit_stack.enter_async_context(stdio_client(main_params))
        main_session = await self.exit_stack.enter_async_context(ClientSession(main_read, main_write))
        await main_session.initialize()
        self.sessions["main"] = main_session

        # --- firecrawl server ---
        firecrawl_api_key = os.getenv("FIRECRAWL_API_KEY")
        if not firecrawl_api_key:
            raise RuntimeError("FIRECRAWL_API_KEY is not set in your environment or .env")

        firecrawl_params = StdioServerParameters(
            command="npx",
            args=["-y", "firecrawl-mcp"],
            env={"FIRECRAWL_API_KEY": firecrawl_api_key}
        )

        # we create session for each server then we aggregate tools
        fc_read, fc_write = await self.exit_stack.enter_async_context(stdio_client(firecrawl_params))
        fc_session = await self.exit_stack.enter_async_context(ClientSession(fc_read, fc_write))
        await fc_session.initialize()
        self.sessions["firecrawl"] = fc_session


        # Print discovered tools
        print("✅ Connected MCP servers:")
        for name, session in self.sessions.items():
            tools_resp = await session.list_tools()
            print(f"  • {name}: {[t.name for t in tools_resp.tools]}")

    async def close(self):
        if self.exit_stack:
            await self.exit_stack.aclose()
            self.exit_stack = None

    def _llm_chat(self, messages: List[Dict[str, Any]], tools: Optional[List[Dict[str, Any]]] = None):
        """
        Single LLM turn (Groq Chat Completions API, OpenAI-compatible).
        """
        kwargs: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": 900,
            "temperature": 0.2,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        return self.llm.chat.completions.create(**kwargs)

    # now we aggregate tools from the 2 sessions 
    # sessions are stored in a dictionary
    async def merged_tools(self) -> List[Dict[str, Any]]:
        """Collect and namespace tools from all connected MCP servers."""
        merged: List[Dict[str, Any]] = []
        for name, session in self.sessions.items():
            mcp_tools_resp = await session.list_tools()
            merged.extend(namespace_tools(mcp_tools_resp.tools, name))
        #print("merged tools: ", [t['function']['name'] for t in merged])
        return merged

    async def run(self, user_query: str, max_tool_hops: int = 3) -> str:
        """
        Core Reason-Act loop across all servers:
            1) Ask LLM -> decide to answer or call tool
            2) Execute tool on the correct server
            3) Feed result back; repeat up to max_tool_hops
        """
        if not self.sessions:
            raise RuntimeError("No MCP servers connected. Call connect_all() first.")

        oa_tools = await self.merged_tools()

        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_query},
        ]
        final_parts: List[str] = []

        for _ in range(max_tool_hops + 1):
            completion = self._llm_chat(messages, tools=oa_tools)
            choice = completion.choices[0].message

            if choice.content:
                final_parts.append(choice.content)

            tool_calls = getattr(choice, "tool_calls", None)
            if not tool_calls:
                break

            for call in tool_calls:
                server_name, bare_tool, args = parse_tool_call(call)
                print(f"🛠  Calling {server_name}.{bare_tool}({args})")

                session = self.sessions.get(server_name)
                if not session:
                    tool_result_text = f"[No session for server '{server_name}']"
                else:
                    try:
                        result = await session.call_tool(bare_tool, args)
                        # Normalize result -> string for the LLM
                        tool_result_text = str(getattr(result, "content", result))
                    except Exception as e:
                        tool_result_text = f"[Tool {server_name}.{bare_tool} failed: {e}]"

                # Echo assistant tool call + return the tool output
                messages.append({
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [call],
                })
                messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": tool_result_text,
                })

        return "\n".join([p for p in final_parts if p])



async def main():
    init_db()
    print("🔗 Starting multi-server agent (local server + firecrawl)…")
    async with MultiServerReactAgent(model=GROQ_MODEL) as agent:
        await agent.connect_all()

        print("\n💬 Ready. Type queries (or 'quit'):")
        while True:
            try:
                q = input("\nQuery: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break

            if q.lower() in {"quit", "exit"}:
                break

            save_message(SESSION_ID, "user", q)

            try:
                
                answer = await agent.run(q, max_tool_hops=3)
            except Exception as e:
                print(f"\n[Agent error] {e}")
                continue

            print("\n--- Answer ---")
            print(answer)

            save_message(SESSION_ID, "assistant", answer)
            get_conversation(SESSION_ID)


if __name__ == "__main__":
    asyncio.run(main())


