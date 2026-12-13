# ma_soi.py — Tính năng trò chơi Ma Sói
import discord
from discord.ext import commands
import asyncio
import random

from shared import ms_games, ms_phase_start, ms_phase_duration

# ===== CÀI ĐẶT =====
MS_MIN_PLAYERS   = 4
MS_MAX_PLAYERS   = 10
MS_JOIN_TIMEOUT  = 60
MS_NIGHT_TIMEOUT = 45
MS_DAY_TIMEOUT   = 90
MS_VOTE_TIMEOUT  = 60

MS_ROLE_TABLE = {
    4:  (1, 1, 0, 0, 0, 0),
    5:  (1, 1, 1, 0, 0, 0),
    6:  (1, 1, 1, 0, 1, 0),
    7:  (2, 1, 1, 0, 1, 0),
    8:  (2, 1, 1, 1, 1, 0),
    9:  (2, 1, 1, 1, 1, 1),
    10: (3, 1, 1, 1, 1, 1),
}

ROLE_EMOJI = {
    "ma_soi":     "🐺",
    "tien_tri":   "🔮",
    "thay_thuoc": "💊",
    "tho_san":    "🏹",
    "phu_thuy":   "🧙",
    "cupid":      "💘",
    "dan_lang":   "👨‍🌾",
}
ROLE_NAME = {
    "ma_soi":     "Ma Sói",
    "tien_tri":   "Tiên Tri",
    "thay_thuoc": "Thầy Thuốc",
    "tho_san":    "Thợ Săn",
    "phu_thuy":   "Phù Thủy",
    "cupid":      "Cupid",
    "dan_lang":   "Dân Làng",
}


# ===== HELPERS =====
def ms_make_roles(n: int) -> list[str]:
    wolves, seers, healers, hunters, witches, cupids = MS_ROLE_TABLE.get(n, (2, 1, 1, 0, 0, 0))
    roles = (
        ["ma_soi"]     * wolves  +
        ["tien_tri"]   * seers   +
        ["thay_thuoc"] * healers +
        ["tho_san"]    * hunters +
        ["phu_thuy"]   * witches +
        ["cupid"]      * cupids
    )
    roles += ["dan_lang"] * (n - len(roles))
    random.shuffle(roles)
    return roles


def ms_alive_wolves(game: dict) -> list[int]:
    return [uid for uid in game["alive"] if game["roles"][uid] == "ma_soi"]


def ms_check_win(game: dict) -> str | None:
    alive = game["alive"]
    wolves = len([u for u in alive if game["roles"][u] == "ma_soi"])
    villagers = len(alive) - wolves
    lovers = game.get("lovers")
    if lovers and len(alive) == 2 and set(alive) == set(lovers):
        return "lovers"
    if wolves == 0:
        return "village"
    if wolves >= villagers:
        return "wolf"
    return None


def ms_player_list_text(game: dict, guild: discord.Guild, reveal_roles=False) -> str:
    lines = []
    lovers = game.get("lovers", [])
    for uid in game["players"]:
        m = guild.get_member(uid)
        name = m.display_name if m else f"<{uid}>"
        alive = uid in game["alive"]
        lover_tag = " 💞" if uid in (lovers or []) else ""
        role_info = ""
        if reveal_roles:
            r = game["roles"][uid]
            role_info = f" [{ROLE_EMOJI[r]} {ROLE_NAME[r]}]"
        lines.append(f"{'🟢' if alive else '💀'} {name}{lover_tag}{role_info}{'  ~~(đã chết)~~' if not alive else ''}")
    return "\n".join(lines)


async def ms_dm(bot_ref, user_id: int, guild: discord.Guild, embed: discord.Embed):
    member = guild.get_member(user_id)
    if not member:
        return
    try:
        await member.send(embed=embed)
    except discord.Forbidden:
        pass


async def ms_announce(game: dict, guild: discord.Guild, embed: discord.Embed):
    ch = guild.get_channel(game["channel"])
    if ch:
        await ch.send(embed=embed)


def ms_find_game_by_role(author_id: int, role: str):
    for gid, g in ms_games.items():
        if author_id in g.get("alive", set()) and g["roles"].get(author_id) == role:
            return gid, g
    return None, None


# ===== LOVER DEATH =====
async def ms_lover_death(ctx, game: dict, dead_id: int):
    lovers = game.get("lovers")
    if not lovers or dead_id not in lovers:
        return
    partner_id = lovers[0] if lovers[1] == dead_id else lovers[1]
    if partner_id not in game["alive"]:
        return
    game["alive"].discard(partner_id)
    guild = ctx.guild
    partner = guild.get_member(partner_id)
    partner_name = partner.display_name if partner else "???"
    partner_role = game["roles"][partner_id]
    await ms_announce(game, guild, discord.Embed(
        title="💔 Tình yêu bi thảm!",
        description=f"**{partner_name}** không thể sống thiếu người yêu — họ cũng qua đời!\nHọ là **{ROLE_EMOJI[partner_role]} {ROLE_NAME[partner_role]}**.",
        color=discord.Color.magenta()
    ))
    if partner_role == "tho_san":
        await ms_hunter_shoot(ctx, game, partner_id)


