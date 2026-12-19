import io
import json
import os
import requests
from PIL import Image, ImageDraw, ImageFont

PLAYERS = ["GabBrill0", "FlyingFortress142", "xhaesz"]
STATE_FILE = "ratings.json"
WEBHOOK_URL = os.environ["DISCORD_WEBHOOK"]
HEADERS = {"User-Agent": "AndromedaChessTracker/5.0"}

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
    if rating >= 2000: return ("MASTER", (255, 215, 0))
    if rating >= 1600: return ("EXPERT", (255, 110, 64))
    if rating >= 1200: return ("TACTICIAN", (56, 189, 248))
    if rating >= 800:  return ("CHALLENGER", (167, 139, 250))
    return ("RISING", (74, 222, 128))

def fetch_avatar(url, size=110):
    img = Image.new("RGBA", (size, size), (30, 41, 59, 255))
    if url:
        try:
            r = requests.get(url, headers=HEADERS, timeout=5)
            if r.status_code == 200:
                img = Image.open(io.BytesIO(r.content)).convert("RGBA").resize((size, size))
        except Exception:
            pass
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out

def get_latest_game(u, time_class):
    try:
        arch = requests.get(f"https://{host}/pub/player/{u}/games/archives", headers=HEADERS, timeout=5)
        if arch.status_code != 200:
            return None
        urls = arch.json().get("archives", [])
        if not urls:
            return None
        games_res = requests.get(urls[-1], headers=HEADERS, timeout=5)
        if games_res.status_code != 200:
            return None
        games = [g for g in games_res.json().get("games", []) if g.get("time_class") == time_class and g.get("rated")]
        if not games:
            return None
        g = games[-1]
        is_white = g.get("white", {}).get("username", "").lower() == u
        me = g["white"] if is_white else g["black"]
        opp = g["black"] if is_white else g["white"]
        acc = g.get("accuracies", {}).get("white" if is_white else "black")
        pgn = g.get("pgn", "")
        opening = ""
        for line in pgn.splitlines():
            if line.startswith('[ECOUrl "'):
                slug = line.split("/")[-1].replace('"]', "").replace("-", " ")
                opening = " ".join(w for w in slug.split() if not w[0].isdigit())[:34]
                break
        return {
            "url": g.get("url", ""),
            "opp_name": opp.get("username", "Opponent"),
            "opp_rating": opp.get("rating", "?"),
            "result": me.get("result", ""),
            "accuracy": f"{acc:.1f}%" if isinstance(acc, (int, float)) else None,
            "opening": opening,
        }
    except Exception:
        return None

