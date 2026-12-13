# bot1.py — File mẹ: khởi tạo bot và load tất cả module
import discord
from discord.ext import commands

import music
import dan_chu
import roulette
import pokemon
import ma_soi
import misc
import cam_voice
import giu_ten

TOKEN = ""

intents = discord.Intents.default()
intents.message_content = True
intents.reactions = True
intents.voice_states = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

misc.setup(bot)
music.setup(bot)
dan_chu.setup(bot)
roulette.setup(bot)
pokemon.setup(bot)
ma_soi.setup(bot)
cam_voice.setup(bot)
giu_ten.setup(bot)

bot.run(TOKEN)