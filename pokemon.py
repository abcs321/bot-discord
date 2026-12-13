# pokemon.py — Tính năng đoán Pokémon qua hint Pokétwo
import discord
from discord.ext import commands
import asyncio
import re
import unicodedata

POKETWO_ID = 716390085896962058

# ── Cache hint theo channel_id ──
# Mỗi khi có tin nhắn chứa hint → lưu vào đây
# key: channel_id, value: pattern string
_hint_cache: dict[int, str] = {}


def _load_pokemon_names(filepath: str = "pokemon.txt") -> list[str]:
    names: list[str] = []
    try:
        with open(filepath, encoding="utf-8") as f:
            for line in f:
                name = line.strip()
                if name:
                    names.append(name)
    except FileNotFoundError:
        pass
    return names


POKEMON_NAMES: list[str] = _load_pokemon_names()


# ── Regex: match nhiều dạng hint nhất có thể ──
# Pokétwo gửi dạng: "The pokémon is D_s___."
# gay (APP) gửi y chang nhưng author.bot có thể False
HINT_PATTERN = re.compile(
    r"the\s+pok.mon\s+is\s+([A-Za-z0-9_♂♀'.\-: ]+?)\.?\s*$",
    re.IGNORECASE | re.MULTILINE
)


def _extract_hint_from_text(text: str) -> str | None:
    """Thử extract hint pattern từ một đoạn text bất kỳ."""
    if not text:
        return None
    # Normalize unicode (xử lý é dạng NFD vs NFC)
    text = unicodedata.normalize("NFC", text)
    m = HINT_PATTERN.search(text)
    if m:
        raw = m.group(1).strip()
        # Phải có ít nhất 1 ký tự _ (đây là hint, không phải tên thật)
        if "_" in raw:
            return raw
    return None


def _extract_hint_from_message(msg: discord.Message) -> str | None:
    """Extract hint từ mọi phần của một Message object."""
    # 1. content (plain text)
    result = _extract_hint_from_text(msg.content or "")
    if result:
        return result

    # 2. embeds
    for emb in msg.embeds:
        for chunk in [emb.title, emb.description]:
            result = _extract_hint_from_text(chunk or "")
            if result:
                return result
        for field in emb.fields:
            result = _extract_hint_from_text(field.value or "")
            if result:
                return result

    return None


def _parse_hint_tokens(raw: str) -> list:
    tokens = []
    for ch in raw:
        if ch == "_":
            tokens.append(None)
        else:
            tokens.append(ch.lower())
    return tokens


def _match_hint_scored(tokens: list) -> list[tuple[int, str]]:
    pat_len = len(tokens)
    fixed = [(i, ch) for i, ch in enumerate(tokens) if ch is not None]
    results = []
    for name in POKEMON_NAMES:
        if len(name) != pat_len:
            continue
        name_lower = name.lower()
        score = sum(1 for i, ch in fixed if name_lower[i] == ch)
        if fixed and score == 0:
            continue
        results.append((score, name))
    results.sort(key=lambda x: -x[0])
    return results


