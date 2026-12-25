"""Conversation state lives in the DB (conversations.state) — independent of the LLM prompt/history."""
import uuid
from sqlalchemy.orm import Session
from ..models import Conversation, Message

HISTORY_LIMIT = 20


def get_or_create(db: Session, user_id: int, conversation_id: str | None) -> Conversation:
    if conversation_id:
        c = db.get(Conversation, conversation_id)
        if c and c.user_id == user_id:
            return c
    c = Conversation(id="cv_" + uuid.uuid4().hex[:20], user_id=user_id, state={"turn": 0})
    db.add(c)
    db.commit()
    return c


def history(c: Conversation) -> list[dict]:
    return [{"role": m.role, "content": m.content} for m in c.messages[-HISTORY_LIMIT:]]


def apply_tool_result(state: dict, name: str, args: dict, result: dict) -> None:
    """Update server-side state from a tool outcome."""
    cons = state.setdefault("constraints", {})
    if name == "search_restaurants" and result["ok"]:
        for k in ("max_price", "max_eta_minutes", "min_spice", "cuisine", "query", "min_rating"):
            if args.get(k) is not None:
                cons[k] = args[k]
    if args.get("budget"):
        cons["budget"] = args["budget"]
    if not result["ok"]:
        return
    d = result["data"]
    if name in ("add_to_cart", "view_cart", "preview_order"):
        cart = d.get("cart", d) if isinstance(d, dict) else {}
        if cart:
            state["cart"] = {"restaurant": cart.get("restaurant_name"), "total": cart.get("total"),
                             "items": [(i["dish_id"], i["quantity"]) for i in cart.get("items", [])],
                             "version": cart.get("version")}
    if name == "add_to_cart":
        state.pop("pending", None)  # cart changed -> any earlier preview is stale
    if name == "preview_order":
        state["pending"] = {"confirmation_id": d["confirmation_id"], "total": d["cart"]["total"],
                            "requires_extra": d["requires_extra_confirmation"], "turn": state.get("turn", 0)}
    if name == "place_order":
        state.pop("pending", None)
        state.pop("cart", None)
        state["last_order_id"] = d["order_id"]
    if name == "cancel_order":
        state["last_order_id"] = d["order_id"]
