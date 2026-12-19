import json
import os
import requests
from datetime import datetime, timezone

PLAYERS = ["GabBrill0", "FlyingFortress142", "xhaesz"]
STATE_FILE = "ratings.json"
WEBHOOK_URL = os.environ["DISCORD_WEBHOOK"]
HEADERS = {"User-Agent": "DiscordChessTracker/4.0"}

if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r") as f:
        old_ratings = json.load(f)
else:
    old_ratings = {}

dot = chr(46)
host = f"api{dot}chess{dot}com"
web_host = f"www{dot}chess{dot}com"


def get_tier(rating):
    if rating >= 2000:
        return "👑 Master"
    elif rating >= 1600:
        return "🔥 Expert"
    elif rating >= 1200:
        return "🛡️ Tactician"
    elif rating >= 800:
        return "⚔️ Challenger"
    return "🌱 Rising"


def make_win_bar(win_pct):
    filled = round(win_pct / 10)
    return "🟩" * filled + "⬛" * (10 - filled)


# 1. Fetch all players' stats & avatars first
player_cache = {}
for user in PLAYERS:
    u = user.lower()
    stats_res = requests.get(f"https://{host}/pub/player/{u}/stats", headers=HEADERS)
    if stats_res.status_code != 200:
        continue
    profile_res = requests.get(f"https://{host}/pub/player/{u}", headers=HEADERS)
    avatar = profile_res.json().get("avatar", "") if profile_res.status_code == 200 else ""
    player_cache[u] = {
        "display": user,
        "stats": stats_res.json(),
        "avatar": avatar,
    }

# 2. Calculate live club rankings per time control
modes = [("chess_rapid", "Rapid ⏱️"), ("chess_blitz", "Blitz ⚡"), ("chess_bullet", "Bullet 🔫")]
club_ranks = {m[0]: {} for m in modes}

for mode, _ in modes:
    leaderboard = []
    for u, pdata in player_cache.items():
        r = pdata["stats"].get(mode, {}).get("last", {}).get("rating")
        if r:
            leaderboard.append((r, u))
    leaderboard.sort(reverse=True)
    total = len(leaderboard)
    for idx, (_, u) in enumerate(leaderboard, start=1):
        medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(idx, "🏅")
        club_ranks[mode][u] = f"{medal} **#{idx}** of {total}"

# 3. Build rich esports-style embed cards
new_ratings = {}
embeds = []

for u, pdata in player_cache.items():
    user = pdata["display"]
    data = pdata["stats"]
    avatar = pdata["avatar"]
    profile_url = f"https://{web_host}/member/{u}"
    new_ratings[u] = {}

    for mode, label in modes:
        mode_data = data.get(mode, {})
        rating = mode_data.get("last", {}).get("rating")
        if not rating:
            continue

        new_ratings[u][mode] = rating
        prev = old_ratings.get(u, {}).get(mode)

        best = mode_data.get("best", {}).get("rating", rating)
        rec = mode_data.get("record", {})
        w, l, d = rec.get("win", 0), rec.get("loss", 0), rec.get("draw", 0)
        total_games = w + l + d
        win_pct = (w / total_games * 100) if total_games > 0 else 0.0
        win_bar = make_win_bar(win_pct)
        rank_text = club_ranks[mode].get(u, "—")
        tier_text = get_tier(rating)

        if prev is None:
            color = 0x81B64C
            title = f"{label}  •  {tier_text}"
            desc = f"📡 **Tracking initialized** for **{user}**"
            rating_val = f"**{rating}**"
        elif rating != prev:
            diff = rating - prev
            sign = "+" if diff > 0 else ""
            color = 0x2ECC71 if diff > 0 else 0xE74C3C
            emoji = "📈" if diff > 0 else "📉"
            status = "Rating Gained!" if diff > 0 else "Rating Dropped"
            title = f"{emoji} {label}  •  {tier_text}"
            desc = f"**{status}** (`{sign}{diff}` pts)"
            rating_val = f"{prev} → **{rating}**"
        else:
            continue

        author_obj = {"name": user, "url": profile_url}
        if avatar:
            author_obj["icon_url"] = avatar

        embed = {
            "author": author_obj,
            "title": title,
            "url": profile_url,
            "description": desc,
            "color": color,
            "fields": [
                {"name": "Rating", "value": rating_val, "inline": True},
                {"name": "Club Rank", "value": rank_text, "inline": True},
                {"name": "All-Time Peak", "value": f"🏆 **{best}**", "inline": True},
                {"name": "Win Rate", "value": f"🎯 **{win_pct:.1f}%**", "inline": True},
                {"name": "Record", "value": f"**{w}**W · **{l}**L · **{d}**D", "inline": True},
                {"name": "Performance", "value": win_bar, "inline": True},
            ],
            "footer": {"text": "Andromeda Chess Club (ACC) • Live Rating Feed"},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if avatar:
            embed["thumbnail"] = {"url": avatar}
        embeds.append(embed)

with open(STATE_FILE, "w") as f:
    json.dump(new_ratings, f, indent=2)

for i in range(0, len(embeds), 10):
    requests.post(WEBHOOK_URL, json={"embeds": embeds[i:i+10]})
