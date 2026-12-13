import discord
from discord.ext import commands
import yt_dlp
import asyncio
import random
import json
import os
import shutil
import subprocess
import sys
from urllib.parse import urlparse, parse_qs
from collections import deque

from shared import player_state, music_queue

import logging
# [DEBUG] bật log chi tiết cho voice để thấy mã đóng kết nối. Xóa 3 dòng này khi xong.
logging.getLogger("discord.voice_state").setLevel(logging.DEBUG)
logging.getLogger("discord.voice_client").setLevel(logging.DEBUG)
logging.getLogger("discord.player").setLevel(logging.DEBUG)

# ===== CẤU HÌNH =====
_HERE = os.path.dirname(os.path.abspath(__file__))


def _find_cookie_file() -> str | None:
    """Tìm cookies.txt (xuất từ tài khoản YouTube của bạn) ở thư mục chạy bot
    hoặc cùng thư mục với file này."""
    for p in ("cookies.txt", os.path.join(_HERE, "cookies.txt")):
        if os.path.isfile(p):
            return p
    return None


def _detect_js_runtime() -> dict | None:
    """yt-dlp (từ 2025.11) cần JS runtime ngoài để giải thử thách của YouTube.
    Ưu tiên deno, sau đó node/bun/quickjs nếu có trong PATH."""
    for name in ("deno", "node", "bun", "quickjs"):
        path = shutil.which(name)
        if path:
            return {name: {"path": path}}
    return None


COOKIE_FILE = _find_cookie_file()
HAS_COOKIES = COOKIE_FILE is not None
JS_RUNTIME = _detect_js_runtime()


def _base_ydl_opts() -> dict:
    opts = {
        # [DEBUG] bật log chi tiết. Khi xong đổi lại: quiet True, no_warnings True, bỏ verbose.
        "quiet": False,
        "no_warnings": False,
        "verbose": True,
        "skip_download": True,
        "socket_timeout": 15,
        "retries": 5,
        "nocheckcertificate": True,
        "source_address": "0.0.0.0",
    }
    # Không ép player_client nữa: client "ios" bị YouTube bỏ/không nhận cookie,
    # để yt-dlp tự chọn client mặc định (đã được bảo trì theo từng bản).
    if COOKIE_FILE:
        opts["cookiefile"] = COOKIE_FILE
    if JS_RUNTIME:
        opts["js_runtimes"] = JS_RUNTIME
    return opts


YDL_OPTIONS = {
    **_base_ydl_opts(),
    "format": "bestaudio/best",
    "default_search": "ytsearch",
    "geo_bypass": True,
}

YDL_PLAYLIST_OPTIONS = {
    **_base_ydl_opts(),
    "extract_flat": True,
    "playlistend": 15,
}

# Dùng ffmpeg.exe local nếu có, không thì lấy ffmpeg trong PATH.
_LOCAL_FFMPEG = "D:/discord-bot/ffmpeg.exe"
FFMPEG_EXE = _LOCAL_FFMPEG if os.path.isfile(_LOCAL_FFMPEG) else (shutil.which("ffmpeg") or _LOCAL_FFMPEG)

FFMPEG_OPTIONS = {
    "executable": FFMPEG_EXE,
    "before_options": (
        "-reconnect 1 "
        "-reconnect_streamed 1 "
        "-reconnect_delay_max 5 "
    ),
    "options": "-vn -bufsize 512k",
}

# File log để xem lý do thật ffmpeg chết (vì exit code của ffmpeg trên Windows
# thường là một số vô nghĩa, không nói lên được lỗi gì đã xảy ra).
FFMPEG_LOG_PATH = "ffmpeg_error.log"

# True  = yt-dlp tự tải audio rồi pipe vào ffmpeg (ổn định hơn: yt-dlp lo header, chia range,
#         cookies... nên không bị 403 như khi ffmpeg tự mở link googlevideo).
# False = cách cũ: ffmpeg mở thẳng link googlevideo.
USE_YTDLP_PIPE = True

# link audio trực tiếp -> link trang YouTube (để YtdlpPCMAudio biết tải lại bằng yt-dlp)
_STREAM_PAGE_URL: dict = {}


class YtdlpPCMAudio(discord.FFmpegPCMAudio):
    """yt-dlp (tiến trình riêng) tải audio -> stdout -> stdin của ffmpeg -> PCM cho Discord."""

    def __init__(self, page_url: str, log_file=None):
        cmd = [
            sys.executable, "-m", "yt_dlp",
            "-f", "bestaudio/best",
            "-o", "-",
            "--no-part", "--no-playlist", "--no-progress",
            "--source-address", "0.0.0.0",
        ]
        if COOKIE_FILE:
            cmd += ["--cookies", COOKIE_FILE]
        if JS_RUNTIME:
            name, cfg = next(iter(JS_RUNTIME.items()))
            cmd += ["--js-runtimes", f"{name}:{cfg['path']}"]
        cmd.append(page_url)

        self._ytdlp = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=log_file if log_file is not None else subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            super().__init__(
                self._ytdlp.stdout,
                executable=FFMPEG_OPTIONS["executable"],
                pipe=True,
                options="-vn -bufsize 512k",
                stderr=log_file,
            )
        except Exception:
            self._ytdlp.kill()
            raise

    def cleanup(self):
        try:
            super().cleanup()
        finally:
            try:
                self._ytdlp.kill()
            except Exception:
                pass