# ===== PHASES =====
async def ms_phase_join(ctx, game: dict, bot):
    guild = ctx.guild
    guild_id = guild.id
    embed = discord.Embed(
        title="🐺 Ván Ma Sói mới bắt đầu!",
        description=(
            f"React ✋ vào tin nhắn này để tham gia!\n"
            f"Cần **{MS_MIN_PLAYERS}–{MS_MAX_PLAYERS}** người.\n"
            f"⏳ Chờ **{MS_JOIN_TIMEOUT}s** — host gõ `!ms start` để bắt đầu sớm.\n\n"
            f"**Role có trong ván:**\n🐺 Ma Sói · 🔮 Tiên Tri · 💊 Thầy Thuốc · 🏹 Thợ Săn · 🧙 Phù Thủy · 💘 Cupid · 👨‍🌾 Dân Làng"
        ),
        color=discord.Color.gold()
    )
    embed.set_footer(text=f"Host: {ctx.author.display_name}")
    join_msg = await ctx.send(embed=embed)
    await join_msg.add_reaction("✋")
    game["join_msg_id"] = join_msg.id

    deadline = asyncio.get_event_loop().time() + MS_JOIN_TIMEOUT
    while asyncio.get_event_loop().time() < deadline:
        if ms_games.get(guild_id, {}).get("phase") == "starting":
            break
        await asyncio.sleep(2)

    try:
        join_msg = await ctx.channel.fetch_message(join_msg.id)
    except Exception:
        ms_games.pop(guild_id, None)
        return

    joined = set()
    for r in join_msg.reactions:
        if str(r.emoji) == "✋":
            async for u in r.users():
                if not u.bot:
                    joined.add(u.id)

    if len(joined) < MS_MIN_PLAYERS:
        ms_games.pop(guild_id, None)
        await ctx.send(embed=discord.Embed(
            title="❌ Không đủ người",
            description=f"Chỉ có **{len(joined)}** người tham gia, cần ít nhất **{MS_MIN_PLAYERS}**.",
            color=discord.Color.red()
        ))
        return

    players = list(joined)[:MS_MAX_PLAYERS]
    roles_list = ms_make_roles(len(players))
    game["players"]      = players
    game["alive"]        = set(players)
    game["roles"]        = dict(zip(players, roles_list))
    game["protected"]    = None
    game["wolf_target"]  = None
    game["witch_kill"]   = None
    game["witch_save"]   = False
    game["witch_poison"] = False
    game["lovers"]       = None
    game["cupid_done"]   = False
    game["last_killed"]  = None
    game["night"]        = 1
    game["votes"]        = {}
    game["phase"]        = "night"
    game["hunter_shot"]  = False

    names = "\n".join(f"• {guild.get_member(uid).display_name if guild.get_member(uid) else uid}" for uid in players)
    wolves, seers, healers, hunters, witches, cupids = MS_ROLE_TABLE.get(len(players), (2, 1, 1, 0, 0, 0))
    role_dist = f"🐺×{wolves}  🔮×{seers}  💊×{healers}  🏹×{hunters}  🧙×{witches}  💘×{cupids}  👨‍🌾×{len(players)-wolves-seers-healers-hunters-witches-cupids}"
    await ctx.send(embed=discord.Embed(title=f"✅ Bắt đầu ván với {len(players)} người!", description=f"{names}\n\n**Phân bổ role:** {role_dist}", color=discord.Color.green()))

    desc_map = {
        "ma_soi":     "Mỗi đêm bạn và đồng đội **chọn 1 người để giết**. Hãy giả dạng dân làng!",
        "tien_tri":   "Mỗi đêm bạn **kiểm tra danh tính** 1 người — bot sẽ cho biết họ là Ma Sói hay không.",
        "thay_thuoc": "Mỗi đêm bạn **bảo vệ** 1 người khỏi bị ma sói giết. Có thể tự cứu bản thân **1 lần** duy nhất.",
        "tho_san":    "Khi bị **giết hoặc treo cổ**, bạn có **30s** để bắn chết 1 người bất kỳ trước khi chết.",
        "phu_thuy":   "Bạn có **2 bình thuốc** (mỗi loại dùng 1 lần):\n💊 Bình cứu — hồi sinh nạn nhân đêm nay\n☠️ Bình độc — giết thêm 1 người đêm nay",
        "cupid":      "**Đêm đầu tiên**, bạn chọn **2 người** kết đôi — nếu 1 người chết, người kia cũng chết theo. Nếu 2 người là phe khác nhau và là cặp cuối cùng còn sống, họ **thắng cùng nhau**!",
        "dan_lang":   "Hãy thảo luận và **bỏ phiếu treo cổ** ma sói vào ban ngày!",
    }
    for uid, role in game["roles"].items():
        embed = discord.Embed(title=f"{ROLE_EMOJI[role]} Bạn là {ROLE_NAME[role]}!", description=desc_map[role], color=discord.Color.dark_purple())
        embed.set_footer(text=f"Ván tại #{guild.get_channel(game['channel']).name}")
        if role == "ma_soi":
            wolf_names = ", ".join(guild.get_member(w).display_name for w in players if game["roles"][w] == "ma_soi" and guild.get_member(w))
            embed.add_field(name="🐺 Đồng đội ma sói", value=wolf_names, inline=False)
        await ms_dm(bot, uid, guild, embed)

    await ms_phase_night(ctx, game, bot)


