import io
import os
import json
import math
import random
import time

import chess
import chess.svg
import cairosvg
import requests
from PIL import Image, ImageDraw, ImageFont

# ═══════════════════════════════════════════════════════════
#  CONFIGURATION
# ═══════════════════════════════════════════════════════════
OUTPUT_DIR     = "output_image"
PUBLIC_BASE    = "https://roynek.com/Chess_Sol_Puzzles/auto_post"
PUZZLE_API     = "https://roynek.com/Chess_Sol_Puzzles/api/puzzles"
FONT_PATH      = "./Roboto-Regular.ttf"
KEEP_IMAGES    = 20       # older images are deleted after this many

# ── Image layout (4:5 portrait fills more of the FB feed) ─
IMG_WIDTH      = 1080
HEADER_H       = 150
BOARD_SIZE     = 1080
FOOTER_H       = 120
IMG_HEIGHT     = HEADER_H + BOARD_SIZE + FOOTER_H      # 1350
FLIP_FOR_BLACK = True     # show the board from the solver's side

# ── Platform Settings ─────────────────────────────────────
POST_TO_FACEBOOK = False
FB_AREA          = "10"
# Was "reels" for video. Set this to whatever your API expects for a
# normal picture post (use the value from your old picture script).
FB_POST_TO       = None

# ═══════════════════════════════════════════════════════════
#  BOARD COLOR THEMES
# ═══════════════════════════════════════════════════════════
BOARD_COLOR_THEMES = [
    {"name": "Classic",
     "square light": "#F0D9B5", "square dark": "#B58863",
     "square light lastmove": "#CDD26A", "square dark lastmove": "#AABA44"},
    {"name": "Ocean Blue",
     "square light": "#DEE3E6", "square dark": "#4A90D9",
     "square light lastmove": "#A8C8E8", "square dark lastmove": "#2E72B8"},
    {"name": "Forest Green",
     "square light": "#FFFFDD", "square dark": "#4A7C59",
     "square light lastmove": "#D4F0A0", "square dark lastmove": "#2E6B3A"},
    {"name": "Royal Purple",
     "square light": "#EDE6F2", "square dark": "#7B5EA7",
     "square light lastmove": "#D4B8E0", "square dark lastmove": "#5E3F8A"},
    {"name": "Sunset",
     "square light": "#FFF0E0", "square dark": "#C8602A",
     "square light lastmove": "#FFD0A0", "square dark lastmove": "#A84010"},
    {"name": "Slate",
     "square light": "#D8DDE0", "square dark": "#546E7A",
     "square light lastmove": "#B0BEC5", "square dark lastmove": "#37474F"},
]

# ── Checkmate Puzzle Themes ───────────────────────────────
PUZZLE_THEMES = [
    {"addon": "CHECKMATE", "random": "true"},
]

# ── Social Copy ───────────────────────────────────────────
SOCIAL_MESSAGES = [
    "{side} to move. Can you find the {goal}? Drop your answer in the comments!",
    "Checkmate challenge! {side} to play - what is the winning move?",
    "This happened in a real game. {side} to move: can you spot the {goal}?",
    "Train like a GM! {side} to move - comment your solution below.",
    "How fast can you solve this? {side} to play and find the {goal}!",
]

HASHTAGS = [
    "#ChessTactics", "#ChessStrategy", "#Checkmate", "#Grandmaster",
    "#Chess", "#BoardGames", "#ChessPunks", "#ChessSol",
    "#LearnChess", "#ChessMasterclass", "#ChessTips", "#PuzzleSolving",
    "#MentalGym", "#StrategicThinking", "#CheckmateChallenge",
    "#ChessPuzzle",
]


# ═══════════════════════════════════════════════════════════
#  PUZZLE VERIFICATION
# ═══════════════════════════════════════════════════════════
def verify_puzzle(fen, moves):
    """Play out all moves. Raises ValueError if any move is illegal."""
    board = chess.Board(fen)
    for uci in moves:
        board.push_uci(uci)

    # moves[0] is the opponent's setup move, the solver plays every 2nd one
    n_solver = len(moves) // 2

    if board.is_checkmate():
        return {
            "is_confirmed_mate": True,
            "label":   f"Mate in {n_solver}",
            "goal":    f"mate in {n_solver}",
            "message": _pick_checkmate_message(n_solver),
        }

    if board.is_check():
        label, message = "Tactics", "Find the winning combination!"
    elif len(board.piece_map()) <= 10:
        label, message = "Endgame", "Endgame strategy: find the winning plan!"
    else:
        label, message = "Tactics", "Find the strongest continuation!"

    return {
        "is_confirmed_mate": False,
        "label":   label,
        "goal":    "best move",
        "message": message,
    }


