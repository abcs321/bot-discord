# cam_voice.py — Thay thế tin nhắn của người đang có icon mic đỏ (đang bị cấm/tắt mic)
#
# LƯU Ý: Discord không cho bot sửa tin nhắn của người khác.
# Module này xoá tin nhắn gốc rồi dùng webhook giả danh (tên + avatar
# giống người bị cấm) để gửi lại với nội dung "bị cấm chat",
# tạo hiệu ứng giống như tin nhắn đã bị sửa.
#
# Quyền bot cần có trong server: Manage Messages, Manage Webhooks.

import discord
from discord.ext import commands

NOI_DUNG_THAY_THE = "chat ban"

TEN_WEBHOOK = "BotFilter"


def dang_bi_cam(member: discord.Member) -> bool:
    """True nếu icon mic đỏ đang hiện với member, dù là:
    - server_mute: bị admin/bot mute (qua quyền 'Mute Members' hoặc API)
    - self_mute: tự tắt mic (kể cả tự deafen, vì self-deafen luôn kéo theo self_mute)

    Lưu ý: member.voice chỉ tồn tại khi họ đang kết nối voice channel;
    rời voice thì coi như không còn bị cấm (trở lại False)."""
    vs = member.voice
    return vs is not None and (vs.mute or vs.self_mute)


async def lay_webhook(channel: discord.TextChannel) -> discord.Webhook:
    """Lấy webhook có sẵn của bot trong channel, tạo mới nếu chưa có."""
    webhooks = await channel.webhooks()
    for wh in webhooks:
        if wh.name == TEN_WEBHOOK:
            return wh
    return await channel.create_webhook(name=TEN_WEBHOOK)


def setup(bot: commands.Bot):
    @bot.listen("on_message")
    async def loc_tin_nhan_cam(message: discord.Message):
        # Bỏ qua tin nhắn từ bot khác và từ chính webhook này (tránh lặp vô hạn)
        if message.author.bot or message.webhook_id is not None:
            return
        if not message.guild or not isinstance(message.author, discord.Member):
            return
        if not dang_bi_cam(message.author):
            return

        try:
            webhook = await lay_webhook(message.channel)
            await webhook.send(
                content=NOI_DUNG_THAY_THE,
                username=message.author.display_name,
                avatar_url=message.author.display_avatar.url,
            )
            await message.delete()
        except discord.Forbidden:
            print(
                f"[cam_voice] Thiếu quyền Manage Webhooks/Manage Messages ở "
                f"#{message.channel.name} (guild: {message.guild.name})"
            )
        except discord.HTTPException as e:
            print(f"[cam_voice] Lỗi khi lọc tin nhắn: {e}")