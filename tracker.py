import json
import os
import re
from datetime import datetime, timezone
import requests

WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL")
USERNAMES = ["gabbrill0", "flyingfortress142", "xhaesz"]
USER_SET = {u.lower() for u in USERNAMES}

STATE_FILE = "last_seen.json"
RATINGS_FILE = "ratings.json"

DRAW_RESULTS = {
    "agreed",
    "repetition",
    "stalemate",
    "insufficient",
    "50move",
    "timevsinsufficient",
}

HEADERS = {
    "User-Agent": "DiscordChessTracker/2.3 (GitHub Actions)"
}


def load_json(path, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def get_latest_game(username):
    now = datetime.now(timezone.utc)
    url = f"https://api.chess.com/pub/player/{username}/games/{now.year}/{now.month:02d}"
    resp = requests.get(url, headers=HEADERS, timeout=15)
    if resp.status_code != 200:
        print(f"[{username}] Failed fetching games: HTTP {resp.status_code}")
        return None
    games = resp.json().get("games", [])
    if not games:
        return None
    return max(games, key=lambda g: g.get("end_time", 0))


def extract_opening(pgn_text):
    if not pgn_text:
        return "—"
    eco_url = re.search(r'\[ECOUrl\s+"https://www\.chess\.com/openings/([^"]+)"\]', pgn_text)
    if eco_url:
        cleaned = eco_url.group(1).replace("-", " ")
        cleaned = re.sub(r"\s+\d+(\.\.\.)?.*$", "", cleaned).strip()
        return cleaned[:60] or "—"
    eco = re.search(r'\[ECO\s+"([^"]+)"\]', pgn_text)
    return f"ECO {eco.group(1)}" if eco else "—"


def extract_move_count(pgn_text):
    if not pgn_text:
        return "—"
    moves = re.findall(r"\b(\d+)\.\s", pgn_text)
    return moves[-1] if moves else "—"


def format_time_control(tc):
    if not tc:
        return "—"
    tc_str = str(tc)
    if "+" in tc_str:
        base, inc = tc_str.split("+", 1)
        if base.isdigit():
            mins = int(base) // 60
            secs = int(base) % 60
            base_display = f"{mins}m" if secs == 0 else f"{mins}m{secs}s"
            return f"{base_display} (+{inc}s)"
    if tc_str.isdigit():
        mins = int(tc_str) // 60
        secs = int(tc_str) % 60
        return f"{mins}m" if secs == 0 else f"{mins}m{secs}s"
    return tc_str


def format_result_code(result_code):
    if not result_code:
        return "unknown"
    return result_code.replace("_", " ")


def build_embed(tracked_user, game, player_stats, ratings):
    white = game["white"]
    black = game["black"]

    is_white = white["username"].lower() == tracked_user.lower()
    me = white if is_white else black
    opp = black if is_white else white

    opp_is_tracked = opp["username"].lower() in USER_SET
    result_code = me.get("result", "unknown")
    result_label = format_result_code(result_code)

    raw_time_class = game.get("time_class")
    rating_key = f"chess_{raw_time_class}" if raw_time_class else None
    format_ratings = ratings.setdefault(tracked_user, {})

    if result_code == "win":
        outcome_label = "🏆 VICTORY"
        color = 0x2ECC71
        player_stats["streak"] = max(1, player_stats.get("streak", 0) + 1)
    elif result_code in DRAW_RESULTS:
        outcome_label = "🤝 DRAW"
        color = 0x95A5A6
        player_stats["streak"] = 0
    else:
        outcome_label = "❌ DEFEAT"
        color = 0xE74C3C
        player_stats["streak"] = 0

    prev_format_rating = format_ratings.get(rating_key) if rating_key else None
    curr_rating = me.get("rating")
    is_rated = bool(game.get("rated", True))

    if isinstance(prev_format_rating, int) and isinstance(curr_rating, int) and is_rated:
        diff = curr_rating - prev_format_rating
        sign = "+" if diff >= 0 else ""
        rating_str = f"**{curr_rating}** (`{sign}{diff}`)"
    elif isinstance(curr_rating, int):
        suffix = " *(unrated)*" if not is_rated else ""
        rating_str = f"**{curr_rating}**{suffix}"
    else:
        rating_str = "—"

    if isinstance(curr_rating, int):
        player_stats["last_rating"] = curr_rating
        if rating_key:
            format_ratings[rating_key] = curr_rating

    accuracies = game.get("accuracies") or {}
    my_acc = accuracies.get("white" if is_white else "black")
    opp_acc = accuracies.get("black" if is_white else "white")
    if isinstance(my_acc, (int, float)) and isinstance(opp_acc, (int, float)):
        acc_str = f"`{my_acc:.1f}%` vs `{opp_acc:.1f}%`"
    else:
        acc_str = "—"

    pgn = game.get("pgn", "")
    opening = extract_opening(pgn)
    moves = extract_move_count(pgn)
    time_class = (raw_time_class or "game").capitalize()
    tc_display = format_time_control(game.get("time_control"))
    game_url = game.get("url", "")

    match_badge = "⚔️ Friendly Match" if opp_is_tracked else f"{time_class} Match"
    streak_line = (
        f"\n🔥 **Win Streak:** `{player_stats['streak']}W`"
        if player_stats.get("streak", 0) >= 2
        else ""
    )

    end_ts = game.get("end_time")
    timestamp_iso = (
        datetime.fromtimestamp(end_ts, tz=timezone.utc).isoformat()
        if end_ts
        else datetime.now(timezone.utc).isoformat()
    )

    opp_result_label = format_result_code(opp.get("result", "—"))
    description = (
        f"**{match_badge}** • `{tc_display}` • Finished via **{result_label}**"
    )

    return {
        "username": "Chess Tracker",
        "embeds": [
            {
                "title": (
                    f"{outcome_label}  |  {me['username']} ({'White' if is_white else 'Black'}) "
                    f"vs {opp['username']} ({'Black' if is_white else 'White'})"
                ),
                "description": description,
                "url": game_url,
                "color": color,
                "fields": [
                    {
                        "name": "⏱️ Format",
                        "value": f"**{time_class}**\n`{tc_display}`",
                        "inline": True,
                    },
                    {
                        "name": "♟️ Opening",
                        "value": f"{opening}\n`{moves}` moves",
                        "inline": True,
                    },
                    {
                        "name": "🎯 Accuracy",
                        "value": acc_str,
                        "inline": True,
                    },
                    {
                        "name": f"🟢 {me['username']} ({'W' if is_white else 'B'})",
                        "value": f"Rating: {rating_str}\nResult: `{result_label}`{streak_line}",
                        "inline": True,
                    },
                    {
                        "name": f"🔴 {opp['username']} ({'B' if is_white else 'W'})",
                        "value": f"Rating: **{opp.get('rating', '—')}**\nResult: `{opp_result_label}`",
                        "inline": True,
                    },
                ],
                "footer": {
                    "text": "Chess.com Match Alert"
                },
                "timestamp": timestamp_iso,
            }
        ],
    }


def send_webhook(payload):
    resp = requests.post(WEBHOOK_URL, json=payload, timeout=15)
    if resp.status_code not in (200, 204):
        print(f"Webhook failed ({resp.status_code}): {resp.text}")
        return False
    return True


def update_rating_file(ratings, user, game, me):
    time_class = game.get("time_class")
    curr_rating = me.get("rating")
    if not time_class or not isinstance(curr_rating, int):
        return False

    key = f"chess_{time_class}"
    user_ratings = dict(ratings.get(user, {}))
    if user_ratings.get(key) != curr_rating:
        user_ratings[key] = curr_rating
        ratings[user] = user_ratings
        return True
    return False


def main():
    if not WEBHOOK_URL:
        raise ValueError("Missing DISCORD_WEBHOOK_URL environment variable.")

    state = load_json(STATE_FILE, {})
    ratings = load_json(RATINGS_FILE, {})

    last_games = dict(state.get("last_games", {}))
    player_stats = {
        k: dict(v) for k, v in state.get("player_stats", {}).items()
    }
    posted_urls = list(state.get("posted_urls", []))

    first_run = not bool(last_games)
    state_changed = False
    ratings_changed = False

    for user in USERNAMES:
        game = get_latest_game(user)
        if not game:
            continue

        game_url = game.get("url")
        if not game_url:
            continue

        white = game["white"]
        black = game["black"]
        me = white if white["username"].lower() == user.lower() else black

        if last_games.get(user) != game_url:
            last_games[user] = game_url
            state_changed = True

            u_stats = dict(player_stats.get(user, {"streak": 0, "last_rating": None}))

            if not first_run and game_url not in posted_urls:
                payload = build_embed(user, game, u_stats, ratings)
                if send_webhook(payload):
                    posted_urls.append(game_url)
                    print(f"[{user}] Posted new game: {game_url}")
            else:
                if isinstance(me.get("rating"), int):
                    u_stats["last_rating"] = me["rating"]
                if game_url not in posted_urls:
                    posted_urls.append(game_url)
                print(f"[{user}] Baseline recorded: {game_url}")

            if update_rating_file(ratings, user, game, me):
                ratings_changed = True

            player_stats[user] = u_stats
        else:
            print(f"[{user}] No new game (latest is still {game_url})")

    trimmed_urls = posted_urls[-25:]
    if trimmed_urls != state.get("posted_urls", []):
        state_changed = True

    state["last_games"] = last_games
    state["player_stats"] = player_stats
    state["posted_urls"] = trimmed_urls

    if state_changed or first_run:
        save_json(STATE_FILE, state)
        print("Saved last_seen.json")
    else:
        print("last_seen.json unchanged.")

    if ratings_changed:
        save_json(RATINGS_FILE, ratings)
        print("Saved ratings.json")
    else:
        print("ratings.json unchanged.")


if __name__ == "__main__":
    main()