def _pick_checkmate_message(n_solver):
    msgs_by_depth = {
        1: ["Checkmate in 1, can you see it?",
            "One move wins. Find it!",
            "The king is trapped. Finish it!"],
        2: ["Checkmate is near, can you see it?",
            "Find the Mate in 2!",
            "Two moves to end the game!",
            "This checkmate happened in a real game!"],
        3: ["Mate in 3: only a GrandMaster sees this!",
            "Find the forced Mate in 3!",
            "Three moves to checkmate. Spot the sequence!"],
    }
    msgs_deep = [
        "Deep combination leading to checkmate!",
        "The king has nowhere to run!",
        "Spot the forced mate sequence!",
    ]
    return random.choice(msgs_by_depth.get(n_solver, msgs_deep))


# ═══════════════════════════════════════════════════════════
#  FETCHING
# ═══════════════════════════════════════════════════════════
def fetch_puzzles(max_rounds=3):
    for round_num in range(1, max_rounds + 1):
        for theme_cfg in PUZZLE_THEMES:
            try:
                params = {**theme_cfg, "limit": 100}
                print(f"[fetch] Round {round_num}: {params}")
                resp = requests.get(PUZZLE_API, params=params, timeout=30)
                resp.raise_for_status()
                results = resp.json().get("results", [])
                if results:
                    random.shuffle(results)
                    return results
            except Exception as e:
                print(f"[fetch] Error: {e}")
        time.sleep(2)
    return []


def choose_puzzle(puzzles):
    """Return the first confirmed mate; otherwise the first valid puzzle."""
    fallback = None
    for p in puzzles:
        try:
            moves = p.get("moves", [])
            if isinstance(moves, str):
                moves = moves.split()
            if len(moves) < 2:
                continue
            info = verify_puzzle(p["fen"], moves)
            chosen = (p, moves, info)
            if info["is_confirmed_mate"]:
                return chosen
            fallback = fallback or chosen
        except Exception as e:
            print(f"[verify] Skipping puzzle {p.get('id', '?')}: {e}")
    return fallback


# ═══════════════════════════════════════════════════════════
#  DRAWING
# ═══════════════════════════════════════════════════════════
def font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        print(f"[font] {FONT_PATH} not found, using default font")
        return ImageFont.load_default(size)


def fit_font(draw, text, size, max_width):
    """Shrink the font until the text fits the available width."""
    f = font(size)
    while draw.textlength(text, font=f) > max_width and size > 16:
        size -= 2
        f = font(size)
    return f


def svg_to_image(svg, size):
    png = cairosvg.svg2png(bytestring=svg.encode("utf-8"),
                           output_width=size, output_height=size)
    return Image.open(io.BytesIO(png)).convert("RGBA")


