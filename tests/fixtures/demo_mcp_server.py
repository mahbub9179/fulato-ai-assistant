"""A tiny MCP server made with the official MCP Python SDK, used to test FULATO's MCP client.
Run: python demo_mcp_server.py            (stdio)
     python demo_mcp_server.py http 8790  (Streamable HTTP at http://127.0.0.1:8790/mcp)"""
import sys

from mcp.server.mcpserver import MCPServer

app = MCPServer("demo-tools", version="1.0")


@app.tool()
def add(a: float, b: float) -> str:
    """Add two numbers."""
    return str(a + b)


@app.tool()
def shout(text: str) -> str:
    """Return the text in capital letters."""
    return text.upper()


@app.tool()
def fail(reason: str = "on purpose") -> str:
    """Always fails (to test error handling)."""
    raise ValueError(reason)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "http":
        app.run("streamable-http", host="127.0.0.1", port=int(sys.argv[2]) if len(sys.argv) > 2 else 8790)
    else:
        app.run("stdio")
