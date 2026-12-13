# ======================================================================
# CỜ CHIẾN TRANH (WAR FLAG) - Module tích hợp vào bot Discord
# Lệnh: !wf start | !wf join | !wf begin | !wf buy | !wf card | !wf status | !wf end
# ======================================================================

import discord
from discord.ext import commands
import random
from collections import defaultdict

# ===== DỮ LIỆU NHÂN VẬT =====
CHARACTERS = {
    "Hoàng Đế": {
        "emoji": "👑",
        "perk": "Thu thêm 1 credit khi mua tài sản trị giá 3 credit.",
        "debuff": "Mỗi lượt mất 1 credit (chi phí hoàng gia).",
        "perk_id": "emperor_buy3",
        "debuff_id": "emperor_tax",
    },
    "Thương Nhân": {
        "emoji": "💰",
        "perk": "Giá mua tài sản giảm 1 credit (tối thiểu 1).",
        "debuff": "Bài chính trị nhận được chỉ 1 thay vì 2.",
        "perk_id": "merchant_discount",
        "debuff_id": "merchant_card1",
    },
    "Tướng Quân": {
        "emoji": "⚔️",
        "perk": "Bài 'Tai nạn tài sản' tốn 1 credit thay vì 2.",
        "debuff": "Không thể mua tài sản loại 1 credit.",
        "perk_id": "general_accident1",
        "debuff_id": "general_no_cheap",
    },
    "Gián Điệp": {
        "emoji": "🕵️",
        "perk": "Xem được tài sản của đối thủ ngẫu nhiên mỗi lượt.",
        "debuff": "Xúc xắc tối đa 8 điểm thay vì 12.",
        "perk_id": "spy_peek",
        "debuff_id": "spy_dice8",
    },
    "Nhà Tiên Tri": {
        "emoji": "🔮",
        "perk": "Biết trước 1 tài sản trong lượt tiếp theo.",
        "debuff": "Mỗi tài sản mua được chỉ có 80% giá trị điểm.",
        "perk_id": "oracle_preview",
        "debuff_id": "oracle_80pct",
    },
    "Chiến Binh": {
        "emoji": "🛡️",
        "perk": "Nếu tung xúc xắc đạt 10+, được thêm 1 credit bonus.",
        "debuff": "Chi phí bài 'Chiếm tài sản' tăng lên 4 credit.",
        "perk_id": "warrior_dice_bonus",
        "debuff_id": "warrior_steal4",
    },
    "Học Giả": {
        "emoji": "📚",
        "perk": "Mỗi lượt có thể đổi 1 bài chính trị lấy bài khác (miễn phí).",
        "debuff": "Bắt đầu với 2 credit thay vì 3.",
        "perk_id": "scholar_swap",
        "debuff_id": "scholar_2start",
    },
    "Kẻ Cơ Hội": {
        "emoji": "🎲",
        "perk": "Khi tung xúc xắc, tung 2 lần và lấy kết quả cao hơn.",
        "debuff": "Không thể dùng bài 'Chiếm tài sản'.",
        "perk_id": "lucky_double_dice",
        "debuff_id": "lucky_no_steal",
    },
    "Quý Tộc": {
        "emoji": "🏰",
        "perk": "Khi mua tài sản 2+ credit, nhận thêm 0.5 điểm tài sản (làm tròn xuống → +0 nhưng tích lũy mỗi 2 lần).",
        "debuff": "Bài 'Bôi xấu hình ảnh' tốn 2 credit thay vì 1.",
        "perk_id": "noble_bonus_pt",
        "debuff_id": "noble_smear2",
    },
    "Phiến Quân": {
        "emoji": "🔥",
        "perk": "Khi bị dùng bài chính trị, 30% cơ hội phản lại người dùng.",
        "debuff": "Không thể nhận tài sản loại 3 credit từ mua.",
        "perk_id": "rebel_counter",
        "debuff_id": "rebel_no3",
    },
}

# ===== BÀI CHÍNH TRỊ =====
POLITICAL_CARDS = [
    {
        "id": "smear",
        "name": "Bôi xấu hình ảnh",
        "emoji": "📰",
        "cost": 1,
        "desc": "Xóa 2 credit của một đối thủ.",
        "target": True,
    },
    {
        "id": "accident",
        "name": "Tai nạn tài sản",
        "emoji": "💥",
        "cost": 2,
        "desc": "Phá hủy 1 tài sản ngẫu nhiên của đối thủ.",
        "target": True,
    },
    {
        "id": "seize",
        "name": "Chiếm tài sản",
        "emoji": "🏴",
        "cost": 3,
        "desc": "Chiếm 1 tài sản ngẫu nhiên của đối thủ về tay mình.",
        "target": True,
    },
]

