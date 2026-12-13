# shared.py — Trạng thái dùng chung toàn bot
from collections import deque

# ===== NHẠC =====
player_state: dict = {}
music_queue: dict[int, deque] = {}

# ===== DÂN CHỦ / OVER-RULE =====
active_votes: set[int] = set()
pending_dan_chu: dict[int, dict] = {}

# ===== ROULETTE =====
roulette_state: dict[int, dict] = {}

# ===== SPAM =====
spam_state: dict[int, bool] = {}

# ===== MA SÓI =====
ms_games: dict[int, dict] = {}
ms_phase_start: dict[int, float] = {}
ms_phase_duration: dict[int, int] = {}