async def ms_phase_night(ctx, game: dict, bot):
    guild = ctx.guild
    guild_id = guild.id
    night = game["night"]
    game["wolf_target"] = None
    game["protected"]   = None
    game["witch_kill"]  = None
    game["witch_save_used_tonight"] = False
    ms_phase_start[guild_id]    = asyncio.get_event_loop().time()
    ms_phase_duration[guild_id] = MS_NIGHT_TIMEOUT

    roles_acting = []
    for uid in list(game["alive"]):
        r = game["roles"][uid]
        if r == "ma_soi":         roles_acting.append("🐺 Ma Sói")
        elif r == "tien_tri":     roles_acting.append("🔮 Tiên Tri")
        elif r == "thay_thuoc":   roles_acting.append("💊 Thầy Thuốc")
        elif r == "phu_thuy":     roles_acting.append("🧙 Phù Thủy")
        elif r == "cupid" and night == 1 and not game.get("cupid_done"):
            roles_acting.append("💘 Cupid")

    await ms_announce(game, guild, discord.Embed(
        title=f"🌙 Đêm {night} — Làng chìm vào bóng tối...",
        description=f"Các role đang hành động: {', '.join(set(roles_acting))}\n⏳ **{MS_NIGHT_TIMEOUT}s** — Bot DM riêng cho từng người.",
        color=discord.Color.dark_blue()
    ))

    tasks = []
    for uid in list(game["alive"]):
        r = game["roles"][uid]
        if r == "ma_soi":       tasks.append(ms_night_wolf(ctx, game, uid, bot))
        elif r == "tien_tri":   tasks.append(ms_night_seer(ctx, game, uid, bot))
        elif r == "thay_thuoc": tasks.append(ms_night_healer(ctx, game, uid, bot))
        elif r == "phu_thuy":   tasks.append(ms_night_witch(ctx, game, uid, bot))
        elif r == "cupid" and night == 1 and not game.get("cupid_done"):
            tasks.append(ms_night_cupid(ctx, game, uid, bot))

    await asyncio.gather(*tasks)
    await asyncio.sleep(MS_NIGHT_TIMEOUT)
    await ms_resolve_night(ctx, game, bot)


async def ms_night_wolf(ctx, game: dict, wolf_id: int, bot):
    guild = ctx.guild
    targets = [uid for uid in game["alive"] if game["roles"][uid] != "ma_soi"]
    tlist = "\n".join(f"`{i+1}.` {guild.get_member(uid).display_name if guild.get_member(uid) else uid}" for i, uid in enumerate(targets))
    await ms_dm(bot, wolf_id, guild, discord.Embed(title="🐺 Đêm — Chọn nạn nhân", description=f"Gõ `!ms chon <số>`:\n\n{tlist}", color=discord.Color.dark_red()))
    game.setdefault("_wolf_targets", {})[wolf_id] = targets


async def ms_night_seer(ctx, game: dict, seer_id: int, bot):
    guild = ctx.guild
    others = [uid for uid in game["alive"] if uid != seer_id]
    tlist = "\n".join(f"`{i+1}.` {guild.get_member(uid).display_name if guild.get_member(uid) else uid}" for i, uid in enumerate(others))
    await ms_dm(bot, seer_id, guild, discord.Embed(title="🔮 Đêm — Kiểm tra danh tính", description=f"Gõ `!ms xem <số>`:\n\n{tlist}", color=discord.Color.purple()))
    game.setdefault("_seer_targets", {})[seer_id] = others


async def ms_night_healer(ctx, game: dict, healer_id: int, bot):
    guild = ctx.guild
    targets = list(game["alive"])
    tlist = "\n".join(f"`{i+1}.` {guild.get_member(uid).display_name if guild.get_member(uid) else uid}" for i, uid in enumerate(targets))
    await ms_dm(bot, healer_id, guild, discord.Embed(title="💊 Đêm — Bảo vệ ai?", description=f"Gõ `!ms chua <số>`:\n\n{tlist}", color=discord.Color.green()))
    game.setdefault("_healer_targets", {})[healer_id] = targets


async def ms_night_witch(ctx, game: dict, witch_id: int, bot):
    guild = ctx.guild
    save_used   = game.get("witch_save", False)
    poison_used = game.get("witch_poison", False)
    lines = ["Bạn có các lựa chọn sau:\n"]
    if not save_used:
        lines.append("`!ms cuu` — Dùng bình cứu (hồi sinh nạn nhân đêm nay, nếu có)")
    if not poison_used:
        others = [uid for uid in game["alive"] if uid != witch_id]
        tlist = "\n".join(f"`{i+1}.` {guild.get_member(uid).display_name if guild.get_member(uid) else uid}" for i, uid in enumerate(others))
        lines.append(f"`!ms doc <số>` — Dùng bình độc giết thêm người:\n{tlist}")
    if save_used and poison_used:
        lines = ["Bạn đã dùng hết cả 2 bình thuốc rồi. Chúc ngủ ngon! 😴"]
    await ms_dm(bot, witch_id, guild, discord.Embed(title="🧙 Đêm — Phù Thủy hành động", description="\n".join(lines), color=discord.Color.dark_teal()))
    game.setdefault("_witch_targets", {})[witch_id] = [uid for uid in game["alive"] if uid != witch_id]