def _build_result_embed(pattern: str) -> discord.Embed:
    tokens = _parse_hint_tokens(pattern)
    scored = _match_hint_scored(tokens)
    fixed_count = sum(1 for ch in tokens if ch is not None)
    pat_len = len(tokens)
    readable = "".join(ch if ch is not None else "_" for ch in tokens)

    embed = discord.Embed(title=f"🎯 Hint: `{readable}`")
    embed.description = f"Độ dài: **{pat_len} ký tự** | Ký tự lộ: **{fixed_count}**"

    if not scored:
        embed.add_field(
            name="❌ Không tìm thấy Pokémon nào khớp độ dài",
            value=f"Không có Pokémon nào có **{pat_len} ký tự** trong database.",
            inline=False
        )
        embed.color = discord.Color.red()
        embed.set_footer(text=f"{len(POKEMON_NAMES)} Pokémon trong database")
        return embed

    max_score = scored[0][0]
    best = [(s, n) for s, n in scored if s == max_score]
    rest = [(s, n) for s, n in scored if s < max_score]

    if len(best) == 1 and max_score == fixed_count and fixed_count > 0:
        embed.color = discord.Color.green()
        embed.add_field(name="✅ Đáp án chắc chắn", value=f"`{best[0][1]}`", inline=False)
        embed.add_field(name="⚡ Lệnh bắt", value=f"`<@{POKETWO_ID}> c {best[0][1]}`", inline=False)
    elif len(best) <= 5:
        embed.color = discord.Color.gold()
        names_str = "\n".join(f"`{n}` — {s}/{fixed_count} ký tự khớp" for s, n in best)
        embed.add_field(name=f"🥇 Khả năng cao nhất ({len(best)} Pokémon)", value=names_str, inline=False)
        if len(best) == 1:
            embed.add_field(name="⚡ Lệnh bắt", value=f"`<@{POKETWO_ID}> c {best[0][1]}`", inline=False)
    else:
        embed.color = discord.Color.gold()
        names_str = "\n".join(f"`{n}`" for _, n in best[:10])
        if len(best) > 10:
            names_str += f"\n*... và {len(best) - 10} Pokémon khác*"
        embed.add_field(
            name=f"🥇 Khả năng cao nhất — {max_score}/{fixed_count} ký tự khớp ({len(best)} Pokémon)",
            value=names_str,
            inline=False
        )

    if rest and len(best) <= 5:
        second_score = rest[0][0]
        second = [(s, n) for s, n in rest if s == second_score]
        if second and second_score > 0:
            names_str2 = "\n".join(f"`{n}`" for _, n in second[:5])
            if len(second) > 5:
                names_str2 += f"\n*... và {len(second) - 5} Pokémon khác*"
            embed.add_field(
                name=f"🥈 Khả năng thứ hai — {second_score}/{fixed_count} ký tự khớp",
                value=names_str2,
                inline=False
            )

    embed.set_footer(
        text=f"{len(scored)} ứng viên cùng độ dài {pat_len} • {len(POKEMON_NAMES)} Pokémon trong database"
    )
    return embed


def setup(bot: commands.Bot):

    # ── Listener: cache mọi hint ngay khi nhận được ──
    @bot.listen("on_message")
    async def _cache_hint(msg: discord.Message):
        """Lắng nghe mọi tin nhắn, cache hint vào _hint_cache."""
        if msg.author.id == bot.user.id:
            return
        hint = _extract_hint_from_message(msg)
        if hint:
            _hint_cache[msg.channel.id] = hint

    # ── Command !pkm ──
    @bot.command(name="pkm")
    async def pkm(ctx: commands.Context):
        """
        !pkm — Tìm Pokémon từ hint của Pokétwo.
        Có thể gọi trước hoặc sau khi Pokétwo đã gửi hint.
        """

        # ── Bước 1: Kiểm tra cache (hint vừa nhận realtime) ──
        cached = _hint_cache.get(ctx.channel.id)
        if cached:
            del _hint_cache[ctx.channel.id]
            await ctx.send(embed=_build_result_embed(cached))
            return

        # ── Bước 2: Không có cache → chờ hint mới tối đa 20 giây ──
        status_msg = await ctx.send(embed=discord.Embed(
            title="⏳ Đang chờ hint từ Pokétwo...",
            description="Hãy gọi hint từ Pokétwo ngay bây giờ.\nBot sẽ tự động phân tích trong **20 giây**.",
            color=discord.Color.blurple()
        ))

        # Dùng asyncio.Event để đồng bộ giữa listener và command
        found_event = asyncio.Event()
        found_pattern: list[str] = []  # dùng list để mutate từ inner function

        async def _wait_hint(msg: discord.Message):
            if msg.channel.id != ctx.channel.id:
                return
            if msg.author.id == bot.user.id:
                return
            hint = _extract_hint_from_message(msg)
            if hint:
                found_pattern.clear()
                found_pattern.append(hint)
                found_event.set()

        bot.add_listener(_wait_hint, "on_message")
        try:
            await asyncio.wait_for(found_event.wait(), timeout=20.0)
            await status_msg.delete()
            await ctx.send(embed=_build_result_embed(found_pattern[0]))
        except asyncio.TimeoutError:
            await status_msg.edit(embed=discord.Embed(
                title="❓ Pokétwo không phản hồi",
                description="Không nhận được hint trong **20 giây**.\nHãy thử `!pkm` lại sau khi gọi hint.",
                color=discord.Color.orange()
            ))
        finally:
            bot.remove_listener(_wait_hint, "on_message")