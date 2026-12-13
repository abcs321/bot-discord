# roulette.py — Tính năng roulette chuyển phòng và spam Pokétwo
import discord
from discord.ext import commands
import asyncio
import random

from shared import roulette_state, spam_state

# ===== CÀI ĐẶT ROULETTE =====
EXEMPT_ROLE_NAMES: set[str] = {
    "chúa tể wibu",
    "quân triều đình",
}

# ===== CÀI ĐẶT SPAM =====
SPAM_MESSAGES = [
    "gg", "ok", "nice", "lol", "bruh", "yes", "no", "hi", "hey", "wow",
    "let's go", "poggers", "pog", "based", "W", "L", "sheesh", "sigma",
    "fr fr", "no cap", "sus", "vibe", "grind", "catch", "spawn", "go",
    "hype", "ez", "gg ez", "ayo", "bro", "nah", "yep", "yep yep",
    ".", "..", "👀", "🔥", "💀", "😭", "😳", "🗿", "💯",
]
SPAM_CHANNEL_NAME = "spam"


# ===== ROULETTE HELPERS =====
def get_voice_members(guild: discord.Guild) -> list[discord.Member]:
    members = []
    for vc in guild.voice_channels:
        for member in vc.members:
            if member.bot:
                continue
            member_role_names = {role.name for role in member.roles}
            if member_role_names & EXEMPT_ROLE_NAMES:
                continue
            members.append(member)
    return members


def get_random_other_channel(guild: discord.Guild, exclude: discord.VoiceChannel) -> discord.VoiceChannel | None:
    choices = [vc for vc in guild.voice_channels if vc != exclude and vc.permissions_for(guild.me).move_members]
    return random.choice(choices) if choices else None


async def roulette_loop(ctx: commands.Context, interval: int, return_after: int):
    guild_id = ctx.guild.id
    while roulette_state.get(guild_id, {}).get("running"):
        state = roulette_state[guild_id]
        if not state["pool"]:
            all_members = get_voice_members(ctx.guild)
            if not all_members:
                await ctx.send(embed=discord.Embed(title="🎲 Roulette dừng", description="Không còn ai trong voice chat.", color=discord.Color.red()))
                roulette_state.pop(guild_id, None)
                return
            state["pool"] = all_members.copy()
            state["round"] += 1
            await ctx.send(embed=discord.Embed(title=f"🔄 Roulette — Vòng {state['round']} bắt đầu!", description=f"Reset pool với **{len(state['pool'])} người**.", color=discord.Color.blurple()))

        current_voice_ids = {m.id for m in get_voice_members(ctx.guild)}
        state["pool"] = [m for m in state["pool"] if m.id in current_voice_ids]
        if not state["pool"]:
            continue

        chosen: discord.Member = random.choice(state["pool"])
        state["pool"].remove(chosen)
        original_channel = chosen.voice and chosen.voice.channel
        if not original_channel:
            await asyncio.sleep(interval)
            continue

        target_channel = get_random_other_channel(ctx.guild, exclude=original_channel)
        if not target_channel:
            await ctx.send(embed=discord.Embed(title="⚠️ Roulette", description="Không tìm được voice channel khác để chuyển. Server chỉ có 1 phòng?", color=discord.Color.orange()))
            await asyncio.sleep(interval)
            continue

        remaining_in_pool = len(state["pool"])
        embed = discord.Embed(
            title="🎲 Roulette chọn được...",
            description=(
                f"### {chosen.mention} bị chuyển sang {target_channel.mention}!\n"
                f"⏱️ Sẽ về lại sau **{return_after}s** · "
                f"🔁 Vòng **{state['round']}** · "
                f"📋 Còn **{remaining_in_pool}** người chưa bị chọn"
            ),
            color=discord.Color.gold()
        )
        embed.set_thumbnail(url=chosen.display_avatar.url)
        embed.set_footer(text=f"Interval: {interval}s  |  Dùng !roulette stop để dừng")
        await ctx.send(embed=embed)

        try:
            await chosen.move_to(target_channel)
        except discord.Forbidden:
            await ctx.send(embed=discord.Embed(title="❌ Thiếu quyền", description=f"Bot không có quyền **Move Members** để chuyển {chosen.mention}.", color=discord.Color.red()))
            await asyncio.sleep(interval)
            continue
        except Exception as e:
            await ctx.send(f"⚠️ Lỗi khi di chuyển {chosen.display_name}: {e}")
            await asyncio.sleep(interval)
            continue

        await asyncio.sleep(return_after)
        if not roulette_state.get(guild_id, {}).get("running"):
            return

        try:
            await chosen.fetch()
        except Exception:
            pass
        if chosen.voice and chosen.voice.channel:
            try:
                await chosen.move_to(original_channel)
                await ctx.send(embed=discord.Embed(description=f"↩️ {chosen.mention} đã được chuyển về **{original_channel.name}**.", color=discord.Color.green()))
            except Exception:
                pass

        remaining_wait = interval - return_after
        if remaining_wait > 0:
            await asyncio.sleep(remaining_wait)

    await ctx.send(embed=discord.Embed(title="⏹️ Roulette đã dừng.", color=discord.Color.red()))