# ===== TÀI SẢN MẪU =====
ASSET_POOL = [
    # (tên, giá trị_điểm, chi_phí)
    ("Cảng biển", 5, 3),
    ("Mỏ than", 4, 3),
    ("Công ty dầu khí", 6, 3),
    ("Tập đoàn truyền thông", 5, 3),
    ("Ngân hàng tư nhân", 7, 3),
    ("Nhà máy điện", 4, 2),
    ("Công ty vận tải", 3, 2),
    ("Khu đất nông nghiệp", 3, 2),
    ("Xưởng sản xuất", 3, 2),
    ("Khách sạn hạng sang", 4, 2),
    ("Cửa hàng tạp hóa", 1, 1),
    ("Quán cà phê", 1, 1),
    ("Kiot chợ", 1, 1),
    ("Xe tải cũ", 2, 1),
    ("Bất động sản nhỏ", 2, 1),
    ("Trang trại nhỏ", 1, 1),
    ("Tiệm sửa xe", 1, 1),
    ("Cửa hàng quần áo", 2, 1),
]

# ===== LƯU TRẠNG THÁI GAME THEO GUILD =====
# wf_games[guild_id] = { ... }
wf_games: dict[int, dict] = {}


# ===== HELPER =====

def new_game():
    return {
        "phase": "lobby",       # lobby | running | ended
        "host": None,
        "players": {},          # user_id -> player_data
        "turn_order": [],       # [user_id, ...]
        "current_turn_idx": 0,
        "round": 1,
        "channel_id": None,
    }


def new_player(user_id, display_name, character_name):
    char = CHARACTERS[character_name]
    start_credits = 2 if char["debuff_id"] == "scholar_2start" else 3
    return {
        "id": user_id,
        "name": display_name,
        "character": character_name,
        "credits": start_credits,
        "assets": [],           # list of asset dicts {name, points, cost}
        "total_points": 0,
        "cards": [],            # list of card ids
        "alive": True,
        "skipped": False,       # bị skip lượt vì hết credit
        "noble_bonus_acc": 0,   # tích lũy cho Quý Tộc
        "oracle_preview": None, # Nhà Tiên Tri preview
    }


def get_card_cost(card_id, character_name):
    """Tính chi phí bài chính trị có tính perk/debuff."""
    base = next(c["cost"] for c in POLITICAL_CARDS if c["id"] == card_id)
    char = CHARACTERS[character_name]
    if char["perk_id"] == "general_accident1" and card_id == "accident":
        base = max(1, base - 1)
    if char["debuff_id"] == "noble_smear2" and card_id == "smear":
        base = 2
    if char["debuff_id"] == "warrior_steal4" and card_id == "seize":
        base = 4
    return base


def get_asset_cost(asset_cost, character_name):
    """Tính chi phí mua tài sản có tính perk/debuff."""
    char = CHARACTERS[character_name]
    if char["perk_id"] == "merchant_discount":
        return max(1, asset_cost - 1)
    return asset_cost


def roll_dice(character_name):
    """Tung xúc xắc, trả về (kết_quả, max)."""
    char = CHARACTERS[character_name]
    dice_max = 8 if char["debuff_id"] == "spy_dice8" else 12
    if char["perk_id"] == "lucky_double_dice":
        r1 = random.randint(1, dice_max)
        r2 = random.randint(1, dice_max)
        return max(r1, r2), dice_max, (r1, r2)
    result = random.randint(1, dice_max)
    return result, dice_max, None


def draw_random_cards(count=2):
    """Rút ngẫu nhiên bài chính trị."""
    pool = [c["id"] for c in POLITICAL_CARDS]
    return random.choices(pool, k=count)


def sample_market(game, char_name):
    """Lấy 5 tài sản ngẫu nhiên cho thị trường."""
    pool = ASSET_POOL[:]
    # Debuff: Phiến Quân không mua được tài sản 3 credit
    if CHARACTERS[char_name]["debuff_id"] == "rebel_no3":
        pool = [a for a in pool if a[2] < 3]
    # Debuff: Tướng Quân không mua tài sản 1 credit
    if CHARACTERS[char_name]["debuff_id"] == "general_no_cheap":
        pool = [a for a in pool if a[2] > 1]
    if not pool:
        pool = ASSET_POOL[:]
    random.shuffle(pool)
    return pool[:5]