def create_puzzle_image(fen, moves, rating, info, theme):
    board = chess.Board(fen)
    setup_move = board.push_uci(moves[0])      # opponent's move
    solver = board.turn
    side = "White" if solver == chess.WHITE else "Black"

    board_img = svg_to_image(
        chess.svg.board(
            board,
            size=BOARD_SIZE,
            lastmove=setup_move,
            check=board.king(solver) if board.is_check() else None,
            flipped=FLIP_FOR_BLACK and solver == chess.BLACK,
            colors={k: v for k, v in theme.items() if k != "name"},
        ),
        BOARD_SIZE,
    )

    im = Image.new("RGBA", (IMG_WIDTH, IMG_HEIGHT), (20, 20, 30, 255))
    im.alpha_composite(board_img, (0, HEADER_H))
    draw = ImageDraw.Draw(im)

    # ── Header: side to move, puzzle type, rating ─────────
    draw.text((32, 48), f"{side} to move", font=font(54),
              fill="#FFD700", anchor="lm")
    draw.text((32, 111), info["message"],
              font=fit_font(draw, info["message"], 34, 760),
              fill="lightblue", anchor="lm")
    draw.text((IMG_WIDTH - 32, 48), info["label"], font=font(44),
              fill="#FF4444", anchor="rm")
    draw.text((IMG_WIDTH - 32, 111), f"Rating: {rating}", font=font(30),
              fill="#CCCCCC", anchor="rm")

    # ── Footer: call to action + brand ────────────────────
    mid_y = HEADER_H + BOARD_SIZE + FOOTER_H // 2
    draw.text((32, mid_y), "Comment your answer!", font=font(38),
              fill="white", anchor="lm")

    brand = "Mr. Checkmate"
    brand_font = font(36)
    brand_x = IMG_WIDTH - 32 - int(draw.textlength(brand, font=brand_font))
    draw.text((brand_x, mid_y), brand, font=brand_font,
              fill="#FFD700", anchor="lm")
    # King icon drawn as a piece, so it doesn't depend on the font
    king = svg_to_image(
        chess.svg.piece(chess.Piece(chess.KING, chess.WHITE)), 62)
    im.alpha_composite(king, (brand_x - 70, mid_y - 33))

    return im.convert("RGB"), side


def remove_old_images():
    files = sorted(
        (os.path.join(OUTPUT_DIR, f) for f in os.listdir(OUTPUT_DIR)
         if f.startswith("puzzle_") and f.endswith(".png")),
        key=os.path.getmtime, reverse=True,
    )
    for old in files[KEEP_IMAGES:]:
        os.remove(old)


# ═══════════════════════════════════════════════════════════
#  SOCIAL MEDIA
# ═══════════════════════════════════════════════════════════
def send_to_social_media_api(platform, link, text, media=None, area=None,
                             x_comm_id=None, fb_post_to=None):
    api_url = f"https://roynek.com/alltrenders/codes/python_API/social-media/{platform}"
    payload = {
        "link_2_post": link, "message": text, "media": media,
        "pages_ordered_ids": area, "comm_id": x_comm_id, "post_to": fb_post_to,
    }
    print(json.dumps(payload, ensure_ascii=False))
    try:
        r = requests.post(api_url, json=payload, timeout=300)
        r.raise_for_status()
        return r.text
    except Exception as e:
        print("Social Media Error:", e)
        return None


# ═══════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════
def main():
    print("=" * 60)
    print("  CHESS PUZZLE PICTURE POSTER")
    print("=" * 60)

    chosen = choose_puzzle(fetch_puzzles())
    if not chosen:
        raise SystemExit("No valid puzzle fetched. Exiting.")
    puzzle, moves, info = chosen

    theme = random.choice(BOARD_COLOR_THEMES)
    image, side = create_puzzle_image(
        puzzle["fen"], moves, puzzle.get("rating", "N/A"), info, theme)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    # Unique name so Facebook never picks up a cached older picture
    filename = f"puzzle_{int(time.time())}.png"
    path = os.path.join(OUTPUT_DIR, filename)
    image.save(path, optimize=True)
    remove_old_images()

    caption = random.choice(SOCIAL_MESSAGES).format(side=side, goal=info["goal"])
    # Tactics/endgame puzzles must not be advertised as checkmates
    if not info["is_confirmed_mate"]:
        caption = f"{side} to move. Can you find the best move? Comment below!"
    tags = " ".join(random.sample(HASHTAGS, 4))
    safe_message = f"{caption} {tags} .".encode("ascii", "ignore").decode().strip()
    image_url = f"{PUBLIC_BASE}/{OUTPUT_DIR}/{filename}"

    print(f"\nPuzzle ID : {puzzle.get('id', '?')}")
    print(f"Theme     : {theme['name']}")
    print(f"Image     : {path}")
    print(f"URL       : {image_url}")
    print(f"Solution  : {' '.join(moves[1:])}")
    print(f"Caption   : {safe_message}\n")

    if POST_TO_FACEBOOK:
        out = send_to_social_media_api(
            platform="facebook", link="", text=safe_message,
            media=image_url, area=FB_AREA, fb_post_to=FB_POST_TO,
        )
        print(f"Facebook: {out}")
    else:
        print("Facebook posting disabled.")


if __name__ == "__main__":
    main()