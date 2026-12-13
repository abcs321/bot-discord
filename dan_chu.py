# dan_chu.py — Tính năng bỏ phiếu dân chủ và over-rule
import discord
from discord.ext import commands
import asyncio

from shared import active_votes, pending_dan_chu

# ===== CÀI ĐẶT =====
DAN_CHU_MIN_YES = 3
DAN_CHU_TIMEOUT = 60
VOTE_YES = "✅"
VOTE_NO  = "❌"

OVERRULE_ALLOWED_ROLES = {
    "chúa tể wibu",
}


def has_overrule_permission(member: discord.Member) -> bool:
    member_roles = {r.name.lower() for r in member.roles}
    return bool(member_roles & {r.lower() for r in OVERRULE_ALLOWED_ROLES})


async def _run_vote(ctx, title: str, description: str) -> tuple[int, int]:
    embed = discord.Embed(
        title=f"🗳️ {title}",
        description=(
            f"{description}\n\n"
            f"Bỏ phiếu trong **{DAN_CHU_TIMEOUT}s**\n"
            f"{VOTE_YES} Ủng hộ  |  {VOTE_NO} Từ chối\n\n"
            f"✔️ Cần tối thiểu **{DAN_CHU_MIN_YES} phiếu ủng hộ** và ủng hộ > từ chối"
        ),
        color=discord.Color.blurple()
    )
    embed.set_footer(text="Tất cả thành viên đều có thể bỏ phiếu")
    vote_msg = await ctx.send(embed=embed)
    await vote_msg.add_reaction(VOTE_YES)
    await vote_msg.add_reaction(VOTE_NO)
    await asyncio.sleep(DAN_CHU_TIMEOUT)
    try:
        vote_msg = await ctx.channel.fetch_message(vote_msg.id)
    except Exception:
        return 0, 0
    yes_count = no_count = 0
    for r in vote_msg.reactions:
        if str(r.emoji) == VOTE_YES:
            yes_count = r.count - 1
        elif str(r.emoji) == VOTE_NO:
            no_count = r.count - 1
    return yes_count, no_count