def make_audio_source(audio_url: str, http_headers: dict | None = None, volume: float = 1.0):
    """Tạo PCM audio source cho ffmpeg.

    Quan trọng: link audio trực tiếp (googlevideo.com) mà yt-dlp lấy được CHỈ
    hợp lệ nếu request gửi tới CDN có header (User-Agent, Referer, ...) khớp
    với header mà yt-dlp đã dùng để lấy link đó. Nếu không có header, YouTube
    sẽ trả 403 và ffmpeg sẽ tắt ngay sau khi mở (đây là lý do phổ biến nhất
    khiến bot báo "Đang phát" nhưng không ra tiếng).
    """
    print(f"[music] make_audio_source: ffmpeg={FFMPEG_EXE}, headers={list((http_headers or {}).keys())}")
    before_options = FFMPEG_OPTIONS["before_options"]
    headers = http_headers or {}
    header_str = "".join(
        f"{k}: {v}\r\n" for k, v in headers.items() if k.lower() != "host"
    )
    if header_str:
        # bọc trong dấu " để before_options (bị shlex.split tách theo khoảng trắng)
        # không bị vỡ khi giá trị header có chứa khoảng trắng (User-Agent, ...)
        safe_header_str = header_str.replace('"', "'")
        before_options = f'{before_options}-headers "{safe_header_str}" '

    try:
        ffmpeg_log = open(FFMPEG_LOG_PATH, "a", encoding="utf-8", errors="ignore")
    except Exception:
        ffmpeg_log = None

    page_url = _STREAM_PAGE_URL.get(audio_url)
    if USE_YTDLP_PIPE and page_url:
        print(f"[music] phát qua yt-dlp pipe: {page_url}")
        audio = YtdlpPCMAudio(page_url, log_file=ffmpeg_log)
        return discord.PCMVolumeTransformer(audio, volume=volume)

    audio = discord.FFmpegPCMAudio(
        audio_url,
        executable=FFMPEG_OPTIONS["executable"],
        before_options=before_options,
        options=FFMPEG_OPTIONS["options"],
        stderr=ffmpeg_log,
    )
    return discord.PCMVolumeTransformer(audio, volume=volume)

UNVIEWABLE_PLAYLIST_PREFIXES = ("RD", "RDMM", "RDCLAK") if HAS_COOKIES else ("RD", "RDMM", "RDCLAK", "LL", "WL")

SUPPORTED_DOMAINS = (
    "youtube.com", "youtu.be",
    "soundcloud.com",
    "facebook.com", "fb.watch",
    "tiktok.com",
    "twitch.tv",
    "vimeo.com",
    "dailymotion.com",
    "bilibili.com",
    "twitter.com", "x.com",
    "instagram.com",
)

BR_LINKS_FILE = "br_links.json"

# ===== URL HELPERS =====
def is_supported_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return any(domain in parsed.netloc for domain in SUPPORTED_DOMAINS)
    except Exception:
        return False


def clean_url(url: str) -> str:
    try:
        if "youtube.com/watch" in url:
            parsed = urlparse(url)
            params = parse_qs(parsed.query)
            if "v" in params:
                return f"https://www.youtube.com/watch?v={params['v'][0]}"
        if "youtu.be/" in url:
            video_id = url.split("youtu.be/")[1].split("?")[0].split("&")[0]
            return f"https://www.youtube.com/watch?v={video_id}"
        return url
    except Exception:
        return url


def clean_playlist_url(url: str) -> str:
    try:
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        if "list" in params:
            playlist_id = params["list"][0]
            return f"https://www.youtube.com/playlist?list={playlist_id}"
        return clean_url(url)
    except Exception:
        return url


def is_playlist(url: str) -> bool:
    try:
        params = parse_qs(urlparse(url).query)
        if "list" not in params:
            return False
        playlist_id = params["list"][0]
        if any(playlist_id.startswith(p) for p in UNVIEWABLE_PLAYLIST_PREFIXES):
            return False
        return True
    except Exception:
        return False


# ===== LẤY THÔNG TIN =====
def fetch_playlist(url: str) -> list[dict]:
    playlist_url = clean_playlist_url(url)
    with yt_dlp.YoutubeDL(YDL_PLAYLIST_OPTIONS) as ydl:
        info = ydl.extract_info(playlist_url, download=False)
        entries = info.get("entries", [])
        result = []
        for entry in entries[:15]:
            if not entry:
                continue
            vid_id = entry.get("id") or entry.get("url", "")
            result.append({
                "url": f"https://www.youtube.com/watch?v={vid_id}" if vid_id else entry.get("url"),
                "title": entry.get("title", "Unknown"),
                "thumbnail": entry.get("thumbnail") or (entry.get("thumbnails") or [{}])[-1].get("url"),
            })
        return result


