import asyncio
from contextlib import AsyncExitStack
from typing import Any

import os
from google import genai
from google.genai import types
from client import MCPClient
from dotenv import load_dotenv
load_dotenv()


class ChatHost:
    def __init__(self):
        self.mcp_clients: list[MCPClient] = [MCPClient("./weather_USA.py"), MCPClient("./weather_Israel.py")]
        self.tool_clients: dict[str, tuple[MCPClient, str]] = {}
        self.clients_connected = False
        self.exit_stack = AsyncExitStack()
        # For Netfree
        self.gemini = genai.Client(
            api_key=os.getenv("GEMINI_API_KEY"),
            http_options=types.HttpOptions(client_args={"verify": False}),
        )        
    async def connect_mcp_clients(self):
        """Connect all configured MCP clients once."""
        if self.clients_connected:
            return

        for client in self.mcp_clients:
            if client.session is None:
                await client.connect_to_server()

        if not self.mcp_clients:
            raise RuntimeError("No MCP clients are connected")

        self.clients_connected = True

    async def get_available_tools(self) -> list[dict[str, Any]]:
        """Collect tools from all MCP clients and map them back to their owner."""
        await self.connect_mcp_clients()
        self.tool_clients = {}
        available_tools: list[dict[str, Any]] = []

        for client in self.mcp_clients:
            if client.session is None:
                print(f"Warning: MCP client {client.client_name} is not connected, skipping")
                continue

            try:
                response = await client.session.list_tools()
                for tool in response.tools:
                    exposed_name = f"{client.client_name}__{tool.name}"
                    if exposed_name in self.tool_clients:
                        raise RuntimeError(f"Duplicate tool name detected: {exposed_name}")

                    self.tool_clients[exposed_name] = (client, tool.name)
                    available_tools.append(
                        types.FunctionDeclaration(
                            name=exposed_name,
                            description=f"[{client.client_name}] {tool.description}",
                            parameters_json_schema=tool.inputSchema,
                        )
                    )
            except Exception as e:
                print(f"Warning: Failed to get tools from {client.client_name}: {str(e)}")
                continue

        if not available_tools:
            raise RuntimeError("No tools available from any MCP client")

        return available_tools

    async def process_query(self, query: str) -> str:
        """Process a query using Gemini and available tools"""
        messages = [types.Content(role="user", parts=[types.Part(text=query)])]
        tools = [types.Tool(function_declarations=await self.get_available_tools())]
        final_text = []

        while True:
            response = self.gemini.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=messages,
                config=types.GenerateContentConfig(tools=tools),
            )
            messages.append(response.candidates[0].content)

            if not response.function_calls:
                final_text.append(response.text or "")
                break

            tool_results = []
            for call in response.function_calls:
                if call.name not in self.tool_clients:
                    raise RuntimeError(f"Unknown tool requested by model: {call.name}")

                client, original_tool_name = self.tool_clients[call.name]
                tool_args = dict(call.args or {})
                result = await client.session.call_tool(original_tool_name, tool_args)
                final_text.append(f"[Calling tool {call.name} with args {tool_args}]")

                text = "\n".join(c.text for c in result.content if c.type == "text")
                tool_results.append(
                    types.Part.from_function_response(name=call.name, response={"result": text})
                )

            messages.append(types.Content(role="user", parts=tool_results))

        return "\n".join(final_text)
    
    
    async def chat_loop(self):
        """Run an interactive chat loop"""
        print("\nMCP Client Started!")
        print("Type your queries or 'quit' to exit.")
        
        while True:
            try:
                query = input("\nQuery: ").strip()
                
                if query.lower() == 'quit':
                    break
                
                response = await self.process_query(query)
                print("\n" + response)
                
            except Exception as e:
                print(f"\nchat_loop Error: {str(e)}")
                
    async def cleanup(self):
        """Clean up resources"""
        for client in reversed(self.mcp_clients):
            await client.cleanup()
        await self.exit_stack.aclose()
        
        
async def main():
    host = ChatHost()
    try:
        await host.chat_loop()
    finally:
        await host.cleanup()
        
if __name__ == "__main__":
    asyncio.run(main())
