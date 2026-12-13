# misc.py — Lệnh !help, !ass và các sự kiện chung
import discord
from discord.ext import commands
import asyncio
import os


def setup(bot: commands.Bot):
    # ===== SỰ KIỆN =====
    @bot.event
    async def on_ready():
        print(f"✅ Bot đã online: {bot.user}")
        bot.loop.create_task(_watch_shutdown_flag())

    async def _watch_shutdown_flag():
        flag = os.path.join(os.path.dirname(__file__), "shutdown.flag")
        if os.path.exists(flag):
            os.remove(flag)
        while True:
            await asyncio.sleep(1)
            if os.path.exists(flag):
                print("[Bot] Nhận lệnh tắt — đang đăng xuất khỏi Discord...")
                try:
                    os.remove(flag)
                except Exception:
                    pass
                await bot.change_presence(status=discord.Status.invisible)
                await asyncio.sleep(1)
                await bot.close()
                return

    # ===== LỆNH ASS =====
    @bot.command(name="ass")
    async def ass_command(ctx):
        await ctx.send(
            "⠀⠀⠀⠀⠀⠀⠀⠀⣾⣿⠟⢻⡀⠀⠀⠀⠀⠀⠀⠀⠀\n"
            "⠀⠀⠀⠀⠀⠀⠀⠀⠹⣿⣳⠖⠳⣄⡀⠀⠀⠀⠀⠀⠀\n"
            "⠀⠀⠀⠀⡤⠒⠀⠂⡾⠉⠀⠀⠀⠀⠉⢳⡄⣄⡀⠀⠀\n"
            "⠀⠀⠀⢸⡥⠀⣀⡼⢁⠀⢰⡄⠀⡄⠀⠀⣧⠀⠙⡆⠀\n"
            "⠀⢀⣠⠼⠗⠚⠉⠠⠋⠀⠀⢷⣠⣧⠀⠀⠈⠳⢤⣇⠀\n"
            "⠀⣾⣟⠒⠦⣄⠀⠀⠀⣠⡴⠋⠁⢈⠛⢦⣄⣠⣴⣾⣷\n"
            "⢀⡟⠙⢶⣤⠬⠷⣼⡏⠉⠉⢩⡍⠹⠦⢤⣿⣤⣨⣿⠈\n"
            "⡾⣡⠆⠁⠀⠀⠀⢠⡀⠀⠀⠀⢱⡀⠀⠂⠙⠎⠻⡅⠀\n"
            "⢿⠁⠒⣤⠤⣤⣀⠀⢧⠀⠀⠀⣸⠃⠀⠀⠀⡶⣤⣽⠀\n"
            "⠈⠳⣴⡇⠀⠀⠈⠛⢦⣄⣠⠾⢿⣄⣀⣠⠾⣡⠞⠁⠀\n"
            "⠀⠀⠈⠉⠉⠉⠁⢧⢠⠟⣽⠀⢿⠀⢧⢰⡈⠀⠀⠀⠀\n"
            "⠀⠀⠀⠀⠀⠀⠐⢫⠏⢸⠁⠀⠈⢳⠘⢧⣙⢦⠀"
        )

    # ===== LỆNH HELP =====
    @bot.command(name="help", aliases=["h"])
    async def help_command(ctx):
        embed = discord.Embed(title="📋 Danh sách lệnh", color=discord.Color.blurple())

        embed.add_field(
            name="🎵 Nhạc",
            value=(
                "`!play <link/tên>` — Phát nhạc ngay (dừng bài hiện tại)\n"
                "`!add <link/tên>` — Thêm vào cuối queue\n"
                "`!queue` — Xem danh sách queue\n"
            ),
            inline=False
        )
        embed.add_field(
            name="🎮 Điều khiển",
            value=(
                "Dùng các **nút bấm** hoặc **reaction** dưới tin nhắn đang phát:\n"
                "⏸ Pause  |  ▶️ Resume  |  ⏹ Stop  |  ⏭ Skip\n"
                "🔉 Giảm âm  |  🔊 Tăng âm\n"
            ),
            inline=False
        )
        embed.add_field(
            name="🎲 BR — Phát Ngẫu Nhiên",
            value=(
                "`!BR` — Bot **tự vào phòng có người** và phát ngẫu nhiên 1 link đã lưu\n"
                "`!BR add <link>` — Thêm link vào danh sách BR\n"
                "`!BR bo <link>` — Xóa link khỏi danh sách BR\n"
                "`!BR list` — Xem toàn bộ danh sách link đã lưu\n"
            ),
            inline=False
        )
        embed.add_field(
            name="🎲 Roulette",
            value=(
                "`!roulette start <interval> <return>` — Bắt đầu roulette\n"
                " VD: `!roulette start 60 20` → mỗi 60s chọn 1 người, về sau 20s\n"
                "`!roulette stop` — Dừng roulette\n"
                "`!roulette status` — Xem trạng thái hiện tại\n"
                "`!roulette exempt` — Xem role được miễn trừ\n"
            ),
            inline=False
        )
        embed.add_field(
            name="⚡ Over-Rule",
            value=(
                "`!over-rule mute @user` — Mute ngay (không cần vote)\n"
                "`!over-rule duoi @user <phòng>` — Đuổi ngay\n"
                "`!over-rule` — Can thiệp vào vote dân chủ đang diễn ra\n"
            ),
            inline=False
        )
        embed.add_field(
            name="🗳️ Dân Chủ",
            value=(
                "`!dan-chu mute @user` — Bỏ phiếu mute trong voice\n"
                "`!dan-chu duoi @user <phòng>` — Bỏ phiếu đuổi sang phòng khác\n"
                "Cần tối thiểu **3 ✅** và ủng hộ > từ chối"
            ),
            inline=False
        )
        embed.add_field(
            name="🐺 Ma Sói",
            value=(
                "`!masoi` — Tạo ván mới (react ✋ để vào)\n"
                "`!ms start` — Host bắt đầu sớm\n"
                "`!ms vote @user` — Bỏ phiếu treo cổ ban ngày\n"
                "`!ms status` — Xem trạng thái ván\n"
                "`!ms stop` — Host/Admin kết thúc ván\n"
                "_(Ban đêm: bot DM riêng lệnh hành động cho từng role)_"
            ),
            inline=False
        )
        embed.add_field(
            name="🎯 Đoán Pokémon qua Hint",
            value=(
                "Gõ `@Pokétwo hint` để lấy gợi ý\n"
                "Bot tự đọc pattern và tìm Pokémon khớp từ database!"
            ),
            inline=False
        )
        embed.add_field(
            name="📨 Spam Pokétwo",
            value=(
                "`!spam start [delay]` — Bắt đầu spam kích spawn (mặc định 1.2s)\n"
                "`!spam stop` — Dừng spam\n"
                "`!spam status` — Xem trạng thái\n"
            ),
            inline=False
        )
        embed.add_field(
            name="🌐 Nguồn nhạc hỗ trợ",
            value="YouTube · SoundCloud · TikTok · Facebook\nTwitch · Vimeo · Dailymotion · Twitter/X · Instagram",
            inline=False
        )
        embed.set_footer(text="Prefix: !  |  Dùng !play hoặc !add để bắt đầu")
        await ctx.send(embed=embed)