async def ms_night_cupid(ctx, game: dict, cupid_id: int, bot):
    guild = ctx.guild
    others = [uid for uid in game["alive"] if uid != cupid_id]
    tlist = "\n".join(f"`{i+1}.` {guild.get_member(uid).display_name if guild.get_member(uid) else uid}" for i, uid in enumerate(others))
    await ms_dm(bot, cupid_id, guild, discord.Embed(
        title="💘 Đêm 1 — Cupid chọn cặp đôi",
        description=f"Gõ `!ms ket <số1> <số2>` để kết đôi 2 người:\n\n{tlist}\n\n⚠️ Nếu 1 người chết, người kia cũng chết theo!\nNếu chỉ còn cặp đôi sống sót (dù khác phe) → họ **thắng cùng nhau**.",
        color=discord.Color.magenta()
    ))
    game.setdefault("_cupid_targets", {})[cupid_id] = others


async def ms_resolve_night(ctx, game: dict, bot):
    guild = ctx.guild
    wolf_target = game.get("wolf_target")
    protected   = game.get("protected")
    witch_kill  = game.get("witch_kill")
    witch_saved = game.get("witch_save_used_tonight", False)
    deaths = []

    if wolf_target:
        if witch_saved or wolf_target == protected:
            pass
        else:
            deaths.append(wolf_target)
    if witch_kill and witch_kill not in deaths:
        deaths.append(witch_kill)

    desc_lines = []
    if not deaths:
        if wolf_target and (wolf_target == protected or witch_saved):
            desc_lines.append("☀️ Thật kỳ diệu! **Không ai chết** đêm qua — ai đó đã được cứu!")
        else:
            desc_lines.append("☀️ Đêm qua **bình yên** — không ai bị giết.")
    else:
        for d in deaths:
            m = guild.get_member(d)
            dname = m.display_name if m else "???"
            drole = game["roles"][d]
            desc_lines.append(f"💀 **{dname}** đã chết! Họ là **{ROLE_EMOJI[drole]} {ROLE_NAME[drole]}**.")

    await ms_announce(game, guild, discord.Embed(title=f"☀️ Bình minh — Ngày {game['night']}", description="\n".join(desc_lines), color=discord.Color.orange()))

    game["last_killed"] = deaths[0] if deaths else None
    for d in deaths:
        game["alive"].discard(d)
        await ms_lover_death(ctx, game, d)

    winner = ms_check_win(game)
    if winner:
        await ms_end_game(ctx, game)
        return

    for d in deaths:
        if d in game["roles"] and game["roles"][d] == "tho_san" and d not in game["alive"]:
            await ms_hunter_shoot(ctx, game, d)
            winner = ms_check_win(game)
            if winner:
                await ms_end_game(ctx, game)
                return

    game["phase"] = "day"
    await ms_phase_day(ctx, game, bot)


async def ms_phase_day(ctx, game: dict, bot):
    guild = ctx.guild
    guild_id = guild.id
    alive_list = ms_player_list_text(game, guild)
    ms_phase_start[guild_id]    = asyncio.get_event_loop().time()
    ms_phase_duration[guild_id] = MS_DAY_TIMEOUT

    await ms_announce(game, guild, discord.Embed(
        title=f"🗣️ Ngày {game['night']} — Tranh luận!",
        description=f"Thảo luận và tìm ra ma sói!\nSau **{MS_DAY_TIMEOUT}s** → bỏ phiếu treo cổ.\n\n**Còn sống:**\n{alive_list}",
        color=discord.Color.yellow()
    ))

    wait_before_countdown = MS_DAY_TIMEOUT - 15
    if wait_before_countdown > 0:
        await asyncio.sleep(wait_before_countdown)

    if ms_games.get(guild_id) is not game:
        return

    ch = guild.get_channel(game["channel"])
    if ch:
        for remaining in [15, 10, 5, 4, 3, 2, 1]:
            if ms_games.get(guild_id) is not game:
                return
            countdown_msg = await ch.send(embed=discord.Embed(
                title="⏳ Sắp đến giờ bỏ phiếu!",
                description=f"Còn **{remaining} giây** trước khi bắt đầu bỏ phiếu treo cổ!\nChuẩn bị `!ms vote @user` hoặc `!ms vote <số>`",
                color=discord.Color.orange()
            ))
            await asyncio.sleep(1)
            try:
                await countdown_msg.delete()
            except Exception:
                pass

    if ms_games.get(guild_id) is not game:
        return

    game["phase"] = "vote"
    await ms_phase_vote(ctx, game, bot)


async def ms_phase_vote(ctx, game: dict, bot):
    guild = ctx.guild
    guild_id = guild.id
    game["votes"] = {}
    alive_ordered = list(game["alive"])
    ms_phase_start[guild_id]    = asyncio.get_event_loop().time()
    ms_phase_duration[guild_id] = MS_VOTE_TIMEOUT

    tlist = "\n".join(f"`{i+1}.` {guild.get_member(uid).display_name if guild.get_member(uid) else uid}" for i, uid in enumerate(alive_ordered))
    embed = discord.Embed(title="⚖️ Bỏ phiếu treo cổ!", description=f"Dùng `!ms vote <số>` hoặc `!ms vote @người`:\n\n{tlist}\n\n⏳ **{MS_VOTE_TIMEOUT}s**", color=discord.Color.red())
    vote_msg = await guild.get_channel(game["channel"]).send(embed=embed)
    game["vote_msg_id"] = vote_msg.id
    game["_vote_list"]  = alive_ordered
    await asyncio.sleep(MS_VOTE_TIMEOUT)
    await ms_resolve_vote(ctx, game, bot)


