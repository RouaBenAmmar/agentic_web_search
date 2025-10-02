from typing import List, Dict, Callable, Any
from dataclasses import dataclass
from importlib import import_module

@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: Dict[str, str]
    handler: Callable

# Registry of all available tools
_tool_registry: Dict[str, ToolSpec] = {}

def register_tool(
    name: str,
    description: str,
    parameters: Dict[str, str],
    handler: Callable
):
    """Register a new tool with the system"""
    _tool_registry[name] = ToolSpec(
        name=name,
        description=description,
        parameters=parameters,
        handler=handler
    )

def list_tools() -> List[ToolSpec]:
    """List all available tools"""
    return list(_tool_registry.values())

def get_tool_handler(name: str) -> Callable:
    """Get the handler function for a tool"""
    tool = _tool_registry.get(name)
    return tool.handler if tool else None

def get_tool_spec(name: str) -> ToolSpec:
    """Get the full specification for a tool"""
    return _tool_registry.get(name)

# Import all tool modules to register them
def _import_tools():
    modules = [
        "web_search",
        "arxiv_tool",
        # "social_media",
        # "summarizer",
        # "fact_checker"
    ]
    
    for module in modules:
        try:
            import_module(f"tools.{module}")
        except ImportError as e:
            print(f"Warning: Failed to import tools.{module}: {str(e)}")

_import_tools()

__all__ = [
    "register_tool",
    "list_tools",
    "get_tool_handler",
    "get_tool_spec",
    "ToolSpec"
]