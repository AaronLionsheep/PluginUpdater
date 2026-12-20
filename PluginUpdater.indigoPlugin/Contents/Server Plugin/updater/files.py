"""Files the plugin keeps in its data folder."""

import json
import os


def save_json(path: str, data) -> None:
    """Write JSON, replacing the file in one step so a crash can't leave half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = f"{path}.tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(temp, path)