def _log_after(error):
    if error:
        print(f"[music] ffmpeg/voice báo lỗi khi phát: {error}")


def _pick_stream(info: dict):
    """Lấy link audio + header từ kết quả yt-dlp.

    Với format "bestaudio/best", yt-dlp đã chọn sẵn format tốt nhất và đặt
    link vào info["url"]. Code cũ lấy format audio ĐẦU TIÊN trong danh sách
    (yt-dlp xếp từ tệ -> tốt) nên hay dính format chất lượng thấp / lỗi."""
    if info.get("url"):
        return info["url"], info.get("http_headers") or {}
    for f in info.get("requested_formats") or []:
        if f.get("url") and f.get("vcodec") in (None, "none"):
            return f["url"], f.get("http_headers") or info.get("http_headers") or {}
    audio_only = [
        f for f in (info.get("formats") or [])
        if f.get("url") and f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
    ]
    if audio_only:
        best = audio_only[-1]
        return best["url"], best.get("http_headers") or info.get("http_headers") or {}
    return None, {}


def get_audio_url(url: str):
    import time
    print(f"[music] get_audio_url bắt đầu: {url}")
    _t = time.time()
    try:
        with yt_dlp.YoutubeDL(YDL_OPTIONS) as ydl:
            info = ydl.extract_info(url, download=False)
            if info is None:
                raise ValueError("NO_RESULTS")
            if "entries" in info:
                entries = [e for e in info["entries"] if e]
                if not entries:
                    raise ValueError("NO_RESULTS")
                info = entries[0]
                if not info.get("url") and not info.get("formats"):
                    info = ydl.extract_info(info.get("webpage_url") or info["url"], download=False)
            audio_url, http_headers = _pick_stream(info)
            if not audio_url:
                raise ValueError("NO_FORMAT")
            print(f"[music] get_audio_url xong sau {time.time()-_t:.1f}s, format={info.get('format_id')}")
            if len(_STREAM_PAGE_URL) > 200:
                _STREAM_PAGE_URL.clear()
            _STREAM_PAGE_URL[audio_url] = info.get("webpage_url") or url
            return audio_url, info.get("title", "Unknown"), info.get("thumbnail", None), http_headers
    except yt_dlp.utils.DownloadError as e:
        print(f"[music] yt-dlp lỗi: {e}")
        err = str(e).lower()
        if "private video" in err:
            raise ValueError("VIDEO_PRIVATE")
        elif "confirm your age" in err or "age-restricted" in err or "inappropriate for some users" in err:
            raise ValueError("AGE_RESTRICTED")
        elif "not a bot" in err or "sign in to confirm" in err:
            raise ValueError("NEED_COOKIES")
        elif "requested format is not available" in err or "no video formats" in err:
            raise ValueError("NO_FORMAT")
        elif "not available" in err or "unavailable" in err:
            raise ValueError("VIDEO_UNAVAILABLE")
        elif "copyright" in err:
            raise ValueError("COPYRIGHT")
        elif "live event" in err or "is live" in err:
            raise ValueError("IS_LIVE")
        else:
            raise ValueError(f"DOWNLOAD_ERROR:{str(e)[:1500]}")


# ===== LỖI =====
ERROR_MESSAGES = {
    "NO_RESULTS":        ("🔍", "Không tìm thấy kết quả",         "Thử tìm với từ khóa khác hoặc kiểm tra lại link."),
    "VIDEO_PRIVATE":     ("🔒", "Video bị đặt ở chế độ riêng tư", "Chủ video không cho phép xem công khai."),
    "VIDEO_UNAVAILABLE": ("🚫", "Video không khả dụng",            "Video có thể đã bị xóa hoặc không có ở khu vực này."),
    "AGE_RESTRICTED":    ("🔞", "Video bị giới hạn độ tuổi",       "Bot không thể phát nội dung bị giới hạn tuổi."),
    "COPYRIGHT":         ("©️",  "Video bị chặn vì bản quyền",     "Chủ sở hữu bản quyền đã chặn video này."),
    "IS_LIVE":           ("📡", "Đây là livestream",                "Bot hiện chưa hỗ trợ phát livestream."),
    "NO_FORMAT":         ("⚙️", "Không tìm được định dạng audio",  "Thường do yt-dlp quá cũ hoặc thiếu JS runtime (deno). Chạy !musicdiag để kiểm tra."),
    "NEED_COOKIES":      ("🍪", "YouTube yêu cầu đăng nhập",       "Cần cookies.txt từ tài khoản YouTube của bạn (hoặc cookies đã hết hạn) rồi khởi động lại bot."),
}


