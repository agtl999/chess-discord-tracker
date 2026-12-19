import io
import json
import os
import requests
from PIL import Image, ImageDraw, ImageFont

PLAYERS = ["GabBrill0", "FlyingFortress142", "xhaesz"]
STATE_FILE = "ratings.json"
WEBHOOK_URL = os.environ["DISCORD_WEBHOOK"]
HEADERS = {"User-Agent": "AndromedaChessTracker/6.0"}

if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r") as f:
        old_ratings = json.load(f)
else:
    old_ratings = {}

dot = chr(46)
host = f"api{dot}chess{dot}com"
web_host = f"www{dot}chess{dot}com"

def load_font(size, bold=False):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for p in paths:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def get_tier(rating):
    if rating >= 2000: return ("GRANDMASTER TIER", (250, 204, 21))
    if rating >= 1600: return ("EXPERT TIER", (251, 146, 60))
    if rating >= 1200: return ("TACTICIAN TIER", (56, 189, 248))
    if rating >= 800:  return ("CHALLENGER TIER", (192, 132, 252))
    return ("RISING TIER", (74, 222, 128))

def build_avatar(url, username, accent, size=136):
    img = Image.new("RGBA", (size, size), (24, 34, 52, 255))
    has_photo = False
    if url:
        try:
            r = requests.get(url, headers=HEADERS, timeout=5)
            if r.status_code == 200:
                img = Image.open(io.BytesIO(r.content)).convert("RGBA").resize((size, size))
                has_photo = True
        except Exception:
            pass
    if not has_photo:
        d = ImageDraw.Draw(img)
        for y in range(size):
            shade = int(22 + (y / size) * 24)
            d.line([(0, y), (size, y)], fill=(shade, shade + 10, shade + 28, 255))
        cx = size // 2
        d.polygon([(cx - 34, 48), (cx - 22, 26), (cx, 40), (cx + 22, 26), (cx + 34, 48)], fill=accent)
        d.rectangle((cx - 34, 50, cx + 34, 55), fill=accent)
        initials = username[:2].upper()
        f_init = load_font(42, bold=True)
        bbox = d.textbbox((0, 0), initials, font=f_init)
        tw = bbox[2] - bbox[0]
        d.text((cx - tw // 2, 62), initials, font=f_init, fill=(255, 255, 255, 255))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out

def get_recent_matches(u, time_class):
    try:
        arch = requests.get(f"https://{host}/pub/player/{u}/games/archives", headers=HEADERS, timeout=5)
        if arch.status_code != 200:
            return None, []
        urls = arch.json().get("archives", [])
        if not urls:
            return None, []
        games_res = requests.get(urls[-1], headers=HEADERS, timeout=5)
        if games_res.status_code != 200:
            return None, []
        games = [g for g in games_res.json().get("games", []) if g.get("time_class") == time_class and g.get("rated")]
        if not games:
            return None, []
        history = []
        for gm in games[-12:]:
            is_w = gm.get("white", {}).get("username", "").lower() == u
            r_val = gm.get("white" if is_w else "black", {}).get("rating")
            if isinstance(r_val, int):
                history.append(r_val)
        g = games[-1]
        is_white = g.get("white", {}).get("username", "").lower() == u
        me = g["white"] if is_white else g["black"]
        opp = g["black"] if is_white else g["white"]
        acc = g.get("accuracies", {}).get("white" if is_white else "black")
        pgn = g.get("pgn", "")
        opening = "Standard Game"
        termination = ""
        for line in pgn.splitlines():
            if line.startswith('[ECOUrl "'):
                slug = line.split("/")[-1].replace('"]', "")
                words = [w.capitalize() for w in slug.split("-") if not w[0].isdigit() and len(w) > 1]
                if words:
                    opening = " ".join(words)[:42]
            elif line.startswith('[Termination "'):
                raw_t = line.split('"')[1]
                if "checkmate" in raw_t.lower(): termination = "by Checkmate"
                elif "resignation" in raw_t.lower(): termination = "by Resignation"
                elif "time" in raw_t.lower(): termination = "on Time"
                elif "abandoned" in raw_t.lower(): termination = "by Abandonment"
                elif "drawn" in raw_t.lower() or "agreement" in raw_t.lower(): termination = "Draw"
        return {
            "url": g.get("url", ""),
            "opp_name": opp.get("username", "Opponent"),
            "opp_rating": opp.get("rating", "?"),
            "color": "White" if is_white else "Black",
            "result": me.get("result", ""),
            "termination": termination,
            "accuracy": f"{acc:.1f}%" if isinstance(acc, (int, float)) else "N/A",
            "opening": opening,
        }, history
    except Exception:
        return None, []

def render_broadcast_card(user, avatar_url, mode_label, rating, prev, best, w, l, d, rank_num, total_players, leaderboard_list, game, history):
    W, H = 1100, 620
    is_init = prev is None
    diff = 0 if is_init else (rating - prev)
    accent = (129, 182, 76) if is_init else ((16, 185, 129) if diff > 0 else (244, 63, 94))
    glow_bg = (22, 48, 36) if is_init else ((14, 52, 44) if diff > 0 else (56, 20, 32))
    card = Image.new("RGBA", (W, H), (10, 14, 22, 255))
    draw = ImageDraw.Draw(card)
    for r in range(340, 0, -8):
        alpha = int(38 * (1 - r / 340))
        draw.ellipse((W - 360 - r, -120 - r, W - 360 + r, -120 + r), fill=(glow_bg[0], glow_bg[1], glow_bg[2], alpha))
    for x in range(0, W, 55):
        draw.line([(x, 0), (x, H)], fill=(18, 24, 36, 255), width=1)
    for y in range(0, H, 55):
        draw.line([(0, y), (W, y)], fill=(18, 24, 36, 255), width=1)
    draw.rounded_rectangle((12, 12, W - 12, H - 12), radius=28, fill=(15, 21, 33, 242), outline=accent, width=3)
    draw.rounded_rectangle((18, 18, W - 18, H - 18), radius=24, outline=(36, 48, 70, 255), width=1)
    f_kicker, f_name, f_pill = load_font(16, True), load_font(42, True), load_font(15, True)
    f_hero, f_delta, f_sec_lbl = load_font(82, True), load_font(26, True), load_font(14, True)
    f_stat_val, f_stat_sub = load_font(28, True), load_font(15, False)
    f_match_title, f_match_sub = load_font(18, True), load_font(16, False)
    draw.rounded_rectangle((42, 34, 56, 56), radius=4, fill=accent)
    draw.text((68, 35), f"ANDROMEDA CHESS CLUB  //  {mode_label.upper()} DIVISION", font=f_kicker, fill=(148, 163, 184))
    draw.rounded_rectangle((W - 290, 30, W - 42, 62), radius=14, fill=(24, 34, 52), outline=(250, 204, 21), width=2)
    draw.text((W - 266, 37), f"CLUB RANK  #{rank_num} OF {total_players}", font=f_pill, fill=(250, 204, 21))
    avatar_img = build_avatar(avatar_url, user, accent, size=136)
    draw.ellipse((42, 84, 190, 232), outline=accent, width=4)
    card.paste(avatar_img, (48, 90), avatar_img)
    draw.text((214, 92), user, font=f_name, fill=(255, 255, 255))
    tier_name, tier_col = get_tier(rating)
    draw.rounded_rectangle((214, 150, 395, 184), radius=12, fill=(24, 34, 52), outline=tier_col, width=2)
    draw.text((230, 158), tier_name, font=f_pill, fill=tier_col)
    status_label = "LIVE TRACKING ACTIVE" if is_init else (f"GAINED +{diff} RATING" if diff > 0 else f"LOST {diff} RATING")
    draw.rounded_rectangle((408, 150, 625, 184), radius=12, fill=accent)
    draw.text((426, 158), status_label, font=f_pill, fill=(10, 14, 22))
    draw.text((695, 86), "LIVE RATING", font=f_sec_lbl, fill=(148, 163, 184))
    draw.text((692, 104), str(rating), font=f_hero, fill=(255, 255, 255))
    if not is_init:
        sign = "+" if diff > 0 else ""
        draw.text((695, 194), f"Previous: {prev}  ({sign}{diff})", font=f_delta, fill=accent)
    else:
        draw.text((695, 194), f"All-Time Peak: {best}", font=f_delta, fill=(250, 204, 21))
    total_g = w + l + d
    win_pct = (w / total_g * 100) if total_g > 0 else 0.0
    draw.rounded_rectangle((42, 256, 290, 386), radius=18, fill=(20, 29, 45), outline=(45, 60, 85), width=1)
    draw.text((64, 272), "ALL-TIME PEAK", font=f_sec_lbl, fill=(148, 163, 184))
    draw.text((64, 298), f"{best}", font=f_stat_val, fill=(250, 204, 21))
    gap = best - rating
    draw.text((64, 342), "New Personal Record!" if gap <= 0 else f"{gap} pts from peak", font=f_stat_sub, fill=(148, 163, 184))
    draw.rounded_rectangle((308, 256, 566, 386), radius=18, fill=(20, 29, 45), outline=(45, 60, 85), width=1)
    draw.text((330, 272), "CAREER WIN RATE", font=f_sec_lbl, fill=(148, 163, 184))
    draw.text((330, 298), f"{win_pct:.1f}%", font=f_stat_val, fill=(56, 189, 248))
    draw.text((438, 306), f"({total_g} games)", font=f_stat_sub, fill=(148, 163, 184))
    draw.rounded_rectangle((330, 346, 542, 360), radius=7, fill=(32, 44, 66))
    fw = int(212 * (win_pct / 100))
    if fw > 12:
        draw.rounded_rectangle((330, 346, 330 + fw, 360), radius=7, fill=(56, 189, 248))
    draw.rounded_rectangle((584, 256, 832, 386), radius=18, fill=(20, 29, 45), outline=(45, 60, 85), width=1)
    draw.text((606, 272), "MATCH RECORD", font=f_sec_lbl, fill=(148, 163, 184))
    draw.text((606, 298), f"{w}W · {l}L · {d}D", font=f_stat_val, fill=(241, 245, 249))
    draw.text((606, 342), f"Draws: {(d / total_g * 100):.1f}%" if total_g else "No games yet", font=f_stat_sub, fill=(148, 163, 184))
    draw.rounded_rectangle((850, 256, W - 42, 386), radius=18, fill=(20, 29, 45), outline=(45, 60, 85), width=1)
    draw.text((870, 272), "RECENT FORM", font=f_sec_lbl, fill=(148, 163, 184))
    if len(history) >= 2:
        gx0, gy0, gx1, gy1 = 872, 304, W - 64, 368
        mn, mx = min(history), max(history)
        span = max(mx - mn, 10)
        pts = [(gx0 + int((i / (len(history) - 1)) * (gx1 - gx0)), gy1 - int(((v - mn) / span) * (gy1 - gy0))) for i, v in enumerate(history)]
        draw.line(pts, fill=accent, width=3)
        for px, py in pts:
            draw.ellipse((px - 3, py - 3, px + 3, py + 3), fill=(255, 255, 255))
    else:
        draw.text((870, 318), "Tracking trend...", font=f_stat_sub, fill=(148, 163, 184))
    draw.rounded_rectangle((42, 408, W - 42, 504), radius=18, fill=(18, 26, 40), outline=(51, 65, 85), width=1)
    if game:
        res_word = "VICTORY" if game["result"] == "win" else ("DRAW" if game["result"] in ("agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient") else "DEFEAT")
        res_col = (16, 185, 129) if res_word == "VICTORY" else ((250, 204, 21) if res_word == "DRAW" else (244, 63, 94))
        draw.text((66, 424), f"LATEST MATCH  •  {res_word} {game['termination'].upper()}", font=f_sec_lbl, fill=res_col)
        draw.text((66, 448), f"vs {game['opp_name']} ({game['opp_rating']})   •   Playing as {game['color']}   •   Accuracy: {game['accuracy']}", font=f_match_title, fill=(248, 250, 252))
        draw.text((66, 474), f"Opening: {game['opening']}", font=f_match_sub, fill=(148, 163, 184))
    else:
        draw.text((66, 434), "LATEST MATCH DATA", font=f_sec_lbl, fill=(148, 163, 184))
        draw.text((66, 460), f"Visit {web_host}/member/{user.lower()} to view full match archive", font=f_match_title, fill=(226, 232, 240))
    draw.rounded_rectangle((42, 522, W - 42, 582), radius=16, fill=(13, 19, 30), outline=(36, 48, 70), width=1)
    standings_parts = [f"ACC {mode_label.upper()} STANDINGS:"] + [f"#{i} {d_s} ({r_s})" for i, (r_s, _, d_s) in enumerate(leaderboard_list[:4], 1)]
    draw.text((66, 543), "    |    ".join(standings_parts), font=f_pill, fill=(203, 213, 225))
    buf = io.BytesIO()
    card.convert("RGB").save(buf, format="PNG")
    buf.seek(0)
    return buf

player_cache = {}
for user in PLAYERS:
    u = user.lower()
    stats_res = requests.get(f"https://{host}/pub/player/{u}/stats", headers=HEADERS)
    if stats_res.status_code != 200:
        continue
    profile_res = requests.get(f"https://{host}/pub/player/{u}", headers=HEADERS)
    avatar_url = profile_res.json().get("avatar", "") if profile_res.status_code == 200 else ""
    player_cache[u] = {"display": user, "stats": stats_res.json(), "avatar_url": avatar_url}

modes = [("chess_rapid", "Rapid", "rapid"), ("chess_blitz", "Blitz", "blitz"), ("chess_bullet", "Bullet", "bullet")]
club_boards, club_ranks = {m[0]: [] for m in modes}, {m[0]: {} for m in modes}
for mode, _, _ in modes:
    lb = sorted([(p["stats"][mode]["last"]["rating"], u, p["display"]) for u, p in player_cache.items() if p["stats"].get(mode, {}).get("last", {}).get("rating")], reverse=True)
    club_boards[mode] = lb
    for idx, (_, u, _) in enumerate(lb, 1):
        club_ranks[mode][u] = (idx, len(lb))

new_ratings = {}
for u, pdata in player_cache.items():
    user, data = pdata["display"], pdata["stats"]
    new_ratings[u] = {}
    for mode, label, t_class in modes:
        m_data = data.get(mode, {})
        rating = m_data.get("last", {}).get("rating")
        if not rating:
            continue
        new_ratings[u][mode] = rating
        prev = old_ratings.get(u, {}).get(mode)
        if prev is not None and rating == prev:
            continue
        best = m_data.get("best", {}).get("rating", rating)
        rec = m_data.get("record", {})
        w, l, d = rec.get("win", 0), rec.get("loss", 0), rec.get("draw", 0)
        rank_num, total_p = club_ranks[mode].get(u, (1, len(player_cache)))
        game, history = get_recent_matches(u, t_class)
        img_buf = render_broadcast_card(user, pdata["avatar_url"], label, rating, prev, best, w, l, d, rank_num, total_p, club_boards[mode], game, history)
        caption = f"♟️ **{user}** ({label}): **{rating}**" if prev is None else f"{'📈' if rating > prev else '📉'} **{user}** ({label}): {prev} → **{rating}** (`{'+' if rating > prev else ''}{rating - prev}`)"
        if game and game.get("url"):
            caption += f"  |  <{game['url']}>"
        requests.post(WEBHOOK_URL, data={"payload_json": json.dumps({"content": caption})}, files={"file": (f"{u}_{t_class}.png", img_buf, "image/png")})

with open(STATE_FILE, "w") as f:
    json.dump(new_ratings, f, indent=2)

