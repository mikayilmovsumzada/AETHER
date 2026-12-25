"""The person's own agents: a name, a master folder and a folder in it, a model and standing instructions, kept in data/agents.json."""
import json
import os
import threading
from pathlib import Path
from uuid import uuid4

FIELDS = {"name": 40, "provider": 40, "model": 80, "effort": 20, "folder": 200, "mode": 10, "note": 4000}  # and their longest text
MOST = 30


class Cards:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()

    def all(self):
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(found, list):
            return []
        return [c for c in found if isinstance(c, dict) and all(isinstance(c.get(k), str) for k in ("id", "root", *FIELDS))]

    def settle(self, root):
        """Cards from before the master folder could be changed belong to the one that is open."""
        with self.lock:
            try:
                found = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return
            if isinstance(found, list) and any(isinstance(c, dict) and "root" not in c for c in found):
                self.store([{"root": root, **c} if isinstance(c, dict) else c for c in found])

    def save(self, card):
        """Adds a card, or replaces the one with the same id. None: there is no such card, or no room for one more."""
        with self.lock:
            cards = self.all()
            if card.get("id"):
                place = next((n for n, c in enumerate(cards) if c["id"] == card["id"]), None)
                if place is None:
                    return None
                cards[place] = card
            elif len(cards) >= MOST:
                return None
            else:
                card = {**card, "id": uuid4().hex}
                cards.append(card)
            self.store(cards)
            return card

    def remove(self, card_id):
        with self.lock:
            cards = self.all()
            left = [c for c in cards if c["id"] != card_id]
            if len(left) == len(cards):
                return False
            self.store(left)
            return True

    def store(self, cards):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = self.path.with_suffix(".tmp")
        new.write_text(json.dumps(cards, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(new, self.path)
