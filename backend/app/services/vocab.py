"""Canonical vocab + normalisation shared by every entry point."""
from ..core.errors import DomainError

DIETS = ("veg", "nonveg", "eggetarian", "jain")
ALLERGENS = ("dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish")
CITIES = ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")
# approx. city-centre coordinates used as default delivery location
CITY_CENTRES = {
    "Bengaluru": (12.9716, 77.5946), "Mumbai": (19.0760, 72.8777), "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867), "Chennai": (13.0827, 80.2707), "Pune": (18.5204, 73.8567),
}
_DIET_ALIASES = {"vegetarian": "veg", "non-veg": "nonveg", "non_veg": "nonveg", "nonvegetarian": "nonveg",
                 "non-vegetarian": "nonveg", "egg": "eggetarian", "eggitarian": "eggetarian"}
_ALLERGEN_ALIASES = {"peanuts": "peanut", "tree nut": "tree_nut", "tree-nut": "tree_nut", "treenut": "tree_nut",
                     "tree nuts": "tree_nut", "tree_nuts": "tree_nut", "nuts": "tree_nut", "eggs": "egg",
                     "milk": "dairy", "lactose": "dairy", "wheat": "gluten", "soya": "soy", "shellfish": "shellfish",
                     "prawn": "shellfish", "prawns": "shellfish", "seafood": "shellfish"}


def norm_diet(v: str) -> str:
    k = (v or "").strip().lower()
    k = _DIET_ALIASES.get(k, k)
    if k not in DIETS:
        raise DomainError("invalid_diet", f"diet must be one of {list(DIETS)}")
    return k


def norm_allergens(vals) -> list[str]:
    out = set()
    for a in vals or []:
        k = str(a).strip().lower()
        k = _ALLERGEN_ALIASES.get(k, k)
        if k not in ALLERGENS:
            raise DomainError("invalid_allergen", f"unknown allergen '{a}'. Allowed: {list(ALLERGENS)}")
        out.add(k)
    return sorted(out)


def norm_city(v: str) -> str:
    for c in CITIES:
        if (v or "").strip().lower() == c.lower() or (c == "Bengaluru" and (v or "").strip().lower() == "bangalore"):
            return c
    raise DomainError("invalid_city", f"city must be one of {list(CITIES)}")