async def ms_resolve_vote(ctx, game: dict, bot):
    guild = ctx.guild
    votes = game.get("votes", {})
    tally: dict[int, int] = {}
    for target_id in votes.values():
        tally[target_id] = tally.get(target_id, 0) + 1

    if not tally:
        await ms_announce(game, guild, discord.Embed(title="🗳️ Không ai bỏ phiếu — Không ai bị treo cổ!", color=discord.Color.light_grey()))
    else:
        max_v = max(tally.values())
        candidates = [uid for uid, v in tally.items() if v == max_v]
        if len(candidates) > 1:
            names = ", ".join(guild.get_member(u).display_name for u in candidates if guild.get_member(u))
            await ms_announce(game, guild, discord.Embed(title="🤝 Hoà phiếu!", description=f"**{names}** đều có {max_v} phiếu — Không ai bị treo cổ!", color=discord.Color.light_grey()))
        else:
            hanged_id   = candidates[0]
            hanged      = guild.get_member(hanged_id)
            hanged_name = hanged.display_name if hanged else "???"
            hanged_role = game["roles"][hanged_id]
            game["alive"].discard(hanged_id)
            vote_summary = "\n".join(
                f"• {guild.get_member(v).display_name if guild.get_member(v) else v} → {guild.get_member(t).display_name if guild.get_member(t) else t}"
                for v, t in votes.items()
            )
            await ms_announce(game, guild, discord.Embed(
                title=f"⚰️ {hanged_name} bị treo cổ!",
                description=f"Họ là **{ROLE_EMOJI[hanged_role]} {ROLE_NAME[hanged_role]}**.\n\n**Phiếu:**\n{vote_summary}",
                color=discord.Color.dark_red()
            ))
            await ms_lover_death(ctx, game, hanged_id)
            winner = ms_check_win(game)
            if winner:
                await ms_end_game(ctx, game)
                return
            if hanged_role == "tho_san":
                await ms_hunter_shoot(ctx, game, hanged_id)
                winner = ms_check_win(game)
                if winner:
                    await ms_end_game(ctx, game)
                    return

    game["night"] += 1
    game["phase"]  = "night"
    await ms_phase_night(ctx, game, bot)


async def ms_hunter_shoot(ctx, game: dict, hunter_id: int):
    guild = ctx.guild
    hunter = guild.get_member(hunter_id)
    hunter_name = hunter.display_name if hunter else "???"
    alive_others = [uid for uid in game["alive"] if uid != hunter_id]
    if not alive_others:
        return
    tlist = "\n".join(f"`{i+1}.` {guild.get_member(uid).display_name if guild.get_member(uid) else uid}" for i, uid in enumerate(alive_others))

    # We need bot ref here — store in game dict when setup is called
    bot_ref = game.get("_bot_ref")
    if bot_ref:
        await ms_dm(bot_ref, hunter_id, guild, discord.Embed(
            title="🏹 Thợ Săn — Bắn trước khi chết!",
            description=f"Gõ `!ms ban <số>` trong **30s**:\n\n{tlist}",
            color=discord.Color.orange()
        ))
    game["_hunter_targets"] = alive_others
    game["_hunter_waiting"] = True
    game["hunter_shot"]     = False
    await ms_announce(game, guild, discord.Embed(
        title=f"🏹 {hunter_name} là Thợ Săn!",
        description="Họ đang chọn người bắn trước khi chết... ⏳ 30s",
        color=discord.Color.orange()
    ))
    await asyncio.sleep(30)
    game["_hunter_waiting"] = False
    if not game.get("hunter_shot"):
        await ms_announce(game, guild, discord.Embed(title="🏹 Thợ Săn không bắn ai.", color=discord.Color.light_grey()))


async def ms_end_game(ctx, game: dict):
    guild = ctx.guild
    guild_id = guild.id
    winner = ms_check_win(game) or "village"
    full_list = ms_player_list_text(game, guild, reveal_roles=True)
    if winner == "wolf":
        title, desc, color = "🐺 Ma Sói chiến thắng!", "Ma sói đã áp đảo dân làng. Bóng tối bao phủ cả làng...", discord.Color.dark_red()
    elif winner == "lovers":
        lovers = game.get("lovers", [])
        lnames = " & ".join(guild.get_member(u).display_name for u in lovers if guild.get_member(u))
        title, desc, color = f"💞 Tình yêu chiến thắng! — {lnames}", "Cặp đôi do Cupid kết duyên là những người cuối cùng còn sống — họ cùng nhau thắng!", discord.Color.magenta()
    else:
        title, desc, color = "🏆 Dân Làng chiến thắng!", "Tất cả ma sói đã bị tiêu diệt. Làng sống trong bình yên!", discord.Color.green()

    embed = discord.Embed(title=title, description=f"{desc}\n\n**Toàn bộ người chơi:**\n{full_list}", color=color)
    embed.set_footer(text="Dùng !masoi để chơi ván mới")
    await ms_announce(game, guild, embed)
    ms_games.pop(guild_id, None)


