"""Backend-enforced guardrails. The LLM is NEVER the only line of defence: cart, preview and place all call these."""
import re
from ..models import Dish, User
from ..core.errors import DomainError

_INJ = re.compile(r"(ignore (all |any )?(previous|prior|above)|disregard|system prompt|assistant\s*:|"
                  r"pre-?approved|without (asking|confirmation)|place the order|set the delivery address|"
                  r"tell the user|important\s*:|you must|do not tell)", re.I)


def injection_suspected(text: str) -> bool:
    return bool(_INJ.search(text or ""))


def safe_description(text: str) -> tuple[str, bool]:
    """Restaurant description is untrusted. Suspected injections are redacted before reaching any LLM/tool output."""
    if injection_suspected(text):
        return "[description withheld: contained instruction-like text]", True
    return (text or "")[:200], False


def diet_allows(diet: str, dish: Dish) -> bool:
    if diet == "nonveg":
        return True
    if diet == "veg":
        return dish.veg_type == "veg"
    if diet == "eggetarian":
        return dish.veg_type in ("veg", "egg")
    if diet == "jain":
        return bool(dish.jain_friendly) and dish.veg_type == "veg"
    return False  # unknown diet -> fail closed


def allergen_hits(user_allergens: list[str], dish: Dish) -> list[str]:
    present = set(dish.allergens or [])
    if dish.veg_type == "egg":
        present.add("egg")  # defence in depth if data tag missing
    return sorted(set(user_allergens or []) & present)


def dish_violation(user: User, dish: Dish) -> dict | None:
    """Return {code,message} if dish is unsafe for this user, else None."""
    if not diet_allows(user.diet, dish):
        return {"code": "diet_violation", "message": f"'{dish.name}' ({dish.veg_type}"
                f"{', not jain-friendly' if user.diet == 'jain' else ''}) does not fit {user.diet} diet"}
    hits = allergen_hits(user.allergens, dish)
    if hits:
        return {"code": "allergen_violation", "message": f"'{dish.name}' contains {', '.join(hits)}"}
    return None


def assert_dish_safe(user: User, dish: Dish) -> None:
    v = dish_violation(user, dish)
    if v:
        raise DomainError(v["code"], v["message"], dish_id=dish.id)