def render_card(user, mode_label, rating, prev, best, w, l, d, rank_num, total_players, avatar_img, game):
    W, H = 860, 400
    is_init = prev is None
    diff = 0 if is_init else (rating - prev)
    accent = (129, 182, 76) if is_init else ((34, 197, 94) if diff > 0 else (239, 68, 68))

    card = Image.new("RGBA", (W, H), (13, 17, 23, 255))
    draw = ImageDraw.Draw(card)

    for x in range(0, W, 40):
        draw.line([(x, 0), (x, H)], fill=(22, 28, 38, 255), width=1)
    for y in range(0, H, 40):
        draw.line([(0, y), (W, y)], fill=(22, 28, 38, 255), width=1)

    draw.rounded_rectangle((6, 6, W - 6, H - 6), radius=22, fill=(17, 24, 39, 245), outline=accent, width=4)
    draw.rounded_rectangle((18, 22, 28, H - 22), radius=5, fill=accent)

    f_club = load_font(15, bold=True)
    f_name = load_font(34, bold=True)
    f_badge = load_font(15, bold=True)
    f_big = load_font(64, bold=True)
    f_diff = load_font(26, bold=True)
    f_lbl = load_font(14, bold=True)
    f_val = load_font(22, bold=True)
    f_sub = load_font(15, bold=False)

    draw.text((48, 22), f"ANDROMEDA CHESS CLUB  •  {mode_label.upper()}", font=f_club, fill=(148, 163, 184))
    rank_badge = f"CLUB RANK #{rank_num} OF {total_players}"
    draw.rounded_rectangle((W - 235, 18, W - 26, 46), radius=12, fill=(30, 41, 59), outline=(71, 85, 105), width=1)
    draw.text((W - 220, 24), rank_badge, font=f_badge, fill=(250, 204, 21))

    draw.ellipse((46, 62, 164, 180), outline=accent, width=4)
    card.paste(avatar_img, (50, 66), avatar_img)

    draw.text((184, 68), user, font=f_name, fill=(255, 255, 255))
    tier_name, tier_col = get_tier(rating)
    draw.rounded_rectangle((184, 114, 325, 142), radius=10, fill=(30, 41, 59), outline=tier_col, width=2)
    draw.text((198, 120), tier_name, font=f_badge, fill=tier_col)

    status_txt = "TRACKING ACTIVE" if is_init else (f"GAINED +{diff} PTS" if diff > 0 else f"DROPPED {diff} PTS")
    draw.rounded_rectangle((336, 114, 520, 142), radius=10, fill=accent)
    draw.text((350, 120), status_txt, font=f_badge, fill=(10, 15, 25))

    r_str = str(rating)
    draw.text((565, 62), "CURRENT RATING", font=f_lbl, fill=(148, 163, 184))
    draw.text((565, 80), r_str, font=f_big, fill=(255, 255, 255))
    if not is_init:
        sign = "+" if diff > 0 else ""
        draw.text((565, 150), f"From {prev} ({sign}{diff})", font=f_diff, fill=accent)
    else:
        draw.text((565, 150), f"Peak: {best}", font=f_diff, fill=(250, 204, 21))

    total_g = w + l + d
    win_pct = (w / total_g * 100) if total_g > 0 else 0.0
    boxes = [
        ("ALL-TIME PEAK", f"{best}", (250, 204, 21)),
        ("WIN RATE", f"{win_pct:.1f}%", (56, 189, 248)),
        ("W / L / D RECORD", f"{w}W - {l}L - {d}D", (226, 232, 240)),
    ]
    bx = 48
    for title_b, val_b, col_b in boxes:
        draw.rounded_rectangle((bx, 202, bx + 252, 282), radius=14, fill=(24, 33, 49), outline=(51, 65, 85), width=1)
        draw.text((bx + 16, 214), title_b, font=f_lbl, fill=(148, 163, 184))
        draw.text((bx + 16, 238), val_b, font=f_val, fill=col_b)
        bx += 268

    bar_w = W - 96
    fill_w = int(bar_w * (win_pct / 100))
    draw.rounded_rectangle((48, 294, 48 + bar_w, 306), radius=6, fill=(30, 41, 59))
    if fill_w > 10:
        draw.rounded_rectangle((48, 294, 48 + fill_w, 306), radius=6, fill=accent)

    draw.rounded_rectangle((48, 322, W - 48, 374), radius=12, fill=(15, 23, 42), outline=(51, 65, 85), width=1)
    if game:
        acc_str = f"  •  Accuracy: {game['accuracy']}" if game["accuracy"] else ""
        op_str = f"  •  {game['opening']}" if game["opening"] else ""
        match_line = f"LAST MATCH: vs {game['opp_name']} ({game['opp_rating']}){acc_str}{op_str}"
    else:
        match_line = f"Profile: {web_host}/member/{user.lower()}  •  Live Rating Engine"
    draw.text((64, 339), match_line, font=f_sub, fill=(203, 213, 225))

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
    player_cache[u] = {
        "display": user,
        "stats": stats_res.json(),
        "avatar_img": fetch_avatar(avatar_url),
    }

modes = [("chess_rapid", "Rapid", "rapid"), ("chess_blitz", "Blitz", "blitz"), ("chess_bullet", "Bullet", "bullet")]
club_ranks = {m[0]: {} for m in modes}

for mode, _, _ in modes:
    lb = []
    for u, pdata in player_cache.items():
        r = pdata["stats"].get(mode, {}).get("last", {}).get("rating")
        if r:
            lb.append((r, u))
    lb.sort(reverse=True)
    for idx, (_, u) in enumerate(lb, start=1):
        club_ranks[mode][u] = (idx, len(lb))

new_ratings = {}
for u, pdata in player_cache.items():
    user = pdata["display"]
    data = pdata["stats"]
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
        game = get_latest_game(u, t_class)

        img_buf = render_card(user, label, rating, prev, best, w, l, d, rank_num, total_p, pdata["avatar_img"], game)
        filename = f"{u}_{t_class}.png"

        caption = f"♟️ **{user}** ({label}): **{rating}**"
        if prev is not None:
            diff = rating - prev
            sign = "+" if diff > 0 else ""
            caption = f"{'📈' if diff > 0 else '📉'} **{user}** ({label}): {prev} → **{rating}** (`{sign}{diff}`)"
        if game and game.get("url"):
            caption += f"  |  <{game['url']}>"

        requests.post(
            WEBHOOK_URL,
            data={"payload_json": json.dumps({"content": caption})},
            files={"file": (filename, img_buf, "image/png")},
        )

with open(STATE_FILE, "w") as f:
    json.dump(new_ratings, f, indent=2)
