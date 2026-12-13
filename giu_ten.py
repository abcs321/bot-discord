# giu_ten.py — Module theo dõi & giữ nguyên tên hiển thị (nickname) của một thành viên
#
# Lệnh:
#   !giu-ten @thanh_vien [tên muốn giữ]   -> khóa tên hiển thị, tự sửa lại nếu bị đổi
#   !ngung-giu-ten @thanh_vien            -> ngừng theo dõi (chỉ admin hoặc người đã yêu cầu)
#   !ds-giu-ten                           -> xem danh sách đang theo dõi
#
# Lưu ý: chỉ khóa được NICKNAME trong server (server nickname), không khóa được
# username toàn cục của Discord — bot không có quyền đổi username tài khoản người khác.

import discord
from discord.ext import commands

TEN_KENH_LENH = "bot"  # chỉ nhận lệnh trong kênh có tên này
TEN_VAI_TRO_ADMIN = "Admin"  # đổi thành tên vai trò (role) admin của server bạn

# {guild_id: {member_id: {"ten": str, "nguoi_yeu_cau": int}}}
danh_sach_giu_ten = {}


def dang_kenh_lenh(ctx) -> bool:
    return ctx.guild is not None and ctx.channel.name == TEN_KENH_LENH


def setup(bot):

    @bot.command(name="giu-ten")
    async def giu_ten(ctx, thanh_vien: discord.Member, *, ten_can_giu: str = None):
        if not dang_kenh_lenh(ctx):
            return

        ten_giu = ten_can_giu or thanh_vien.display_name
        guild_id = ctx.guild.id
        danh_sach_giu_ten.setdefault(guild_id, {})
        danh_sach_giu_ten[guild_id][thanh_vien.id] = {
            "ten": ten_giu,
            "nguoi_yeu_cau": ctx.author.id,
        }

        try:
            if thanh_vien.display_name != ten_giu:
                await thanh_vien.edit(nick=ten_giu)
        except discord.Forbidden:
            await ctx.send(
                f"⚠️ Bot không đủ quyền đổi tên {thanh_vien.mention}. "
                f"Cần quyền **Manage Nicknames** và vai trò của bot phải cao hơn vai trò của người này."
            )
            return

        await ctx.send(
            f"{thanh_vien.mention} bị đổi tên thành **{ten_giu}** ngu lam. "
            f"Chỉ {ctx.author.mention} hoặc admin mới huỷ được (`!ngung-giu-ten @{thanh_vien.display_name}`)."
        )

    @bot.command(name="ngung-giu-ten")
    async def ngung_giu_ten(ctx, thanh_vien: discord.Member):
        if not dang_kenh_lenh(ctx):
            return

        guild_id = ctx.guild.id
        thong_tin = danh_sach_giu_ten.get(guild_id, {}).get(thanh_vien.id)

        if not thong_tin:
            await ctx.send(f"{thanh_vien.mention} hiện không bị theo dõi tên.")
            return

        la_admin = any(role.name == TEN_VAI_TRO_ADMIN for role in ctx.author.roles)
        la_nguoi_yeu_cau = ctx.author.id == thong_tin["nguoi_yeu_cau"]

        if not (la_admin or la_nguoi_yeu_cau):
            await ctx.send("ngu lắm ai cho đổi")
            return

        del danh_sach_giu_ten[guild_id][thanh_vien.id]
        await ctx.send(f"skibidi tên của {thanh_vien.mention}.")

    @bot.command(name="ds-giu-ten")
    async def ds_giu_ten(ctx):
        if not dang_kenh_lenh(ctx):
            return

        ds = danh_sach_giu_ten.get(ctx.guild.id, {})
        if not ds:
            await ctx.send("Hiện không có ai đang bị theo dõi tên.")
            return

        dong = []
        for member_id, tt in ds.items():
            tv = ctx.guild.get_member(member_id)
            ten_tv = tv.mention if tv else f"(ID: {member_id})"
            ycau = ctx.guild.get_member(tt["nguoi_yeu_cau"])
            ten_ycau = ycau.mention if ycau else f"(ID: {tt['nguoi_yeu_cau']})"
            dong.append(f"• {ten_tv} → giữ tên **{tt['ten']}** (yêu cầu bởi {ten_ycau})")

        await ctx.send("📋 Danh sách đang theo dõi tên:\n" + "\n".join(dong))

    async def _on_member_update(before, after):
        thong_tin = danh_sach_giu_ten.get(after.guild.id, {}).get(after.id)
        if not thong_tin:
            return

        ten_giu = thong_tin["ten"]
        if after.display_name != ten_giu:
            try:
                await after.edit(nick=ten_giu)
            except discord.Forbidden:
                pass
    bot.add_listener(_on_member_update, "on_member_update")