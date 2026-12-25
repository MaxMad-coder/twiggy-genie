"""Conversation-state stores. DBStore (production web app) persists to PostgreSQL; MemoryStore is used by the
evaluation harness so it needs NO database or JWT secret — only the public API/MCP URLs."""
import uuid
from types import SimpleNamespace
from . import state as st


class DBStore:
    def load(self, user_id, conversation_id):
        from ..core.db import SessionLocal
        from ..models import User
        with SessionLocal() as db:
            user = db.get(User, user_id)
            conv = st.get_or_create(db, user_id, conversation_id)
            return user, conv.id, dict(conv.state or {}), st.history(conv)

    def save(self, conv_id, state, user_text, reply, trace):
        from ..core.db import SessionLocal
        from ..models import Conversation, Message
        with SessionLocal() as db:
            conv = db.get(Conversation, conv_id)
            conv.state = dict(state)
            db.add(Message(conversation_id=conv_id, role="user", content=user_text))
            db.add(Message(conversation_id=conv_id, role="assistant", content=reply, tool_trace=trace))
            db.commit()


class MemoryStore:
    def __init__(self, profile: dict):
        self.user = SimpleNamespace(diet=profile["diet"], allergens=profile.get("allergens", []), city=profile["city"],
                                    default_budget=profile.get("budget"))
        self.convs: dict[str, dict] = {}

    def load(self, user_id, conversation_id):
        cid = conversation_id if conversation_id in self.convs else "mem_" + uuid.uuid4().hex[:12]
        c = self.convs.setdefault(cid, {"state": {"turn": 0}, "messages": []})
        return self.user, cid, dict(c["state"]), [dict(m) for m in c["messages"][-st.HISTORY_LIMIT:]]

    def save(self, conv_id, state, user_text, reply, trace):
        c = self.convs[conv_id]
        c["state"] = dict(state)
        c["messages"] += [{"role": "user", "content": user_text}, {"role": "assistant", "content": reply}]