def format_assets(assets):
    if not assets:
        return "_Chưa có tài sản_"
    return "\n".join(f"• **{a['name']}** — {a['points']} điểm (mua {a['cost']} cr)" for a in assets)


def format_cards(card_ids):
    if not card_ids:
        return "_Không có bài_"
    lines = []
    for cid in card_ids:
        c = next(x for x in POLITICAL_CARDS if x["id"] == cid)
        lines.append(f"{c['emoji']} **{c['name']}** ({c['cost']} cr) — {c['desc']}")
    return "\n".join(lines)


def check_win(game):
    """Kiểm tra điều kiện chiến thắng, trả về user_id hoặc None."""
    alive = [uid for uid, p in game["players"].items() if p["alive"]]
    if len(alive) == 1:
        return alive[0]
    for uid in alive:
        if game["players"][uid]["total_points"] >= 50:
            return uid
    return None


def current_player(game):
    order = game["turn_order"]
    idx = game["current_turn_idx"] % len(order)
    return order[idx]


def advance_turn(game):
    game["current_turn_idx"] = (game["current_turn_idx"] + 1) % len(game["turn_order"])
    # Nếu đã vòng hết → tăng round, cấp lại credit cho người bị skip
    if game["current_turn_idx"] == 0:
        game["round"] += 1
        for p in game["players"].values():
            if p["alive"] and p["skipped"]:
                p["credits"] = 3
                p["skipped"] = False
    # Bỏ qua người đã chết
    tries = 0
    while not game["players"][current_player(game)]["alive"] and tries < len(game["turn_order"]):
        game["current_turn_idx"] = (game["current_turn_idx"] + 1) % len(game["turn_order"])
        tries += 1


# ===== SETUP COG =====