def parse_error_embed(e: Exception, url: str):
    msg = str(e)
    if msg in ERROR_MESSAGES:
        icon, title, reason = ERROR_MESSAGES[msg]
        embed = discord.Embed(
            title=f"{icon} {title}",
            description=f"**Lý do:** {reason}\n\n`{url}`",
            color=discord.Color.red()
        )
    elif msg.startswith("DOWNLOAD_ERROR:"):
        detail = msg.replace("DOWNLOAD_ERROR:", "")
        embed = discord.Embed(
            title="❌ Không thể tải video",
            description=f"**Lý do:** {detail}",
            color=discord.Color.red()
        )
    elif "timeout" in msg.lower() or "network" in msg.lower():
        embed = discord.Embed(
            title="🌐 Lỗi kết nối mạng",
            description="Bot không thể kết nối để tải audio.",
            color=discord.Color.orange()
        )
    else:
        embed = discord.Embed(
            title="⚠️ Lỗi không xác định",
            description=f"```{msg}```",
            color=discord.Color.orange()
        )
    embed.set_footer(text="Dùng !play để thử lại")
    return embed


# ===== PLAYER VIEW =====
class PlayerView(discord.ui.View):
    def __init__(self, vc, title, thumbnail, ctx):
        super().__init__(timeout=None)
        self.vc = vc
        self.title = title
        self.thumbnail = thumbnail
        self.ctx = ctx
        self.volume = 1.0

    def make_embed(self, status: str, color):
        embed = discord.Embed(
            title=status,
            description=f"**{self.title}**",
            color=color
        )
        if self.thumbnail:
            embed.set_thumbnail(url=self.thumbnail)
        remaining = len(music_queue.get(self.ctx.guild.id, []))
        vol_pct = int(self.volume * 100)
        embed.set_footer(text=f"⏸ Pause  |  ▶️ Resume  |  ⏹ Stop  |  ⏭ Skip  |  🔊 {vol_pct}%  —  Còn {remaining} bài")
        return embed

    @discord.ui.button(label="⏸ Pause", style=discord.ButtonStyle.primary, row=0)
    async def pause_resume(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.vc.is_playing():
            self.vc.pause()
            button.label = "▶️ Resume"
            button.style = discord.ButtonStyle.success
            embed = self.make_embed("⏸ Đã tạm dừng mewing", discord.Color.yellow())
        elif self.vc.is_paused():
            self.vc.resume()
            button.label = "⏸ Pause"
            button.style = discord.ButtonStyle.primary
            embed = self.make_embed("▶️ Nhạc tao phát kiểu sigma", discord.Color.green())
        else:
            await interaction.response.defer()
            return
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="⏭ Skip", style=discord.ButtonStyle.secondary, row=0)
    async def skip_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        for item in self.children:
            item.disabled = True
        embed = discord.Embed(
            title="⏭ Đã skip",
            description=f"~~{self.title}~~",
            color=discord.Color.blurple()
        )
        if self.thumbnail:
            embed.set_thumbnail(url=self.thumbnail)
        await interaction.response.edit_message(embed=embed, view=self)
        self.vc.stop()

    @discord.ui.button(label="⏹ Stop", style=discord.ButtonStyle.danger, row=0)
    async def stop_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        music_queue.pop(interaction.guild_id, None)
        player_state.pop(interaction.guild_id, None)
        if self.vc:
            self.vc.stop()
            await self.vc.disconnect()
        for item in self.children:
            item.disabled = True
        embed = discord.Embed(
            title="⏹ Đã dừng phát",
            description=f"~~{self.title}~~",
            color=discord.Color.red()
        )
        if self.thumbnail:
            embed.set_thumbnail(url=self.thumbnail)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="🔉 -10%", style=discord.ButtonStyle.secondary, row=1)
    async def vol_down(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.volume = max(0.0, round(self.volume - 0.1, 1))
        if self.vc.source and isinstance(self.vc.source, discord.PCMVolumeTransformer):
            self.vc.source.volume = self.volume
        embed = self.make_embed(f"🔉 Âm lượng: {int(self.volume * 100)}%", discord.Color.green())
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="🔊 +10%", style=discord.ButtonStyle.secondary, row=1)
    async def vol_up(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.volume = min(2.0, round(self.volume + 0.1, 1))
        if self.vc.source and isinstance(self.vc.source, discord.PCMVolumeTransformer):
            self.vc.source.volume = self.volume
        embed = self.make_embed(f"🔊 Âm lượng: {int(self.volume * 100)}%", discord.Color.green())
        await interaction.response.edit_message(embed=embed, view=self)


# ===== PLAY NEXT =====
_play_next_running: set[int] = set()

async def play_next(ctx, vc, bot):
    guild_id = ctx.guild.id

    if guild_id in _play_next_running:
        return
    _play_next_running.add(guild_id)

    try:
        queue = music_queue.get(guild_id)

        if not queue:
            player_state.pop(guild_id, None)
            return

        track = queue.popleft()
        msg = await ctx.send(embed=discord.Embed(
            description=f"🔍 Đang tải bài tiếp theo: `{track['title']}`...",
            color=discord.Color.yellow()
        ))

        try:
            loop = asyncio.get_event_loop()
            audio_url, title, thumbnail, http_headers = await loop.run_in_executor(None, get_audio_url, track["url"])

            def after_play(error):

                _log_after(error)
                if guild_id in player_state:
                    asyncio.run_coroutine_threadsafe(play_next(ctx, vc, bot), bot.loop)

            source = make_audio_source(audio_url, http_headers)
            vc.play(source, after=after_play)

            embed = discord.Embed(title="▶️ Đang phát", description=f"**{title}**", color=discord.Color.green())
            if thumbnail:
                embed.set_thumbnail(url=thumbnail)
            remaining = len(music_queue.get(guild_id, []))
            embed.set_footer(text=f"⏸ Pause  |  ▶️ Resume  |  ⏹ Stop  |  ⏭ Skip  |  🔊 100%  —  Còn {remaining} bài")

            view = PlayerView(vc, title, thumbnail, ctx)
            await msg.edit(embed=embed, view=view)
            for emoji in ("⏸️", "▶️", "⏹️", "⏭️"):
                await msg.add_reaction(emoji)

            player_state[guild_id] = {"message_id": msg.id, "vc": vc, "title": title, "thumbnail": thumbnail, "ctx": ctx}

        except Exception as e:
            await msg.edit(embed=parse_error_embed(e, track["url"]))
            _play_next_running.discard(guild_id)
            await play_next(ctx, vc, bot)

    finally:
        _play_next_running.discard(guild_id)


# ===== BR HELPERS =====
def _br_load() -> list[str]:
    try:
        with open(BR_LINKS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return []


def _br_save(links: list[str]):
    with open(BR_LINKS_FILE, "w", encoding="utf-8") as f:
        json.dump(links, f, ensure_ascii=False, indent=2)


br_links: list[str] = _br_load()


# ===== SETUP COG =====
def setup(bot: commands.Bot):
    # ── Reaction handler ──
    @bot.event
    async def on_reaction_add(reaction, user):
        if user.bot:
            return
        guild_id = reaction.message.guild.id
        state = player_state.get(guild_id)
        if not state or reaction.message.id != state["message_id"]:
            return

        vc  = state["vc"]
        ctx = state["ctx"]
        msg = reaction.message
        emoji = str(reaction.emoji)

        if emoji == "⏸️":
            if vc.is_playing():
                vc.pause()
                embed = discord.Embed(title="⏸ Đã tạm dừng", description=f"**{state['title']}**", color=discord.Color.yellow())
                if state["thumbnail"]: embed.set_thumbnail(url=state["thumbnail"])
                await msg.edit(embed=embed)
        elif emoji == "▶️":
            if vc.is_paused():
                vc.resume()
                embed = discord.Embed(title="▶️ Đang phát", description=f"**{state['title']}**", color=discord.Color.green())
                if state["thumbnail"]: embed.set_thumbnail(url=state["thumbnail"])
                await msg.edit(embed=embed)
        elif emoji == "⏹️":
            music_queue.pop(guild_id, None)
            player_state.pop(guild_id, None)
            if vc.is_playing() or vc.is_paused(): vc.stop()
            await vc.disconnect()
            embed = discord.Embed(title="⏹ Đã dừng phát", description=f"~~{state['title']}~~", color=discord.Color.red())
            if state["thumbnail"]: embed.set_thumbnail(url=state["thumbnail"])
            await msg.edit(embed=embed)
            await msg.clear_reactions()
        elif emoji == "⏭️":
            embed = discord.Embed(title="⏭ Đã skip", description=f"~~{state['title']}~~", color=discord.Color.blurple())
            if state["thumbnail"]: embed.set_thumbnail(url=state["thumbnail"])
            await msg.edit(embed=embed)
            await msg.clear_reactions()
            vc.stop()

        try:
            await reaction.remove(user)
        except Exception:
            pass

    # ── !tone (test voice, không qua YouTube) ──
    @bot.command(name="tone")
    async def tone(ctx):
        if not ctx.author.voice:
            return await ctx.send("❌ Vào voice trước đã")
        if ctx.voice_client is None:
            await ctx.author.voice.channel.connect()
        vc = ctx.voice_client
        if vc.is_playing():
            vc.stop()
        src = discord.FFmpegPCMAudio(
            "sine=frequency=440:duration=5",
            executable=FFMPEG_EXE,
            before_options="-f lavfi",
            options="-vn",
        )
        vc.play(src, after=lambda e: print("[tone] xong, lỗi:", e))
        await ctx.send("🔔 Phát tiếng bíp 5 giây")

    # ── !musicdiag ──
    @bot.command(name="musicdiag")
    @commands.is_owner()
    async def music_diag(ctx):
        import importlib.util
        from yt_dlp.version import __version__ as ytdlp_ver
        has = lambda m: importlib.util.find_spec(m) is not None
        ff = FFMPEG_OPTIONS["executable"]
        ff_ok = os.path.isfile(ff) or shutil.which(ff)
        runtime = next(iter(JS_RUNTIME)) if JS_RUNTIME else None
        lines = [
            f"yt-dlp: `{ytdlp_ver}`",
            f"discord.py: `{discord.__version__}`",
            f"PyNaCl: {'✅' if has('nacl') else '❌ pip install PyNaCl'}",
            f"davey (DAVE, bắt buộc cho voice): {'✅' if has('davey') else '❌ pip install davey'}",
            f"ffmpeg: {'✅' if ff_ok else '❌ không tìm thấy'} `{ff}`",
            f"JS runtime: {'✅ ' + runtime if runtime else '❌ chưa có deno/node trong PATH'}",
            f"cookies.txt: {'✅ ' + COOKIE_FILE if COOKIE_FILE else '❌ không thấy (vẫn phát được video công khai)'}",
        ]
        await ctx.send(embed=discord.Embed(title="🔧 Chẩn đoán music", description="\n".join(lines), color=discord.Color.blurple()))

    # ── !voicediag (gõ ngay lúc !tone đang phát) ──
    @bot.command(name="voicediag")
    @commands.is_owner()
    async def voicediag(ctx):
        vc = ctx.voice_client
        if not vc:
            return await ctx.send("Bot chưa ở trong voice")
        c = vc._connection
        ds = c.dave_session
        perms = vc.channel.permissions_for(ctx.guild.me)
        await ctx.send(
            f"connected={vc.is_connected()} playing={vc.is_playing()} latency={vc.latency:.3f}s\n"
            f"speak={perms.speak} server_mute={ctx.guild.me.voice.mute}\n"
            f"dave_version={c.dave_protocol_version} session={'có' if ds else 'không'} "
            f"ready={ds.ready if ds else None} can_encrypt={c.can_encrypt}\n"
            f"privacy_code={vc.voice_privacy_code}"
        )

    # ── !play ──
    @bot.command(name="play", aliases=["p"])
    async def play(ctx, *, url: str):
        if not ctx.author.voice:
            return await ctx.send("❌ Bạn cần vào một **Voice Channel** trước!")
        voice_channel = ctx.author.voice.channel
        if ctx.voice_client is None:
            await voice_channel.connect()
        elif ctx.voice_client.channel != voice_channel:
            await ctx.voice_client.move_to(voice_channel)

        vc = ctx.voice_client
        guild_id = ctx.guild.id

        if vc.is_playing() or vc.is_paused():
            await ctx.send(embed=discord.Embed(
                description="🔀 Đang có nhạc phát — tự động thêm vào queue thay vì dừng bài hiện tại.",
                color=discord.Color.blurple()
            ))
            await add_to_queue(ctx, query=url)
            return

        if is_playlist(url):
            loading = await ctx.send(embed=discord.Embed(description="📋 Đang quét playlist, vui lòng chờ...", color=discord.Color.yellow()))
            try:
                loop = asyncio.get_event_loop()
                tracks = await loop.run_in_executor(None, fetch_playlist, url)
                if not tracks:
                    await loading.edit(embed=discord.Embed(title="🔍 Playlist trống hoặc không hợp lệ", color=discord.Color.red()))
                    return
                if vc.is_playing(): vc.stop()
                music_queue[guild_id] = deque(tracks[1:])
                await loading.edit(embed=discord.Embed(title="📋 Đã tải playlist", description=f"Tìm thấy **{len(tracks)} bài**. Bắt đầu phát...", color=discord.Color.green()))
                first = tracks[0]
                audio_url, title, thumbnail, http_headers = await loop.run_in_executor(None, get_audio_url, first["url"])
                def after_play(error):
                    _log_after(error)
                    if guild_id in player_state:
                        asyncio.run_coroutine_threadsafe(play_next(ctx, vc, bot), bot.loop)
                source = make_audio_source(audio_url, http_headers)
                vc.play(source, after=after_play)
                embed = discord.Embed(title="▶️ Đang phát", description=f"**{title}**", color=discord.Color.green())
                if thumbnail: embed.set_thumbnail(url=thumbnail)
                remaining = len(music_queue.get(guild_id, []))
                embed.set_footer(text=f"⏸ Pause  |  ▶️ Resume  |  ⏹ Stop  |  ⏭ Skip  |  🔊 100%  —  Còn {remaining} bài")
                msg = await ctx.send(embed=embed, view=PlayerView(vc, title, thumbnail, ctx))
                for emoji in ("⏸️", "▶️", "⏹️", "⏭️"): await msg.add_reaction(emoji)
                player_state[guild_id] = {"message_id": msg.id, "vc": vc, "title": title, "thumbnail": thumbnail, "ctx": ctx}
            except Exception as e:
                await loading.edit(embed=parse_error_embed(e, url))
            return

        cleaned_url = clean_url(url)
        music_queue.pop(guild_id, None)
        if vc.is_playing(): vc.stop()
        msg = await ctx.send(embed=discord.Embed(description=f"🔍 Đang tìm: `{cleaned_url}`...", color=discord.Color.yellow()))
        try:
            loop = asyncio.get_event_loop()
            audio_url, title, thumbnail, http_headers = await loop.run_in_executor(None, get_audio_url, cleaned_url)
            def after_play(error):
                _log_after(error)
                asyncio.run_coroutine_threadsafe(play_next(ctx, vc, bot), bot.loop)
            source = make_audio_source(audio_url, http_headers)
            vc.play(source, after=after_play)
            embed = discord.Embed(title="▶️ Đang phát", description=f"**{title}**", color=discord.Color.green())
            if thumbnail: embed.set_thumbnail(url=thumbnail)
            embed.set_footer(text="⏸ Pause  |  ▶️ Resume  |  ⏹ Stop  |  ⏭ Skip  |  🔊 100%")
            view = PlayerView(vc, title, thumbnail, ctx)
            await msg.edit(embed=embed, view=view)
            for emoji in ("⏸️", "▶️", "⏹️", "⏭️"): await msg.add_reaction(emoji)
            player_state[guild_id] = {"message_id": msg.id, "vc": vc, "title": title, "thumbnail": thumbnail, "ctx": ctx}
        except Exception as e:
            await msg.edit(embed=parse_error_embed(e, cleaned_url))

    # ── !queue ──
    @bot.command(name="queue", aliases=["q"])
    async def show_queue(ctx):
        guild_id = ctx.guild.id
        queue = music_queue.get(guild_id)
        if not queue:
            return await ctx.send(embed=discord.Embed(description="📋 Queue đang trống.", color=discord.Color.blurple()))
        lines = [f"`{i}.` {track['title']}" for i, track in enumerate(list(queue)[:15], start=1)]
        await ctx.send(embed=discord.Embed(title=f"📋 Queue — {len(queue)} bài", description="\n".join(lines), color=discord.Color.blurple()))

    # ── !add ──
    @bot.command(name="add", aliases=["a"])
    async def add_to_queue(ctx, *, query: str):
        guild_id = ctx.guild.id
        if ctx.voice_client is None:
            if not ctx.author.voice:
                return await ctx.send("❌ Vào **Voice Channel** trước đi thằng bú cặc!")
            await ctx.author.voice.channel.connect()
        vc = ctx.voice_client
        msg = await ctx.send(embed=discord.Embed(description=f"🔍 Đang tìm cái lồn giả: `{query}`...", color=discord.Color.yellow()))
        try:
            loop = asyncio.get_event_loop()
            cleaned = clean_url(query)
            audio_url, title, thumbnail, _ = await loop.run_in_executor(None, get_audio_url, cleaned)
            if guild_id not in music_queue:
                music_queue[guild_id] = deque()
            music_queue[guild_id].append({"url": cleaned, "title": title, "thumbnail": thumbnail})
            queue_pos = len(music_queue[guild_id])
            embed = discord.Embed(title="➕ Đã thêm vào queue", description=f"**{title}**", color=discord.Color.blurple())
            if thumbnail: embed.set_thumbnail(url=thumbnail)
            embed.set_footer(text=f"Vị trí trong queue: #{queue_pos}")
            await msg.edit(embed=embed)

            if not vc.is_playing() and not vc.is_paused():
                track = music_queue[guild_id].popleft()
                loop2 = asyncio.get_event_loop()
                audio_url2, title2, thumbnail2, http_headers2 = await loop2.run_in_executor(None, get_audio_url, track["url"])
                def after_play(error):
                    _log_after(error)
                    if guild_id in player_state:
                        asyncio.run_coroutine_threadsafe(play_next(ctx, vc, bot), bot.loop)
                source = make_audio_source(audio_url2, http_headers2)
                vc.play(source, after=after_play)
                embed2 = discord.Embed(title="▶️ Đang phát", description=f"**{title2}**", color=discord.Color.green())
                if thumbnail2: embed2.set_thumbnail(url=thumbnail2)
                remaining = len(music_queue.get(guild_id, []))
                embed2.set_footer(text=f"⏸ Pause  |  ▶️ Resume  |  ⏹ Stop  |  ⏭ Skip  |  🔊 100%  —  Còn {remaining} bài")
                msg2 = await ctx.send(embed=embed2, view=PlayerView(vc, title2, thumbnail2, ctx))
                for emoji in ("⏸️", "▶️", "⏹️", "⏭️"): await msg2.add_reaction(emoji)
                player_state[guild_id] = {"message_id": msg2.id, "vc": vc, "title": title2, "thumbnail": thumbnail2, "ctx": ctx}
        except Exception as e:
            await msg.edit(embed=parse_error_embed(e, query))

    # ── !BR ──
    @bot.group(name="BR", invoke_without_command=True)
    async def br_group(ctx):
        if not br_links:
            return await ctx.send(embed=discord.Embed(
                title="🎲 Danh sách BR trống",
                description="Chưa có link nào được lưu.\n\nThêm link bằng: `!BR add <link>`",
                color=discord.Color.orange()
            ))
        populated = [vc for vc in ctx.guild.voice_channels if any(not m.bot for m in vc.members)]
        if not populated:
            return await ctx.send("❌ Không có **Voice Channel** nào đang có người!")
        target_channel = random.choice(populated)
        chosen = random.choice(br_links)
        if ctx.voice_client is None:
            await target_channel.connect()
        elif ctx.voice_client.channel != target_channel:
            await ctx.voice_client.move_to(target_channel)
        vc = ctx.voice_client
        guild_id = ctx.guild.id
        if vc.is_playing() or vc.is_paused(): vc.stop()
        music_queue.pop(guild_id, None)
        await ctx.send(embed=discord.Embed(
            description=f"🎲 Đang phát ngẫu nhiên từ danh sách BR...\n`{chosen}`\n🔊 Đã vào kênh: **{target_channel.name}**",
            color=discord.Color.blurple()
        ))
        cleaned_url = clean_url(chosen)
        msg = await ctx.send(embed=discord.Embed(description=f"🔍 Đang tải: `{cleaned_url}`...", color=discord.Color.yellow()))
        try:
            loop = asyncio.get_event_loop()
            audio_url, title, thumbnail, http_headers = await loop.run_in_executor(None, get_audio_url, cleaned_url)
            def after_play(error):
                _log_after(error)
                asyncio.run_coroutine_threadsafe(play_next(ctx, vc, bot), bot.loop)
            source = make_audio_source(audio_url, http_headers)
            vc.play(source, after=after_play)
            embed = discord.Embed(title="▶️ Đang phát", description=f"**{title}**", color=discord.Color.green())
            if thumbnail: embed.set_thumbnail(url=thumbnail)
            embed.set_footer(text="⏸ Pause  |  ▶️ Resume  |  ⏹ Stop  |  ⏭ Skip  |  🔊 100%")
            view = PlayerView(vc, title, thumbnail, ctx)
            await msg.edit(embed=embed, view=view)
            for emoji in ("⏸️", "▶️", "⏹️", "⏭️"): await msg.add_reaction(emoji)
            player_state[guild_id] = {"message_id": msg.id, "vc": vc, "title": title, "thumbnail": thumbnail, "ctx": ctx}
        except Exception as e:
            await msg.edit(embed=parse_error_embed(e, cleaned_url))

    @br_group.command(name="add")
    async def br_add(ctx, *, url: str = None):
        if not url:
            return await ctx.send("❌ Dùng: `!BR add <link>`")
        url = url.strip()
        if not is_supported_url(url):
            return await ctx.send(embed=discord.Embed(
                title="❌ Link không hợp lệ",
                description=f"Bot chỉ hỗ trợ các domain:\nYouTube, SoundCloud, Facebook, TikTok, Twitch, Vimeo, v.v.\n\nLink bạn nhập: `{url}`",
                color=discord.Color.red()
            ))
        if url in br_links:
            return await ctx.send(embed=discord.Embed(title="⚠️ Link đã có trong danh sách", description=f"`{url}`", color=discord.Color.orange()))
        br_links.append(url)
        _br_save(br_links)
        await ctx.send(embed=discord.Embed(title="✅ Đã thêm link vào danh sách BR", description=f"`{url}`\n\n📋 Tổng cộng: **{len(br_links)} link**", color=discord.Color.green()))

    @br_group.command(name="bo")
    async def br_bo(ctx, *, url: str = None):
        if not url:
            return await ctx.send("❌ Dùng: `!BR bo <link>`")
        url = url.strip()
        if url not in br_links:
            similar = [l for l in br_links if url.lower() in l.lower()]
            if similar:
                listed = "\n".join(f"`{i+1}.` `{l}`" for i, l in enumerate(similar[:5]))
                return await ctx.send(embed=discord.Embed(
                    title="❌ Không tìm thấy link chính xác",
                    description=f"Link `{url}` không có trong danh sách.\n\nCó thể bạn muốn bỏ:\n{listed}\n\nDùng `!BR list` để xem toàn bộ danh sách.",
                    color=discord.Color.red()
                ))
            return await ctx.send(embed=discord.Embed(
                title="❌ Không tìm thấy link",
                description=f"`{url}` không có trong danh sách BR.\n\nDùng `!BR list` để xem toàn bộ danh sách.",
                color=discord.Color.red()
            ))
        br_links.remove(url)
        _br_save(br_links)
        await ctx.send(embed=discord.Embed(title="🗑️ Đã bỏ link khỏi danh sách BR", description=f"`{url}`\n\n📋 Còn lại: **{len(br_links)} link**", color=discord.Color.green()))

    @br_group.command(name="list")
    async def br_list(ctx):
        if not br_links:
            return await ctx.send(embed=discord.Embed(title="📋 Danh sách BR trống", description="Thêm link bằng: `!BR add <link>`", color=discord.Color.orange()))
        per_page = 10
        pages = [br_links[i:i+per_page] for i in range(0, len(br_links), per_page)]
        page_text = "\n".join(f"`{i+1}.` {l}" for i, l in enumerate(pages[0]))
        footer = f"Trang 1/{len(pages)} — Tổng {len(br_links)} link" if len(pages) > 1 else f"Tổng {len(br_links)} link"
        embed = discord.Embed(title="🎲 Danh sách BR", description=page_text, color=discord.Color.blurple())
        embed.set_footer(text=footer)
        await ctx.send(embed=embed)