def setup(bot: commands.Bot):
    # ── !dan-chu ──
    @bot.group(name="dan-chu", invoke_without_command=True)
    async def dan_chu(ctx):
        embed = discord.Embed(title="🗳️ Dân Chủ — Hướng dẫn", color=discord.Color.blurple())
        embed.add_field(name="Mute thành viên", value="`!dan-chu mute @thành_viên`\nBỏ phiếu mute người đó khỏi voice channel.", inline=False)
        embed.add_field(name="Đuổi sang phòng khác", value="`!dan-chu duoi @thành_viên <tên_phòng>`\nBỏ phiếu chuyển người đó sang phòng voice khác.", inline=False)
        embed.set_footer(text=f"Cần tối thiểu {DAN_CHU_MIN_YES} ✅ và phiếu ủng hộ > từ chối")
        await ctx.send(embed=embed)

    @dan_chu.command(name="mute")
    async def dan_chu_mute(ctx, member: discord.Member = None):
        if member is None:
            return await ctx.send("❌ Dùng: `!dan-chu mute @thành_viên`")
        if member == ctx.author:
            return await ctx.send("❌ Không thể bỏ phiếu mute chính mình!")
        if member.bot:
            return await ctx.send("❌ Không thể mute bot!")
        guild_id = ctx.guild.id
        if guild_id in active_votes:
            return await ctx.send("⚠️ Đang có cuộc bỏ phiếu khác đang diễn ra, đợi xong đã!")
        active_votes.add(guild_id)
        pending_dan_chu[guild_id] = {"type": "mute", "member": member, "channel": ctx.channel, "target_channel": None, "requester": ctx.author}
        try:
            yes, no = await _run_vote(ctx, title=f"Mute {member.display_name}?", description=f"**{ctx.author.display_name}** đề xuất mute {member.mention}")
            if guild_id not in pending_dan_chu:
                return
            result_embed = discord.Embed(color=discord.Color.green() if (yes >= DAN_CHU_MIN_YES and yes > no) else discord.Color.red())
            result_embed.add_field(name="Kết quả", value=f"{VOTE_YES} {yes} phiếu  |  {VOTE_NO} {no} phiếu", inline=False)
            if yes >= DAN_CHU_MIN_YES and yes > no:
                try:
                    await member.edit(mute=True)
                    result_embed.title = f"🔇 Đã mute {member.display_name}!"
                    result_embed.description = f"Cuộc bỏ phiếu thành công. {member.mention} đã bị mute trong voice channel."
                except discord.Forbidden:
                    result_embed.title = "❌ Thiếu quyền!"
                    result_embed.description = "Bot không có quyền mute thành viên này."
                    result_embed.color = discord.Color.red()
            else:
                reason = "Không đủ phiếu ủng hộ" if yes < DAN_CHU_MIN_YES else "Phiếu từ chối nhiều hơn"
                result_embed.title = f"🗳️ Bỏ phiếu thất bại — {reason}"
                result_embed.description = f"{member.mention} **không** bị mute.\n\n💡 Người có quyền **over-rule** có thể gõ `!over-rule` trong **60 giây** để thực hiện ngay."
            await ctx.send(embed=result_embed)
        finally:
            active_votes.discard(guild_id)
            async def _clear():
                await asyncio.sleep(60)
                pending_dan_chu.pop(guild_id, None)
            bot.loop.create_task(_clear())

    @dan_chu.command(name="duoi")
    async def dan_chu_duoi(ctx, member: discord.Member = None, *, room_name: str = None):
        if member is None or room_name is None:
            return await ctx.send("❌ Dùng: `!dan-chu duoi @thành_viên <tên_phòng>`")
        if member == ctx.author:
            return await ctx.send("❌ Không thể bỏ phiếu đuổi chính mình!")
        if member.bot:
            return await ctx.send("❌ Không thể đuổi bot!")
        target_channel = discord.utils.find(lambda c: isinstance(c, discord.VoiceChannel) and room_name.lower() in c.name.lower(), ctx.guild.channels)
        if target_channel is None:
            return await ctx.send(f"❌ Không tìm thấy phòng voice nào có tên chứa **\"{room_name}\"**!")
        guild_id = ctx.guild.id
        if guild_id in active_votes:
            return await ctx.send("⚠️ Đang có cuộc bỏ phiếu khác đang diễn ra, đợi xong đã!")
        active_votes.add(guild_id)
        pending_dan_chu[guild_id] = {"type": "duoi", "member": member, "channel": ctx.channel, "target_channel": target_channel, "requester": ctx.author}
        try:
            yes, no = await _run_vote(ctx, title=f"Đuổi {member.display_name} sang #{target_channel.name}?", description=f"**{ctx.author.display_name}** đề xuất chuyển {member.mention} → **{target_channel.name}**")
            if guild_id not in pending_dan_chu:
                return
            result_embed = discord.Embed(color=discord.Color.green() if (yes >= DAN_CHU_MIN_YES and yes > no) else discord.Color.red())
            result_embed.add_field(name="Kết quả", value=f"{VOTE_YES} {yes} phiếu  |  {VOTE_NO} {no} phiếu", inline=False)
            if yes >= DAN_CHU_MIN_YES and yes > no:
                try:
                    await member.move_to(target_channel)
                    result_embed.title = f"👢 Đã đuổi {member.display_name}!"
                    result_embed.description = f"{member.mention} đã bị chuyển sang **{target_channel.name}**."
                except discord.Forbidden:
                    result_embed.title = "❌ Thiếu quyền!"
                    result_embed.description = "Bot không có quyền di chuyển thành viên này hoặc họ không trong voice channel."
                    result_embed.color = discord.Color.red()
            else:
                reason = "Không đủ phiếu ủng hộ" if yes < DAN_CHU_MIN_YES else "Phiếu từ chối nhiều hơn"
                result_embed.title = f"🗳️ Bỏ phiếu thất bại — {reason}"
                result_embed.description = f"{member.mention} **không** bị đuổi.\n\n💡 Người có quyền **over-rule** có thể gõ `!over-rule` trong **60 giây** để thực hiện ngay."
            await ctx.send(embed=result_embed)
        finally:
            active_votes.discard(guild_id)
            async def _clear():
                await asyncio.sleep(60)
                pending_dan_chu.pop(guild_id, None)
            bot.loop.create_task(_clear())

    # ── !over-rule ──
    @bot.group(name="over-rule", invoke_without_command=True)
    async def over_rule(ctx):
        guild_id = ctx.guild.id
        pending = pending_dan_chu.get(guild_id)
        if pending:
            if not has_overrule_permission(ctx.author):
                return await ctx.send(embed=discord.Embed(title="🚫 Không có quyền", description="Bạn không có role được phép dùng **over-rule**.", color=discord.Color.red()))
            pending_dan_chu.pop(guild_id, None)
            active_votes.discard(guild_id)
            member = pending["member"]
            action_type = pending["type"]
            if action_type == "mute":
                try:
                    await member.edit(mute=True)
                    await ctx.send(embed=discord.Embed(
                        title=f"⚡ Over-Rule can thiệp — 🔇 Đã mute {member.display_name}",
                        description=f"{member.mention} bị mute bởi {ctx.author.mention}\n_(Ghi đè yêu cầu dân chủ của {pending['requester'].mention})_",
                        color=discord.Color.orange()
                    ))
                except discord.Forbidden:
                    await ctx.send("❌ Bot thiếu quyền **Mute Members**!")
            elif action_type == "duoi":
                target_channel = pending["target_channel"]
                try:
                    await member.move_to(target_channel)
                    await ctx.send(embed=discord.Embed(
                        title=f"⚡ Over-Rule can thiệp — 👢 Đã đuổi {member.display_name}",
                        description=f"{member.mention} bị chuyển sang **{target_channel.name}** bởi {ctx.author.mention}\n_(Ghi đè yêu cầu dân chủ của {pending['requester'].mention})_",
                        color=discord.Color.orange()
                    ))
                except discord.Forbidden:
                    await ctx.send("❌ Bot thiếu quyền **Move Members** hoặc thành viên không trong voice channel!")
            return
        roles_text = "\n".join(f"• `{r}`" for r in OVERRULE_ALLOWED_ROLES)
        embed = discord.Embed(title="⚡ Over-Rule — Ghi đè dân chủ", description="Các role dưới đây có thể mute/đuổi **ngay lập tức** mà không cần bỏ phiếu.", color=discord.Color.orange())
        embed.add_field(name="✅ Role được phép", value=roles_text, inline=False)
        embed.add_field(name="Sử dụng", value="`!over-rule mute @user` — Mute ngay\n`!over-rule duoi @user <phòng>` — Đuổi ngay\n`!over-rule` — Can thiệp vào vote dân chủ đang chờ (nếu có)", inline=False)
        await ctx.send(embed=embed)

    @over_rule.command(name="mute")
    async def overrule_mute(ctx, member: discord.Member = None):
        if member is None:
            return await ctx.send("❌ Dùng: `!over-rule mute @thành_viên`")
        if not has_overrule_permission(ctx.author):
            return await ctx.send(embed=discord.Embed(title="🚫 Không có quyền", description="Bạn không có role được phép dùng **over-rule**.", color=discord.Color.red()))
        if member == ctx.author:
            return await ctx.send("❌ Không thể over-rule chính mình!")
        if member.bot:
            return await ctx.send("❌ Không thể mute bot!")
        try:
            await member.edit(mute=True)
            await ctx.send(embed=discord.Embed(
                title=f"⚡ Over-Rule — 🔇 Đã mute {member.display_name}",
                description=f"{member.mention} bị mute bởi {ctx.author.mention}\n_(Không qua bỏ phiếu — quyền over-rule)_",
                color=discord.Color.orange()
            ))
        except discord.Forbidden:
            await ctx.send("❌ Bot thiếu quyền **Mute Members**!")

    @over_rule.command(name="duoi")
    async def overrule_duoi(ctx, member: discord.Member = None, *, room_name: str = None):
        if member is None or room_name is None:
            return await ctx.send("❌ Dùng: `!over-rule duoi @thành_viên <tên_phòng>`")
        if not has_overrule_permission(ctx.author):
            return await ctx.send(embed=discord.Embed(title="🚫 Không có quyền", description="Bạn không có role được phép dùng **over-rule**.", color=discord.Color.red()))
        if member == ctx.author:
            return await ctx.send("❌ Không thể over-rule chính mình!")
        if member.bot:
            return await ctx.send("❌ Không thể đuổi bot!")
        target_channel = discord.utils.find(lambda c: isinstance(c, discord.VoiceChannel) and room_name.lower() in c.name.lower(), ctx.guild.channels)
        if target_channel is None:
            return await ctx.send(f"❌ Không tìm thấy phòng voice nào chứa **\"{room_name}\"**!")
        try:
            await member.move_to(target_channel)
            await ctx.send(embed=discord.Embed(
                title=f"⚡ Over-Rule — 👢 Đã đuổi {member.display_name}",
                description=f"{member.mention} bị chuyển sang **{target_channel.name}** bởi {ctx.author.mention}\n_(Không qua bỏ phiếu — quyền over-rule)_",
                color=discord.Color.orange()
            ))
        except discord.Forbidden:
            await ctx.send("❌ Bot thiếu quyền **Move Members** hoặc thành viên không trong voice channel!")
