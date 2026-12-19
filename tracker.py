import json
import os
import requests

PLAYERS = ["GabBrill0", "FlyingFortress142", "xhaesz"]
STATE_FILE = "ratings.json"
WEBHOOK_URL = os.environ["DISCORD_WEBHOOK"]
HEADERS = {"User-Agent": "DiscordChessTracker/1.0"}

if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r") as f:
        old_ratings = json.load(f)
else:
    old_ratings = {}

new_ratings = {}
updates = []
dot = chr(46)
host = f"api{dot}chess{dot}com"

for user in PLAYERS:
    u = user.lower()
    url = f"https://{host}/pub/player/{u}/stats"
    res = requests.get(url, headers=HEADERS)
    if res.status_code != 200:
        continue
    data = res.json()
    new_ratings[u] = {}

    for mode, label in [("chess_rapid", "Rapid"), ("chess_blitz", "Blitz"), ("chess_bullet", "Bullet")]:
        rating = data.get(mode, {}).get("last", {}).get("rating")
        if rating:
            new_ratings[u][mode] = rating
            prev = old_ratings.get(u, {}).get(mode)
            if prev is None:
                updates.append(f"♟️ **{user}** ({label}): **{rating}** (Tracking started)")
            elif rating != prev:
                diff = rating - prev
                sign = "+" if diff > 0 else ""
                emoji = "📈" if diff > 0 else "📉"
                updates.append(f"{emoji} **{user}** ({label}): **{prev} → {rating}** (`{sign}{diff}`)")

with open(STATE_FILE, "w") as f:
    json.dump(new_ratings, f, indent=2)

if updates:
    requests.post(WEBHOOK_URL, json={"content": "\n".join(updates)})
