import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List

DATA_DIR = Path.home() / ".dragon_print_studio"
PROFILES_FILE = DATA_DIR / "profiles.json"
HISTORY_FILE = DATA_DIR / "history.json"

DEFAULT_PROFILES: Dict[str, dict] = {
    "Brouillon recto A4": {
        "paper": "A4",
        "landscape": False,
        "duplex": "Recto simple",
        "color_mode": "Niveaux de gris",
        "grid": "1x1",
        "copyright_enabled": False,
    },
    "Planche Photo 2x2 + Copyright": {
        "paper": "A4",
        "landscape": False,
        "duplex": "Recto simple",
        "color_mode": "Couleur",
        "grid": "2x2",
        "copyright_enabled": True,
    },
    "Photo Identité (35x45 mm)": {
        "paper": "A4",
        "landscape": False,
        "duplex": "Recto simple",
        "color_mode": "Couleur",
        "grid": "ID_35x45",
        "copyright_enabled": False,
    },
    "Carte Postale (105x148 mm)": {
        "paper": "Carte postale",
        "landscape": True,
        "duplex": "Recto simple",
        "color_mode": "Couleur",
        "grid": "1x1",
        "copyright_enabled": True,
    },
    "Enveloppe DL (110x220 mm)": {
        "paper": "Enveloppe DL",
        "landscape": True,
        "duplex": "Recto simple",
        "color_mode": "Couleur",
        "grid": "1x1",
        "copyright_enabled": False,
    },
}


def load_profiles() -> Dict[str, dict]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not PROFILES_FILE.exists():
        PROFILES_FILE.write_text(json.dumps(DEFAULT_PROFILES, indent=2, ensure_ascii=False), encoding="utf-8")
        return dict(DEFAULT_PROFILES)
    try:
        return json.loads(PROFILES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return dict(DEFAULT_PROFILES)


def save_profile(name: str, data: dict) -> Dict[str, dict]:
    profiles = load_profiles()
    profiles[name] = data
    PROFILES_FILE.write_text(json.dumps(profiles, indent=2, ensure_ascii=False), encoding="utf-8")
    return profiles


def append_history(action: str, detail: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    items: List[dict] = []
    if HISTORY_FILE.exists():
        try:
            items = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            items = []
    items.insert(0, {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "action": action,
        "detail": detail,
    })
    HISTORY_FILE.write_text(json.dumps(items[:200], indent=2, ensure_ascii=False), encoding="utf-8")


def load_history() -> List[dict]:
    if not HISTORY_FILE.exists():
        return []
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []
