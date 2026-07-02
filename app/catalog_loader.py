import json
import os

_CATALOG_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "shl_product_catalog.json")

with open(_CATALOG_PATH, "r", encoding="utf-8") as f:
    CATALOG = json.load(f)

def get_catalog():
    return CATALOG