def setup_war_flag(bot: commands.Bot):

    @bot.group(name="wf", invoke_without_command=True)
    async def wf_group(ctx):
        embed = discord.Embed(
            title="🏳️ Cờ Chiến Tranh — Lệnh",
            color=discord.Color.gold(),
            description=(
                "`!wf start` — Tạo phòng chờ\n"
                "`!wf join` — Tham gia phòng chờ\n"
                "`!wf begin` — Bắt đầu game (host)\n"
                "`!wf status` — Xem tình trạng game\n"
                "`!wf buy <số>` — Mua tài sản (số 1–5)\n"
                "`!wf roll` — Tung xúc xắc để mua tài sản khi thiếu credit\n"
                "`!wf card <số> <@đối_thủ>` — Dùng bài chính trị\n"
                "`!wf swap` — Đổi 1 bài (Học Giả)\n"
                "`!wf skip` — Bỏ qua lượt (khi không muốn làm gì)\n"
                "`!wf end` — Kết thúc game (host)\n"
                "`!wf chars` — Xem danh sách nhân vật\n"
            )
        )
        await ctx.send(embed=embed)

    # ===== !wf chars =====
    @wf_group.command(name="chars")
    async def wf_chars(ctx):
        embed = discord.Embed(title="🎭 Danh sách nhân vật", color=discord.Color.purple())
        for name, data in CHARACTERS.items():
            embed.add_field(
                name=f"{data['emoji']} {name}",
                value=f"✅ **Perk:** {data['perk']}\n❌ **Debuff:** {data['debuff']}",
                inline=False,
            )
        await ctx.send(embed=embed)

    # ===== !wf start =====
    @wf_group.command(name="start")
    async def wf_start(ctx):
        gid = ctx.guild.id
        if gid in wf_games and wf_games[gid]["phase"] in ("lobby", "running"):
            return await ctx.send("⚠️ Đã có game đang chạy. Dùng `!wf end` để kết thúc trước.")
        game = new_game()
        game["host"] = ctx.author.id
        game["channel_id"] = ctx.channel.id
        wf_games[gid] = game
        embed = discord.Embed(
            title="🏳️ Phòng chờ Cờ Chiến Tranh đã mở!",
            description=(
                f"Host: **{ctx.author.display_name}**\n\n"
                "Dùng `!wf join` để tham gia (cần 2–10 người).\n"
                "Host dùng `!wf begin` để bắt đầu."
            ),
            color=discord.Color.gold(),
        )
        await ctx.send(embed=embed)

    # ===== !wf join =====
    @wf_group.command(name="join")
    async def wf_join(ctx):
        gid = ctx.guild.id
        if gid not in wf_games or wf_games[gid]["phase"] != "lobby":
            return await ctx.send("❌ Không có phòng chờ nào. Dùng `!wf start` để tạo.")
        game = wf_games[gid]
        uid = ctx.author.id
        if uid in game["players"]:
            return await ctx.send("⚠️ Bạn đã vào phòng rồi.")
        if len(game["players"]) >= 10:
            return await ctx.send("❌ Phòng đã đầy (10 người).")

        # Chọn nhân vật ngẫu nhiên trong số chưa dùng
        used_chars = {p["character"] for p in game["players"].values()}
        available = [c for c in CHARACTERS if c not in used_chars]
        if not available:
            available = list(CHARACTERS.keys())
        chosen_char = random.choice(available)
        char_data = CHARACTERS[chosen_char]

        game["players"][uid] = new_player(uid, ctx.author.display_name, chosen_char)

        embed = discord.Embed(
            title=f"{char_data['emoji']} {ctx.author.display_name} đã tham gia!",
            description=(
                f"Nhân vật: **{chosen_char}**\n"
                f"✅ Perk: {char_data['perk']}\n"
                f"❌ Debuff: {char_data['debuff']}\n\n"
                f"👥 Phòng hiện tại: **{len(game['players'])}/10** người"
            ),
            color=discord.Color.green(),
        )
        await ctx.send(embed=embed)

    # ===== !wf begin =====
    @wf_group.command(name="begin")
    async def wf_begin(ctx):
        gid = ctx.guild.id
        if gid not in wf_games or wf_games[gid]["phase"] != "lobby":
            return await ctx.send("❌ Không có phòng chờ nào đang mở.")
        game = wf_games[gid]
        if ctx.author.id != game["host"]:
            return await ctx.send("❌ Chỉ host mới có thể bắt đầu game.")
        if len(game["players"]) < 2:
            return await ctx.send("❌ Cần ít nhất **2 người** để bắt đầu.")

        game["phase"] = "running"
        order = list(game["players"].keys())
        random.shuffle(order)
        game["turn_order"] = order

        # Cấp bài chính trị ban đầu
        for uid, p in game["players"].items():
            char = p["character"]
            count = 1 if CHARACTERS[char]["debuff_id"] == "merchant_card1" else 2
            p["cards"] = draw_random_cards(count)

        # Tạo embed giới thiệu
        lines = []
        for i, uid in enumerate(order):
            p = game["players"][uid]
            char_data = CHARACTERS[p["character"]]
            lines.append(f"`{i+1}.` {char_data['emoji']} **{p['name']}** — {p['character']} ({p['credits']} cr)")

        embed = discord.Embed(
            title="⚔️ Cờ Chiến Tranh bắt đầu!",
            description="\n".join(lines),
            color=discord.Color.red(),
        )
        embed.set_footer(text="Thứ tự lượt đã được xếp ngẫu nhiên.")
        await ctx.send(embed=embed)

        # Thông báo lượt đầu tiên
        await _announce_turn(ctx, game, gid)

    # ===== THÔNG BÁO LƯỢT =====
    async def _announce_turn(ctx_or_channel, game, gid):
        channel = ctx_or_channel if isinstance(ctx_or_channel, discord.TextChannel) else ctx_or_channel.channel
        uid = current_player(game)
        p = game["players"][uid]
        char = p["character"]
        char_data = CHARACTERS[char]

        # Cấp bài đầu lượt
        count = 1 if char_data["debuff_id"] == "merchant_card1" else 2
        new_cards = draw_random_cards(count)
        p["cards"].extend(new_cards)
        # Giới hạn tối đa 6 bài
        if len(p["cards"]) > 6:
            p["cards"] = p["cards"][-6:]

        # Perk: Gián Điệp — xem tài sản đối thủ ngẫu nhiên
        spy_info = ""
        if char_data["perk_id"] == "spy_peek":
            alive_others = [game["players"][x] for x in game["turn_order"] if x != uid and game["players"][x]["alive"]]
            if alive_others:
                target_p = random.choice(alive_others)
                if target_p["assets"]:
                    asset_names = ", ".join(a["name"] for a in target_p["assets"][:3])
                    spy_info = f"\n🕵️ *Bạn thấy tài sản của **{target_p['name']}**: {asset_names}*"

        # Perk: Nhà Tiên Tri — preview tài sản lượt sau
        oracle_info = ""
        if char_data["perk_id"] == "oracle_preview":
            preview = sample_market(game, char)[0]
            p["oracle_preview"] = preview
            oracle_info = f"\n🔮 *Bạn biết trước lượt sau sẽ có: **{preview[0]}** ({preview[2]} cr)*"

        # Debuff: Hoàng Đế mất 1 credit/lượt
        tax_info = ""
        if char_data["debuff_id"] == "emperor_tax" and p["credits"] > 0:
            p["credits"] -= 1
            tax_info = f"\n👑 *Chi phí hoàng gia: -1 credit (còn {p['credits']} cr)*"

        # Thị trường 5 tài sản ngẫu nhiên
        market = sample_market(game, char)
        p["_market"] = market  # lưu tạm thị trường lượt này
        market_lines = []
        for i, (name, pts, cost) = enumerate(market):
            actual_cost = get_asset_cost(cost, char)
            market_lines.append(f"`{i+1}.` **{name}** — {pts} điểm | 💰 {actual_cost} cr")

        cards_text = format_cards(p["cards"])

        embed = discord.Embed(
            title=f"🎯 Lượt {game['round']} — {char_data['emoji']} {p['name']} ({char})",
            color=discord.Color.blue(),
        )
        embed.add_field(name="💰 Credit", value=str(p["credits"]), inline=True)
        embed.add_field(name="📊 Điểm tài sản", value=str(p["total_points"]), inline=True)
        embed.add_field(name="🏘️ Tài sản", value=str(len(p["assets"])), inline=True)
        embed.add_field(
            name="🛒 Thị trường hôm nay",
            value="\n".join(market_lines),
            inline=False,
        )
        embed.add_field(name="🃏 Bài chính trị trong tay", value=cards_text, inline=False)

        info_lines = []
        if spy_info: info_lines.append(spy_info.strip())
        if oracle_info: info_lines.append(oracle_info.strip())
        if tax_info: info_lines.append(tax_info.strip())
        if info_lines:
            embed.add_field(name="ℹ️ Thông tin đặc biệt", value="\n".join(info_lines), inline=False)

        embed.set_footer(text=f"!wf buy <1-5> | !wf card <1-3> <@người> | !wf roll | !wf skip")
        await channel.send(f"<@{uid}>", embed=embed)

    # ===== !wf buy <số> =====
    @wf_group.command(name="buy")
    async def wf_buy(ctx, number: int = None):
        gid = ctx.guild.id
        if gid not in wf_games or wf_games[gid]["phase"] != "running":
            return await ctx.send("❌ Không có game nào đang chạy.")
        game = wf_games[gid]
        uid = ctx.author.id
        if uid != current_player(game):
            return await ctx.send("❌ Chưa đến lượt của bạn.")
        p = game["players"][uid]
        if p["skipped"]:
            return await ctx.send("❌ Bạn đang bị bỏ lượt.")
        if number is None or not (1 <= number <= 5):
            return await ctx.send("❌ Dùng: `!wf buy <1–5>`")

        market = p.get("_market", [])
        if not market:
            return await ctx.send("❌ Không có thị trường. Bắt đầu lượt trước.")

        name, pts, base_cost = market[number - 1]
        char = p["character"]
        actual_cost = get_asset_cost(base_cost, char)

        # Kiểm tra credit
        if p["credits"] < actual_cost:
            deficit = actual_cost - p["credits"]
            return await ctx.send(
                f"❌ Không đủ credit! Cần **{actual_cost}** cr, bạn có **{p['credits']}** cr.\n"
                f"Thiếu **{deficit}** cr. Dùng `!wf roll` để tung xúc xắc kiếm thêm credit!"
            )

        # Thực hiện mua
        p["credits"] -= actual_cost
        # Perk: Hoàng Đế +1 credit khi mua 3 credit
        if CHARACTERS[char]["perk_id"] == "emperor_buy3" and base_cost == 3:
            p["credits"] += 1
        # Tính điểm
        asset_pts = pts
        # Debuff: Nhà Tiên Tri 80% điểm
        if CHARACTERS[char]["debuff_id"] == "oracle_80pct":
            asset_pts = max(1, int(pts * 0.8))
        # Perk: Quý Tộc tích lũy bonus
        if CHARACTERS[char]["perk_id"] == "noble_bonus_pt" and base_cost >= 2:
            p["noble_bonus_acc"] += 1
            if p["noble_bonus_acc"] % 2 == 0:
                asset_pts += 1

        p["assets"].append({"name": name, "points": asset_pts, "cost": base_cost})
        p["total_points"] += asset_pts

        # Hết credit → bị skip lượt tiếp
        skip_msg = ""
        if p["credits"] <= 0:
            p["credits"] = 0
            p["skipped"] = True
            skip_msg = "\n⚠️ **Hết credit!** Bạn sẽ bị bỏ qua lượt tiếp theo và hồi credit vào lượt sau."

        embed = discord.Embed(
            title=f"✅ {p['name']} mua **{name}**!",
            description=(
                f"💰 Chi phí: {actual_cost} cr → còn **{p['credits']}** cr\n"
                f"📊 +{asset_pts} điểm → tổng **{p['total_points']}** điểm"
                + skip_msg
            ),
            color=discord.Color.green(),
        )
        await ctx.send(embed=embed)

        # Kiểm tra thắng
        winner = check_win(game)
        if winner:
            return await _end_game(ctx, game, gid, winner)

        # Sang lượt tiếp
        advance_turn(game)
        await _announce_turn(ctx, game, gid)

    # ===== !wf roll =====
    @wf_group.command(name="roll")
    async def wf_roll(ctx):
        gid = ctx.guild.id
        if gid not in wf_games or wf_games[gid]["phase"] != "running":
            return await ctx.send("❌ Không có game nào đang chạy.")
        game = wf_games[gid]
        uid = ctx.author.id
        if uid != current_player(game):
            return await ctx.send("❌ Chưa đến lượt của bạn.")
        p = game["players"][uid]
        char = p["character"]

        result, dice_max, double = roll_dice(char)
        credits_gained = result // 4
        remainder = result % 4

        dice_desc = f"🎲 Kết quả: **{result}** / {dice_max}"
        if double:
            dice_desc += f" (tung 2 lần: {double[0]} và {double[1]}, lấy cao hơn)"

        p["credits"] += credits_gained

        # Perk: Chiến Binh — dice 10+ bonus
        warrior_bonus = ""
        if CHARACTERS[char]["perk_id"] == "warrior_dice_bonus" and result >= 10:
            p["credits"] += 1
            warrior_bonus = "\n🛡️ **Chiến Binh bonus:** +1 credit thêm!"

        # Điểm dư cộng vào tài sản tiếp theo (lưu tạm)
        p["_dice_remainder"] = remainder
        remainder_msg = ""
        if remainder > 0:
            remainder_msg = f"\n✨ Dư **{remainder}** điểm xúc xắc → sẽ cộng vào điểm tài sản mua tiếp theo!"

        embed = discord.Embed(
            title=f"🎲 {p['name']} tung xúc xắc!",
            description=(
                f"{dice_desc}\n"
                f"💰 Nhận **{credits_gained}** credit (mỗi 4 điểm = 1 cr)\n"
                f"Tổng credit: **{p['credits']}** cr"
                + remainder_msg
                + warrior_bonus
            ),
            color=discord.Color.orange(),
        )
        await ctx.send(embed=embed)

    # ===== !wf card <số> <@mục tiêu> =====
    @wf_group.command(name="card")
    async def wf_card(ctx, number: int = None, target: discord.Member = None):
        gid = ctx.guild.id
        if gid not in wf_games or wf_games[gid]["phase"] != "running":
            return await ctx.send("❌ Không có game nào đang chạy.")
        game = wf_games[gid]
        uid = ctx.author.id
        if uid != current_player(game):
            return await ctx.send("❌ Chưa đến lượt của bạn.")
        p = game["players"][uid]
        char = p["character"]

        if number is None or target is None:
            return await ctx.send("❌ Dùng: `!wf card <1-3> <@đối_thủ>`\n1=Bôi xấu | 2=Tai nạn | 3=Chiếm tài sản")

        card_list = [c["id"] for c in POLITICAL_CARDS]
        if not (1 <= number <= 3):
            return await ctx.send("❌ Số bài từ 1–3.")

        card_id = card_list[number - 1]
        card = next(c for c in POLITICAL_CARDS if c["id"] == card_id)

        # Kiểm tra debuff: Kẻ Cơ Hội không dùng seize
        if CHARACTERS[char]["debuff_id"] == "lucky_no_steal" and card_id == "seize":
            return await ctx.send("❌ **Kẻ Cơ Hội** không thể dùng bài Chiếm tài sản!")

        # Kiểm tra có bài trong tay
        if card_id not in p["cards"]:
            return await ctx.send(f"❌ Bạn không có bài **{card['name']}** trong tay.")

        # Kiểm tra mục tiêu hợp lệ
        tid = target.id
        if tid not in game["players"] or not game["players"][tid]["alive"]:
            return await ctx.send("❌ Đối thủ không hợp lệ hoặc đã bị loại.")
        if tid == uid:
            return await ctx.send("❌ Không thể dùng bài lên chính mình.")

        tp = game["players"][tid]
        t_char = tp["character"]

        # Tính cost
        cost = get_card_cost(card_id, char)
        if p["credits"] < cost:
            return await ctx.send(f"❌ Không đủ credit! Bài này tốn **{cost}** cr, bạn có **{p['credits']}** cr.")

        # Perk: Phiến Quân 30% phản lại
        counter_msg = ""
        if CHARACTERS[t_char]["perk_id"] == "rebel_counter" and random.random() < 0.3:
            p["credits"] -= cost
            counter_msg = (
                f"🔥 **Phản công!** {tp['name']} là **Phiến Quân** — bài bị phản ngược lại bạn!\n"
                f"💰 Mất **{cost}** cr (còn {p['credits']} cr)."
            )
            await ctx.send(embed=discord.Embed(description=counter_msg, color=discord.Color.dark_red()))
            advance_turn(game)
            return await _announce_turn(ctx, game, gid)

        # Trừ credit
        p["credits"] -= cost
        p["cards"].remove(card_id)

        result_msg = ""

        if card_id == "smear":
            # Bôi xấu: đối thủ mất 2 credit
            lost = min(2, tp["credits"])
            tp["credits"] -= lost
            result_msg = f"📰 **{tp['name']}** mất **{lost}** credit (còn {tp['credits']} cr)."

        elif card_id == "accident":
            # Tai nạn: phá hủy 1 tài sản ngẫu nhiên
            if not tp["assets"]:
                result_msg = f"💥 **{tp['name']}** không có tài sản nào để phá hủy!"
            else:
                destroyed = random.choice(tp["assets"])
                tp["assets"].remove(destroyed)
                tp["total_points"] -= destroyed["points"]
                result_msg = f"💥 Tài sản **{destroyed['name']}** của **{tp['name']}** bị phá hủy! (-{destroyed['points']} điểm)"

        elif card_id == "seize":
            # Chiếm tài sản
            if not tp["assets"]:
                result_msg = f"🏴 **{tp['name']}** không có tài sản nào để chiếm!"
            else:
                seized = random.choice(tp["assets"])
                tp["assets"].remove(seized)
                tp["total_points"] -= seized["points"]
                p["assets"].append(seized)
                p["total_points"] += seized["points"]
                result_msg = (
                    f"🏴 Chiếm **{seized['name']}** từ **{tp['name']}**!\n"
                    f"➕ Bạn +{seized['points']} điểm (tổng: {p['total_points']})"
                )

        # Hết credit → skip
        skip_msg = ""
        if p["credits"] <= 0:
            p["credits"] = 0
            p["skipped"] = True
            skip_msg = "\n⚠️ **Hết credit!** Sẽ bị bỏ lượt tiếp theo."

        embed = discord.Embed(
            title=f"{card['emoji']} {p['name']} dùng **{card['name']}**!",
            description=(
                f"🎯 Mục tiêu: **{tp['name']}**\n"
                f"💰 Tốn {cost} cr → còn **{p['credits']}** cr\n\n"
                f"{result_msg}"
                + skip_msg
            ),
            color=discord.Color.purple(),
        )
        await ctx.send(embed=embed)

        # Kiểm tra đối thủ bị loại (credit âm và không còn tài sản?)
        # → trong phiên bản này loại dựa vào điều kiện chính thức
        winner = check_win(game)
        if winner:
            return await _end_game(ctx, game, gid, winner)

        advance_turn(game)
        await _announce_turn(ctx, game, gid)

    # ===== !wf swap (Học Giả) =====
    @wf_group.command(name="swap")
    async def wf_swap(ctx):
        gid = ctx.guild.id
        if gid not in wf_games or wf_games[gid]["phase"] != "running":
            return await ctx.send("❌ Không có game nào đang chạy.")
        game = wf_games[gid]
        uid = ctx.author.id
        if uid != current_player(game):
            return await ctx.send("❌ Chưa đến lượt của bạn.")
        p = game["players"][uid]
        if CHARACTERS[p["character"]]["perk_id"] != "scholar_swap":
            return await ctx.send("❌ Chỉ **Học Giả** mới có thể đổi bài.")
        if not p["cards"]:
            return await ctx.send("❌ Không có bài để đổi.")
        # Đổi bài đầu tiên
        old_card_id = p["cards"].pop(0)
        new_cards = draw_random_cards(1)
        p["cards"].extend(new_cards)
        old = next(c for c in POLITICAL_CARDS if c["id"] == old_card_id)
        new_c = next(c for c in POLITICAL_CARDS if c["id"] == new_cards[0])
        await ctx.send(
            f"📚 **Học Giả** đổi bài: ~~{old['emoji']} {old['name']}~~ → {new_c['emoji']} **{new_c['name']}** (miễn phí)"
        )

    # ===== !wf skip =====
    @wf_group.command(name="skip")
    async def wf_skip(ctx):
        gid = ctx.guild.id
        if gid not in wf_games or wf_games[gid]["phase"] != "running":
            return await ctx.send("❌ Không có game nào đang chạy.")
        game = wf_games[gid]
        uid = ctx.author.id
        if uid != current_player(game):
            return await ctx.send("❌ Chưa đến lượt của bạn.")
        p = game["players"][uid]
        await ctx.send(f"⏭️ **{p['name']}** bỏ qua lượt.")
        advance_turn(game)
        await _announce_turn(ctx, game, gid)

    # ===== !wf status =====
    @wf_group.command(name="status")
    async def wf_status(ctx):
        gid = ctx.guild.id
        if gid not in wf_games:
            return await ctx.send("❌ Không có game nào.")
        game = wf_games[gid]
        embed = discord.Embed(
            title=f"📊 Trạng thái game — Lượt {game.get('round', 1)}",
            color=discord.Color.blurple(),
        )
        for uid, p in game["players"].items():
            char_data = CHARACTERS[p["character"]]
            status = "✅ Sống" if p["alive"] else "💀 Loại"
            if p.get("skipped"):
                status = "⏸️ Bỏ lượt"
            embed.add_field(
                name=f"{char_data['emoji']} {p['name']} ({p['character']})",
                value=(
                    f"{status} | 💰 {p['credits']} cr | 📊 {p['total_points']} điểm\n"
                    f"🏘️ {len(p['assets'])} tài sản | 🃏 {len(p['cards'])} bài"
                ),
                inline=False,
            )
        cur = current_player(game)
        cp = game["players"][cur]
        embed.set_footer(text=f"Lượt hiện tại: {cp['name']}")
        await ctx.send(embed=embed)

    # ===== !wf end =====
    @wf_group.command(name="end")
    async def wf_end(ctx):
        gid = ctx.guild.id
        if gid not in wf_games:
            return await ctx.send("❌ Không có game nào.")
        game = wf_games[gid]
        if ctx.author.id != game["host"] and not ctx.author.guild_permissions.administrator:
            return await ctx.send("❌ Chỉ host hoặc admin mới có thể kết thúc game.")
        # Tìm người có nhiều điểm nhất
        alive = [(uid, p) for uid, p in game["players"].items() if p["alive"]]
        if alive:
            winner_id, winner_p = max(alive, key=lambda x: x[1]["total_points"])
        else:
            winner_id, winner_p = max(game["players"].items(), key=lambda x: x[1]["total_points"])
        await _end_game(ctx, game, gid, winner_id, forced=True)

    # ===== KẾT THÚC GAME =====
    async def _end_game(ctx, game, gid, winner_id, forced=False):
        game["phase"] = "ended"
        wp = game["players"][winner_id]
        char_data = CHARACTERS[wp["character"]]

        # Bảng xếp hạng
        sorted_players = sorted(game["players"].values(), key=lambda x: x["total_points"], reverse=True)
        rank_lines = []
        medals = ["🥇", "🥈", "🥉"]
        for i, p in enumerate(sorted_players):
            medal = medals[i] if i < 3 else f"`{i+1}.`"
            rank_lines.append(f"{medal} **{p['name']}** ({p['character']}) — {p['total_points']} điểm, {len(p['assets'])} tài sản")

        reason = "Tất cả đối thủ đã bị loại" if not forced else "Game kết thúc bởi host"
        if wp["total_points"] >= 50:
            reason = "Đạt 50 điểm tài sản"

        embed = discord.Embed(
            title=f"🏆 {char_data['emoji']} {wp['name']} chiến thắng!",
            description=(
                f"Nhân vật: **{wp['character']}**\n"
                f"Điểm: **{wp['total_points']}** | Tài sản: **{len(wp['assets'])}** | Lý do: {reason}\n\n"
                + "\n".join(rank_lines)
            ),
            color=discord.Color.gold(),
        )
        await ctx.send(f"<@{winner_id}>", embed=embed)
        del wf_games[gid]


# ===== CÁCH TÍCH HỢP VÀO bot1.py =====
# Thêm vào cuối bot1.py, trước dòng bot.run(TOKEN):
#
#   from war_flag import setup_war_flag
#   setup_war_flag(bot)
#
