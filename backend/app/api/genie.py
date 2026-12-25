import json
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from ..agent.llm import GeminiLLM, LLM
from ..agent.loop import public_state, run_turn
from ..agent.tools import InProcessTools
from ..core.config import get_settings
from ..core.db import get_db
from ..models import Conversation, User
from .deps import current_user

router = APIRouter(prefix="/api/genie", tags=["genie"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None


def get_llm() -> LLM:
    if not get_settings().gemini_api_key:
        raise HTTPException(503, "Genie LLM not configured: set GEMINI_API_KEY on the server")
    return GeminiLLM()


@router.post("/chat")
async def chat(body: ChatIn, u: User = Depends(current_user), llm: LLM = Depends(get_llm)):
    tools = InProcessTools(u.id)

    async def gen():
        async for ev in run_turn(user_id=u.id, conversation_id=body.conversation_id, text=body.message, llm=llm, tools=tools):
            yield f"data: {json.dumps(ev, default=str)}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/conversations/{cid}")
def conversation(cid: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(Conversation, cid)
    if not c or c.user_id != u.id:
        raise HTTPException(404, "conversation not found")
    return {"id": c.id, "state": public_state(c.state or {}),
            "messages": [{"role": m.role, "content": m.content, "tool_trace": m.tool_trace} for m in c.messages]}
