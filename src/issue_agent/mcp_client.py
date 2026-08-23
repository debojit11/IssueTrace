from urllib.parse import quote

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class IssueTraceMCPClient:
    def __init__(self):
        self.server_params = StdioServerParameters(
            command="uv",
            args=[
                "run",
                "python",
                "-m",
                "issue_agent.mcp_server",
            ],
        )

        self._stdio_context = None
        self._session_context = None
        self.session = None


    async def connect(self):
        self._stdio_context = stdio_client(self.server_params)

        read, write = await self._stdio_context.__aenter__()

        self._session_context = ClientSession(read, write)
        self.session = await self._session_context.__aenter__()

        await self.session.initialize()

        return self
    

    async def close(self):
        if self._session_context is not None:
            await self._session_context.__aexit__(
                None,
                None,
                None,
            )

        if self._stdio_context is not None:
            await self._stdio_context.__aexit__(
                None,
                None,
                None,
            )

        self.session = None
        self._session_context = None
        self._stdio_context = None


    async def search_repo(self, repo_url: str, query: str, ref: str | None = None, limit: int = 10,):
        if self.session is None:
            raise RuntimeError("MCP client is not connected.")

        return await self.session.call_tool(
            "search_repo",
            arguments={
                "repo_url": repo_url,
                "query": query,
                "ref": ref,
                "limit": limit,
            },
        )
    

    async def find_tests(self, repo_url: str, query: str, ref: str | None = None,):
        if self.session is None:
            raise RuntimeError("MCP client is not connected.")

        return await self.session.call_tool(
            "find_repository_tests",
            arguments={
                "repo_url": repo_url,
                "query": query,
                "ref": ref,
            },
        )
    

    async def read_file(self, repo_url: str, path: str, ref: str | None = None,):
        if self.session is None:
            raise RuntimeError("MCP client is not connected.")

        repo = repo_url.removeprefix("https://github.com/").rstrip("/")

        resource_ref = ref or "default"

        resource_uri = (
            f"repo://file/"
            f"{quote(repo, safe='')}/"
            f"{quote(resource_ref, safe='')}/"
            f"{quote(path, safe='')}"
        )

        return await self.session.read_resource(resource_uri)