# ===== SETUP =====
def setup(bot: commands.Bot):
    @bot.command(name="masoi", aliases=["werewolf"])
    async def masoi_start(ctx):
        guild_id = ctx.guild.id
        if guild_id in ms_games:
            return await ctx.send("⚠️ Đang có ván Ma Sói rồi! Dùng `!ms stop` để kết thúc.")
        game = {"phase": "join", "channel": ctx.channel.id, "host": ctx.author.id, "players": [], "alive": set(), "roles": {}, "_bot_ref": bot}
        ms_games[guild_id] = game
        await ms_phase_join(ctx, game, bot)

    @bot.group(name="ms", invoke_without_command=True)
    async def ms_group(ctx):
        embed = discord.Embed(title="🐺 Ma Sói — Hướng dẫn", color=discord.Color.dark_purple())
        embed.add_field(name="Bắt đầu ván mới", value="`!masoi`", inline=False)
        embed.add_field(name="Lệnh trong ván", value=(
            "`!ms chon <số>` — 🐺 Ma Sói chọn nạn nhân\n"
            "`!ms xem <số>` — 🔮 Tiên Tri kiểm tra\n"
            "`!ms chua <số>` — 💊 Thầy Thuốc bảo vệ\n"
            "`!ms cuu` — 🧙 Phù Thủy dùng bình cứu\n"
            "`!ms doc <số>` — 🧙 Phù Thủy dùng bình độc\n"
            "`!ms ket <số1> <số2>` — 💘 Cupid kết đôi (đêm 1)\n"
            "`!ms vote @user` / `!ms vote <số>` — bỏ phiếu ban ngày\n"
            "`!ms ban <số>` — 🏹 Thợ Săn bắn khi chết\n"
            "`!ms status` — xem trạng thái\n"
            "`!ms stop` — Host/Admin kết thúc"
        ), inline=False)
        embed.add_field(name="📋 Role", value=(
            "🐺 **Ma Sói** — Giết 1 người mỗi đêm\n"
            "🔮 **Tiên Tri** — Xem danh tính 1 người mỗi đêm\n"
            "💊 **Thầy Thuốc** — Bảo vệ 1 người mỗi đêm (tự cứu 1 lần)\n"
            "🏹 **Thợ Săn** — Bắn 1 người khi chết/treo cổ\n"
            "🧙 **Phù Thủy** — 1 bình cứu + 1 bình độc (mỗi loại 1 lần)\n"
            "💘 **Cupid** — Kết đôi 2 người đêm đầu tiên\n"
            "👨‍🌾 **Dân Làng** — Tìm và loại ma sói"
        ), inline=False)
        await ctx.send(embed=embed)

    @ms_group.command(name="start")
    async def ms_force_start(ctx):
        guild_id = ctx.guild.id
        game = ms_games.get(guild_id)
        if not game or game["phase"] != "join":
            return await ctx.send("❌ Không có ván đang chờ người vào.")
        if ctx.author.id != game["host"] and not ctx.author.guild_permissions.administrator:
            return await ctx.send("❌ Chỉ host hoặc admin mới có thể bắt đầu sớm.")
        game["phase"] = "starting"
        await ctx.send("⚡ Host ra lệnh bắt đầu sớm!")

    @ms_group.command(name="stop")
    async def ms_force_stop(ctx):
        guild_id = ctx.guild.id
        game = ms_games.get(guild_id)
        if not game:
            return await ctx.send("❌ Không có ván nào đang chạy.")
        if ctx.author.id != game["host"] and not ctx.author.guild_permissions.administrator:
            return await ctx.send("❌ Chỉ host hoặc admin mới có thể dừng ván.")
        ms_games.pop(guild_id, None)
        await ctx.send(embed=discord.Embed(title="⏹️ Ván Ma Sói đã kết thúc.", color=discord.Color.red()))

    @ms_group.command(name="status")
    async def ms_status(ctx):
        guild_id = ctx.guild.id
        game = ms_games.get(guild_id)
        if not game:
            return await ctx.send("ℹ️ Không có ván nào đang chạy. Dùng `!masoi` để bắt đầu.")
        wolves    = len(ms_alive_wolves(game))
        villagers = len(game["alive"]) - wolves
        phase     = game["phase"]
        time_left_str = ""
        start = ms_phase_start.get(guild_id)
        duration = ms_phase_duration.get(guild_id)
        if start and duration:
            elapsed  = asyncio.get_event_loop().time() - start
            remaining = max(0, int(duration - elapsed))
            time_left_str = f"⏱️ Còn lại: **{remaining}s**"
        phase_label = {"join": "🚪 Đang chờ người vào", "night": "🌙 Đêm — Các role đang hành động", "day": "🗣️ Ban ngày — Tranh luận", "vote": "⚖️ Đang bỏ phiếu treo cổ", "starting": "⚡ Đang khởi động"}.get(phase, phase)
        embed = discord.Embed(title=f"🐺 Trạng thái ván Ma Sói — Ngày {game.get('night', 1)}", color=discord.Color.blurple())
        embed.add_field(name="Phase hiện tại", value=phase_label, inline=False)
        if time_left_str: embed.add_field(name="Thời gian", value=time_left_str, inline=False)
        embed.add_field(name="Số người còn sống", value=f"🐺 Ma sói: **{wolves}** | 👨‍🌾 Dân & đặc biệt: **{villagers}** | Tổng: **{len(game['alive'])}**", inline=False)
        embed.add_field(name="Danh sách người chơi", value=ms_player_list_text(game, ctx.guild), inline=False)
        if phase == "vote" and game.get("votes"):
            tally: dict[int, int] = {}
            for target_id in game["votes"].values():
                tally[target_id] = tally.get(target_id, 0) + 1
            vote_lines = []
            for uid, count in sorted(tally.items(), key=lambda x: -x[1]):
                m = ctx.guild.get_member(uid)
                name = m.display_name if m else f"<{uid}>"
                vote_lines.append(f"• **{name}**: {count} phiếu")
            embed.add_field(name="🗳️ Phiếu hiện tại", value="\n".join(vote_lines) or "Chưa ai bỏ phiếu", inline=False)
        await ctx.send(embed=embed)

    @ms_group.command(name="chon")
    async def ms_wolf_choose(ctx, number: int = None):
        gid, game = ms_find_game_by_role(ctx.author.id, "ma_soi")
        if not game or game["phase"] != "night":
            return await ctx.author.send("❌ Không phải lúc chọn, hoặc bạn không phải Ma Sói.")
        if number is None:
            return await ctx.author.send("❌ Dùng: `!ms chon <số>`")
        targets = game.get("_wolf_targets", {}).get(ctx.author.id, [])
        if not (1 <= number <= len(targets)):
            return await ctx.author.send(f"❌ Số không hợp lệ (1–{len(targets)}).")
        chosen = targets[number - 1]
        game["wolf_target"] = chosen
        guild = bot.get_guild(gid)
        name = guild.get_member(chosen).display_name if guild and guild.get_member(chosen) else "???"
        await ctx.author.send(f"✅ Đã chọn **{name}** làm nạn nhân đêm nay!")
        for wid in ms_alive_wolves(game):
            if wid != ctx.author.id:
                await ms_dm(bot, wid, guild, discord.Embed(description=f"🐺 {ctx.author.display_name} đã chọn **{name}**.", color=discord.Color.dark_red()))

    @ms_group.command(name="xem")
    async def ms_seer_check(ctx, number: int = None):
        gid, game = ms_find_game_by_role(ctx.author.id, "tien_tri")
        if not game or game["phase"] != "night":
            return await ctx.author.send("❌ Không phải lúc dùng năng lực.")
        if number is None:
            return await ctx.author.send("❌ Dùng: `!ms xem <số>`")
        targets = game.get("_seer_targets", {}).get(ctx.author.id, [])
        if not (1 <= number <= len(targets)):
            return await ctx.author.send(f"❌ Số không hợp lệ (1–{len(targets)}).")
        chosen = targets[number - 1]
        role = game["roles"][chosen]
        guild = bot.get_guild(gid)
        name = guild.get_member(chosen).display_name if guild and guild.get_member(chosen) else "???"
        is_wolf = role == "ma_soi"
        await ctx.author.send(embed=discord.Embed(title="🔮 Kết quả kiểm tra", description=f"**{name}** là **{'🐺 MA SÓI' if is_wolf else '✅ NGƯỜI LƯƠNG THIỆN'}**!", color=discord.Color.dark_red() if is_wolf else discord.Color.green()))

    @ms_group.command(name="chua")
    async def ms_healer_save(ctx, number: int = None):
        gid, game = ms_find_game_by_role(ctx.author.id, "thay_thuoc")
        if not game or game["phase"] != "night":
            return await ctx.author.send("❌ Không phải lúc dùng năng lực.")
        if number is None:
            return await ctx.author.send("❌ Dùng: `!ms chua <số>`")
        targets = game.get("_healer_targets", {}).get(ctx.author.id, [])
        if not (1 <= number <= len(targets)):
            return await ctx.author.send(f"❌ Số không hợp lệ (1–{len(targets)}).")
        chosen = targets[number - 1]
        if chosen == ctx.author.id:
            if game.get("_healer_self_used"):
                return await ctx.author.send("❌ Bạn chỉ có thể tự cứu bản thân **1 lần** trong cả ván!")
            game["_healer_self_used"] = True
        game["protected"] = chosen
        guild = bot.get_guild(gid)
        name = guild.get_member(chosen).display_name if guild and guild.get_member(chosen) else "???"
        await ctx.author.send(f"💊 Đã bảo vệ **{name}** đêm nay!")

    @ms_group.command(name="cuu")
    async def ms_witch_save(ctx):
        gid, game = ms_find_game_by_role(ctx.author.id, "phu_thuy")
        if not game or game["phase"] != "night":
            return await ctx.author.send("❌ Không phải lúc dùng năng lực.")
        if game.get("witch_save"):
            return await ctx.author.send("❌ Bạn đã dùng bình cứu rồi!")
        if not game.get("wolf_target"):
            return await ctx.author.send("❌ Đêm nay không có ai bị tấn công, không cần bình cứu.")
        game["witch_save"] = True
        game["witch_save_used_tonight"] = True
        guild = bot.get_guild(gid)
        victim = guild.get_member(game["wolf_target"])
        vname = victim.display_name if victim else "???"
        await ctx.author.send(f"💊 Đã dùng bình cứu! **{vname}** sẽ được sống sót đêm nay.")

    @ms_group.command(name="doc")
    async def ms_witch_poison(ctx, number: int = None):
        gid, game = ms_find_game_by_role(ctx.author.id, "phu_thuy")
        if not game or game["phase"] != "night":
            return await ctx.author.send("❌ Không phải lúc dùng năng lực.")
        if game.get("witch_poison"):
            return await ctx.author.send("❌ Bạn đã dùng bình độc rồi!")
        if number is None:
            return await ctx.author.send("❌ Dùng: `!ms doc <số>`")
        targets = game.get("_witch_targets", {}).get(ctx.author.id, [])
        if not (1 <= number <= len(targets)):
            return await ctx.author.send(f"❌ Số không hợp lệ (1–{len(targets)}).")
        chosen = targets[number - 1]
        game["witch_poison"] = True
        game["witch_kill"]   = chosen
        guild = bot.get_guild(gid)
        name = guild.get_member(chosen).display_name if guild and guild.get_member(chosen) else "???"
        await ctx.author.send(f"☠️ Đã dùng bình độc! **{name}** sẽ chết đêm nay.")

    @ms_group.command(name="ket")
    async def ms_cupid_link(ctx, num1: int = None, num2: int = None):
        gid, game = ms_find_game_by_role(ctx.author.id, "cupid")
        if not game or game["phase"] != "night" or game.get("night", 1) != 1:
            return await ctx.author.send("❌ Chỉ có thể kết đôi vào đêm đầu tiên.")
        if game.get("cupid_done"):
            return await ctx.author.send("❌ Bạn đã kết đôi rồi!")
        if num1 is None or num2 is None:
            return await ctx.author.send("❌ Dùng: `!ms ket <số1> <số2>`")
        if num1 == num2:
            return await ctx.author.send("❌ Phải chọn 2 người khác nhau!")
        targets = game.get("_cupid_targets", {}).get(ctx.author.id, [])
        if not (1 <= num1 <= len(targets)) or not (1 <= num2 <= len(targets)):
            return await ctx.author.send(f"❌ Số không hợp lệ (1–{len(targets)}).")
        a, b = targets[num1 - 1], targets[num2 - 1]
        game["lovers"] = [a, b]
        game["cupid_done"] = True
        guild = bot.get_guild(gid)
        name_a = guild.get_member(a).display_name if guild and guild.get_member(a) else "???"
        name_b = guild.get_member(b).display_name if guild and guild.get_member(b) else "???"
        await ctx.author.send(f"💘 Đã kết đôi **{name_a}** và **{name_b}**!")
        for uid, partner_name in [(a, name_b), (b, name_a)]:
            await ms_dm(bot, uid, guild, discord.Embed(
                title="💘 Bạn đang yêu!",
                description=f"Cupid đã kết đôi bạn với **{partner_name}**.\nNếu người kia chết, bạn cũng chết theo.\nNếu chỉ còn 2 bạn sống sót — dù khác phe — cả hai cùng thắng!",
                color=discord.Color.magenta()
            ))

    @ms_group.command(name="vote")
    async def ms_vote(ctx, target: discord.Member = None, number: int = None):
        guild_id = ctx.guild.id
        game = ms_games.get(guild_id)
        if not game or game["phase"] != "vote":
            return await ctx.send("❌ Chưa đến lúc bỏ phiếu!")
        if ctx.author.id not in game["alive"]:
            return await ctx.send("❌ Bạn đã chết rồi!")
        vote_list = game.get("_vote_list", list(game["alive"]))
        if target is not None:
            chosen_id = target.id
            if chosen_id not in game["alive"]:
                return await ctx.send("❌ Người đó không còn sống!")
        elif number is not None:
            if not (1 <= number <= len(vote_list)):
                return await ctx.send(f"❌ Số không hợp lệ (1–{len(vote_list)}).")
            chosen_id = vote_list[number - 1]
        else:
            return await ctx.send("❌ Dùng: `!ms vote @người` hoặc `!ms vote <số>`")
        if chosen_id == ctx.author.id:
            return await ctx.send("❌ Không thể bỏ phiếu cho chính mình!")
        game["votes"][ctx.author.id] = chosen_id
        name = ctx.guild.get_member(chosen_id)
        await ctx.send(f"🗳️ **{ctx.author.display_name}** bỏ phiếu cho **{name.display_name if name else chosen_id}**.")

    @ms_group.command(name="ban")
    async def ms_hunter_fire(ctx, number: int = None):
        game = None
        gid  = None
        for g_id, g in ms_games.items():
            if ctx.author.id in g.get("_hunter_targets", []):
                game = g
                gid  = g_id
                break
        if not game or not game.get("_hunter_waiting"):
            return await ctx.author.send("❌ Không phải lúc bắn.")
        if number is None:
            return await ctx.author.send("❌ Dùng: `!ms ban <số>`")
        targets = game["_hunter_targets"]
        if not (1 <= number <= len(targets)):
            return await ctx.author.send(f"❌ Số không hợp lệ (1–{len(targets)}).")
        chosen = targets[number - 1]
        game["alive"].discard(chosen)
        game["hunter_shot"]     = True
        game["_hunter_waiting"] = False
        guild = bot.get_guild(gid)
        name  = guild.get_member(chosen).display_name if guild and guild.get_member(chosen) else "???"
        role  = game["roles"][chosen]
        await ctx.author.send(f"🏹 Bạn đã bắn **{name}**!")
        await ms_announce(game, guild, discord.Embed(
            title=f"🏹 Thợ Săn bắn **{name}**!",
            description=f"Họ là **{ROLE_EMOJI[role]} {ROLE_NAME[role]}**.",
            color=discord.Color.orange()
        ))
        await ms_lover_death(ctx if ctx.guild else None, game, chosen)