# ===== SPAM HELPERS =====
async def spam_loop(channel, guild_id: int, delay: float):
    while spam_state.get(guild_id):
        try:
            msg = random.choice(SPAM_MESSAGES)
            await channel.send(msg)
        except discord.Forbidden:
            break
        except Exception:
            pass
        await asyncio.sleep(delay)


# ===== SETUP =====
def setup(bot: commands.Bot):
    # ── !roulette ──
    @bot.group(name="roulette", aliases=["rt"], invoke_without_command=True)
    async def roulette(ctx):
        embed = discord.Embed(title="🎲 Roulette — Hướng dẫn", color=discord.Color.gold())
        embed.add_field(name="Bắt đầu", value="`!roulette start <interval> <return>`\nVD: `!roulette start 60 20`\n→ Mỗi **60 giây** chọn 1 người, chuyển về sau **20 giây**.", inline=False)
        embed.add_field(name="Dừng", value="`!roulette stop`", inline=False)
        embed.add_field(name="Trạng thái", value="`!roulette status`", inline=False)
        embed.add_field(name="Role miễn trừ", value="Chỉnh trong code tại `EXEMPT_ROLE_NAMES`.\nDùng `!roulette exempt` để xem danh sách hiện tại.", inline=False)
        embed.set_footer(text="interval ≥ return  |  Đơn vị: giây")
        await ctx.send(embed=embed)

    @roulette.command(name="start")
    async def roulette_start(ctx, interval: int, return_after: int):
        guild_id = ctx.guild.id
        if interval < 5:
            return await ctx.send("❌ Interval phải ít nhất **5 giây**.")
        if return_after < 1:
            return await ctx.send("❌ Thời gian chuyển về phải ít nhất **1 giây**.")
        if return_after >= interval:
            return await ctx.send(f"❌ Thời gian chuyển về (`{return_after}s`) phải nhỏ hơn interval (`{interval}s`).")
        if roulette_state.get(guild_id, {}).get("running"):
            return await ctx.send("⚠️ Roulette đang chạy rồi! Dùng `!roulette stop` trước.")
        initial_pool = get_voice_members(ctx.guild)
        if not initial_pool:
            return await ctx.send(embed=discord.Embed(title="❌ Không có ai trong voice chat", description="Cần ít nhất 1 người trong voice để bắt đầu roulette.", color=discord.Color.red()))
        roulette_state[guild_id] = {"running": True, "pool": initial_pool.copy(), "round": 1, "interval": interval, "return_after": return_after}
        names = ", ".join(m.display_name for m in initial_pool)
        embed = discord.Embed(title="🎲 Roulette bắt đầu!", description=f"**Interval:** {interval}s · **Chuyển về sau:** {return_after}s\n**Pool ban đầu ({len(initial_pool)} người):** {names}", color=discord.Color.green())
        embed.set_footer(text="Dùng !roulette stop để dừng bất cứ lúc nào")
        await ctx.send(embed=embed)
        bot.loop.create_task(roulette_loop(ctx, interval, return_after))

    @roulette.command(name="stop")
    async def roulette_stop(ctx):
        guild_id = ctx.guild.id
        if not roulette_state.get(guild_id, {}).get("running"):
            return await ctx.send(embed=discord.Embed(description="ℹ️ Skibidi bố có chơi cò quay nga đéo đâu.", color=discord.Color.light_grey()))
        roulette_state[guild_id]["running"] = False
        await ctx.send(embed=discord.Embed(title="⏹️ Roulette đã dừng", description="Skibidi thằng pussy đã dừng chơi cò quay nga.", color=discord.Color.red()))

    @roulette.command(name="status")
    async def roulette_status(ctx):
        guild_id = ctx.guild.id
        state = roulette_state.get(guild_id)
        if not state or not state.get("running"):
            return await ctx.send(embed=discord.Embed(description="🎲 Roulette không đang chạy.", color=discord.Color.light_grey()))
        pool_names = ", ".join(m.display_name for m in state["pool"]) or "*(đã hết, sắp reset)*"
        embed = discord.Embed(title="🎲 Roulette — Trạng thái", color=discord.Color.gold())
        embed.add_field(name="Vòng hiện tại", value=str(state["round"]), inline=True)
        embed.add_field(name="Interval", value=f"{state['interval']}s", inline=True)
        embed.add_field(name="Chuyển về sau", value=f"{state['return_after']}s", inline=True)
        embed.add_field(name=f"Còn trong pool ({len(state['pool'])} người)", value=pool_names, inline=False)
        await ctx.send(embed=embed)

    @roulette.command(name="exempt")
    async def roulette_exempt(ctx):
        if not EXEMPT_ROLE_NAMES:
            return await ctx.send(embed=discord.Embed(description="✅ Không có role nào được miễn trừ.", color=discord.Color.green()))
        lines = []
        for name in EXEMPT_ROLE_NAMES:
            role = discord.utils.get(ctx.guild.roles, name=name)
            lines.append(f"• {role.mention}" if role else f"• `{name}` *(không tìm thấy trong server)*")
        embed = discord.Embed(title="🛡️ Role miễn trừ Roulette", description="\n".join(lines), color=discord.Color.orange())
        embed.set_footer(text="Chỉnh sửa trong code tại EXEMPT_ROLE_NAMES")
        await ctx.send(embed=embed)

    # ── !spam ──
    @bot.group(name="spam", invoke_without_command=True)
    async def spam(ctx):
        embed = discord.Embed(title="📨 Spam Pokétwo — Hướng dẫn", color=discord.Color.blurple())
        embed.add_field(name="Bắt đầu", value="`!spam start [delay]`\nVD: `!spam start 1.5` → gửi tin nhắn mỗi **1.5 giây**\nMặc định: **1.2 giây** | Tối thiểu: **1.0 giây**", inline=False)
        embed.add_field(name="Dừng", value="`!spam stop`", inline=False)
        embed.add_field(name="Trạng thái", value="`!spam status`", inline=False)
        embed.set_footer(text=f'⚠️ Chỉ hoạt động trong kênh có tên chứa "{SPAM_CHANNEL_NAME}"')
        await ctx.send(embed=embed)

    @spam.command(name="start")
    async def spam_start(ctx, delay: float = 1.2):
        guild_id = ctx.guild.id
        if SPAM_CHANNEL_NAME not in ctx.channel.name.lower():
            return await ctx.send(embed=discord.Embed(title="❌ Sai kênh!", description=f'Lệnh này chỉ dùng được trong kênh có tên chứa **"{SPAM_CHANNEL_NAME}"**.', color=discord.Color.red()))
        if delay < 1.0:
            return await ctx.send("❌ Delay tối thiểu là **1.0 giây** để tránh rate-limit.")
        if spam_state.get(guild_id):
            return await ctx.send("⚠️ Spam đang chạy rồi! Dùng `!spam stop` trước.")
        spam_state[guild_id] = True
        bot.loop.create_task(spam_loop(ctx.channel, guild_id, delay))
        await ctx.send(embed=discord.Embed(title="📨 Spam đã bắt đầu!", description=f"**Kênh:** {ctx.channel.mention}\n**Delay:** {delay}s/tin nhắn\nĐang gửi tin nhắn ngẫu nhiên để kích Pokétwo spawn... 🎮", color=discord.Color.green()))

    @spam.command(name="stop")
    async def spam_stop(ctx):
        guild_id = ctx.guild.id
        if not spam_state.get(guild_id):
            return await ctx.send(embed=discord.Embed(description="ℹ️ Spam chưa được bật.", color=discord.Color.light_grey()))
        spam_state[guild_id] = False
        await ctx.send(embed=discord.Embed(title="⏹️ Spam đã dừng.", color=discord.Color.red()))

    @spam.command(name="status")
    async def spam_status(ctx):
        guild_id = ctx.guild.id
        running = spam_state.get(guild_id, False)
        await ctx.send(embed=discord.Embed(title="📨 Trạng thái Spam", description="🟢 **Đang chạy**" if running else "🔴 **Đã dừng**", color=discord.Color.green() if running else discord.Color.red()))
