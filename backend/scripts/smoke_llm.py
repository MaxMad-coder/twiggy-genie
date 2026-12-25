"""One-call check that GEMINI_API_KEY + model work and function calling round-trips. Run before the eval."""
import asyncio, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.agent.llm import GeminiLLM

async def main():
    llm = GeminiLLM()
    tools = [{"name": "get_menu", "description": "menu of restaurant", "schema": {"type": "object", "properties": {"restaurant_id": {"type": "string"}}, "required": ["restaurant_id"]}}]
    convo = llm.start([], "Show me the menu of R001")
    async for ev in llm.step(convo, "You are a helper. Use tools.", tools):
        print(ev)

asyncio.run(main())
