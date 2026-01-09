import os
import logging
import os
import json
import time
from typing import List

import asyncio
import discord
from discord.ext import commands
from dotenv import load_dotenv

from openai import OpenAI

# ---------- ЛОГИ ----------

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
    filename="bot.log",
    encoding="utf-8",
)
logger = logging.getLogger("frosti-bot")

# ---------- ЗАГРУЗКА .env ----------

load_dotenv()
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if not DISCORD_TOKEN:
    raise RuntimeError(
        "В .env не найден DISCORD_TOKEN.\n"
        "Создай рядом с bot.py файл .env и добавь строку:\n"
        "DISCORD_TOKEN=ТВОЙ_ТОКЕН_БОТА"
    )

if not OPENAI_API_KEY:
    logger.warning(
        "В .env нет OPENAI_API_KEY — AI-режим не будет работать, "
        "пока ты не добавишь ключ."
    )

# ---------- INTENTS ----------

intents = discord.Intents.default()
intents.message_content = True   # чтобы бот видел текст
intents.members = True           # для welcome/ролей, если захочешь

bot = commands.Bot(command_prefix="!", intents=intents)

auto_reply_enabled: bool = True
BAD_WORDS: List[str] = ["хуй", "пидор", "сука"]  # можешь поменять
slash_synced = False  # чтобы не синкать команды миллион раз
# Глобальные переключатели режимов
ai_enabled: bool = True
music_enabled: bool = True
economy_enabled: bool = True


# ---------- ЭКОНОМИКА (JSON БАЗА) ----------

# ---------- ЭКОНОМИКА (JSON БАЗА) ----------

ECONOMY_FILE = "economy.json"


def load_economy():
    """
    Загружает экономику из JSON.
    Если файл отсутствует или битый — создаёт пустой {} и возвращает его.
    """
    if not os.path.exists(ECONOMY_FILE):
        save_economy({})
        return {}

    try:
        with open(ECONOMY_FILE, "r", encoding="utf-8") as f:
            data = f.read().strip()
            if not data:
                # файл пустой
                save_economy({})
                return {}
            return json.loads(data)
    except Exception:
        # файл повреждён — пересоздаём
        save_economy({})
        return {}


def save_economy(data: dict):
    with open(ECONOMY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


economy: dict = load_economy()


def add_money(user_id: int, amount: int):
    """Добавить пользователю монеты и сразу сохранить в файл."""
    uid = str(user_id)
    economy[uid] = economy.get(uid, 0) + amount
    save_economy(economy)


def get_money(user_id: int) -> int:
    """Получить текущий баланс пользователя."""
    return economy.get(str(user_id), 0)


# ---------- КОНФИГ КАНАЛОВ / РОЛЕЙ ----------

# TODO: сюда вставь ID канала для приветствий, если используешь
WELCOME_CHANNEL_ID = 1341859338092019773  # пример: 123456789012345678

# TODO: ID роли для автороли, если хочешь
AUTO_ROLE_ID = 1458975505305829533  # пример: 987654321098765432

# TODO: сюда вставь ID канала, где бот будет отвечать как ChatGPT
AI_CHANNEL_ID = 1341859983645741166  # ЗАМЕНИ на свой ID канала
# Канал для логов модерации (можно оставить 0, если не нужен)
MOD_LOG_CHANNEL_ID = 1341859338092019774  # сюда вставишь ID канала для логов


# ---------- OpenAI КЛИЕНТ (AI) ----------

client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None


async def generate_ai_reply(user_message: str, username: str) -> str:
    """
    Асинхронно вызывает OpenAI, чтобы не блокировать бота.
    """
    if client is None:
        return "⚠️ AI-режим пока не настроен (нет OPENAI_API_KEY)."

    def _call():
        completion = client.chat.completions.create(
            model="gpt-4o-mini",  # можешь поменять на другой
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Ты дружелюбный, тёплый ассистент, который отвечает "
                        "коротко, по делу, но по-человечески и по-доброму. "
                        "Ты общаешься с пользователем по имени "
                        f"{username} в Discord-сервере."
                    ),
                },
                {
                    "role": "user",
                    "content": user_message,
                },
            ],
        )
        return completion.choices[0].message.content

    # запускаем блокирующий вызов в отдельном потоке
    return await asyncio.to_thread(_call)

# ---------- НАСТРОЙКИ ДЛЯ МУЗЫКИ ----------

# УКАЖИ ПУТЬ К СВОЕМУ ffmpeg.exe
FFMPEG_EXE = r"C:\ffmpeg\bin\ffmpeg.exe"  # замени на свой путь

YDL_OPTIONS = {
    "format": "bestaudio/best",
    "noplaylist": True,
    "quiet": True,
}
FFMPEG_OPTIONS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn",
}

# ---------- ЛОГИ МОДЕРАЦИИ ----------

async def send_mod_log(guild: discord.Guild, title: str, description: str):
    if not MOD_LOG_CHANNEL_ID:
        return  # лог-канал не настроен
    channel = guild.get_channel(MOD_LOG_CHANNEL_ID)
    if channel is None:
        return

    embed = discord.Embed(
        title=title,
        description=description,
        color=0xe74c3c,
    )
    await channel.send(embed=embed)


# ---------- КНОПКИ / ПАНЕЛЬ ----------

class ControlView(discord.ui.View):
    def __init__(self, bot_: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot_

    # ------- КНОПКА: статус -------

    @discord.ui.button(label="Статус бота", style=discord.ButtonStyle.primary)
    async def status_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        ping = round(self.bot.latency * 1000)
        embed = discord.Embed(
            title="Статус бота",
            description="Я живий 😼",
            color=0x2ecc71,
        )
        embed.add_field(name="Пінг", value=f"{ping} ms", inline=True)
        embed.add_field(
            name="AI",
            value="✅" if ai_enabled else "⛔",
            inline=True,
        )
        embed.add_field(
            name="Економіка",
            value="✅" if economy_enabled else "⛔",
            inline=True,
        )
        embed.add_field(
            name="Музика",
            value="✅" if music_enabled else "⛔",
            inline=True,
        )
        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    # ------- КНОПКА: автоответ -------

    @discord.ui.button(label="ON/OFF автоответ", style=discord.ButtonStyle.secondary)
    async def toggle_auto_reply(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        global auto_reply_enabled

        if not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message(
                "⛔ Только для администраторов сервера.",
                ephemeral=True,
            )
            return

        auto_reply_enabled = not auto_reply_enabled
        state = "включен ✅" if auto_reply_enabled else "выключен ⛔"
        embed = discord.Embed(
            title="Автоответчик",
            description=f"Сейчас: **{state}**",
            color=0xf1c40f,
        )
        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    # ------- КНОПКА: AI -------

    @discord.ui.button(label="ON/OFF AI", style=discord.ButtonStyle.danger)
    async def toggle_ai(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        global ai_enabled

        if not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message(
                "⛔ Только для администраторов сервера.",
                ephemeral=True,
            )
            return

        ai_enabled = not ai_enabled
        state = "включен ✅" if ai_enabled else "выключен ⛔"
        embed = discord.Embed(
            title="AI-режим",
            description=f"Сейчас: **{state}**",
            color=0xe74c3c,
        )
        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    # ------- КНОПКА: ЕКОНОМІКА -------

    @discord.ui.button(label="ON/OFF економіка", style=discord.ButtonStyle.success)
    async def toggle_economy(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        global economy_enabled

        if not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message(
                "⛔ Только для администраторов сервера.",
                ephemeral=True,
            )
            return

        economy_enabled = not economy_enabled
        state = "включена ✅" if economy_enabled else "выключена ⛔"
        embed = discord.Embed(
            title="Економіка",
            description=f"Сейчас: **{state}**",
            color=0x27ae60,
        )
        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    # ------- КНОПКА: МУЗИКА -------

    @discord.ui.button(label="ON/OFF музика", style=discord.ButtonStyle.primary)
    async def toggle_music(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        global music_enabled

        if not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message(
                "⛔ Только для администраторов сервера.",
                ephemeral=True,
            )
            return

        music_enabled = not music_enabled
        state = "включена ✅" if music_enabled else "выключена ⛔"
        embed = discord.Embed(
            title="Музичний модуль",
            description=f"Сейчас: **{state}**",
            color=0x2980b9,
        )
        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )


# ---------- СОБЫТИЯ ----------

@bot.event
async def on_ready():
    global slash_synced
    logger.info(f"Вошёл как {bot.user} (ID: {bot.user.id})")
    print(f"✅ Вошёл как {bot.user} (ID: {bot.user.id})")

    if not slash_synced:
        try:
            await bot.tree.sync()
            slash_synced = True
            logger.info("Slash-команды синхронизированы.")
        except Exception as e:
            logger.exception("Ошибка при sync slash-команд: %s", e)


@bot.event
async def on_member_join(member: discord.Member):
    """Приветствие нового участника (если настроен канал/роль)."""
    if not WELCOME_CHANNEL_ID:
        return

    guild = member.guild
    logger.info("Новый участник на сервере %s: %s", guild.name, member)

    channel = guild.get_channel(WELCOME_CHANNEL_ID)
    if channel is None:
        logger.warning("Канал с ID %s не найден", WELCOME_CHANNEL_ID)
        return

    if AUTO_ROLE_ID:
        role = guild.get_role(AUTO_ROLE_ID)
        if role is not None:
            try:
                await member.add_roles(role, reason="Автороль при входе")
            except discord.Forbidden:
                logger.warning("Нет прав выдать роль %s", role.name)
        else:
            logger.warning("Роль с ID %s не найдена", AUTO_ROLE_ID)

    embed = discord.Embed(
        title="Новий гість 💫",
        description=f"Ласкаво просимо, {member.mention}!",
        color=0x00b894,
    )
    embed.add_field(
        name="Ми раді, що ти тут",
        value=f"Ти став(ла) {len(guild.members)}-м учасником сервера **{guild.name}** ✨",
        inline=False,
    )
    embed.set_thumbnail(url=member.display_avatar.url)

    await channel.send(embed=embed)


@bot.event
async def on_message(message: discord.Message):
    global auto_reply_enabled

    if message.author.bot:
        return

    # ----- AI-КАНАЛ -----
        if message.channel.id == 1341859338092019774:
        # игнорируем команды с префиксом, чтобы !ping и т.п. не ловились как AI
         if message.content.startswith("!"):
            await bot.process_commands(message)
            return

        # чтобы было видно, что бот "увидел" сообщение
        try:
            await message.add_reaction("🤔")
        except discord.Forbidden:
            pass

        # если нет API-ключа — честно говорим об этом
        if client is None:
            await message.reply(
                "⚠️ AI-режим ещё не настроен. Додай OPENAI_API_KEY в `.env`.",
                mention_author=False,
            )
            return

        try:
            # показываем, что бот "печатает"
            async with message.channel.typing():
                reply_text = await generate_ai_reply(
                    user_message=message.content,
                    username=str(message.author),
                )
        except Exception as e:
            logger.exception("Ошибка при запросе к OpenAI: %s", e)
            await message.reply(
                "🥲 В мене трапилась помилка при зверненні до ШІ. "
                "Спробуй ще раз трохи пізніше.",
                mention_author=False,
            )
            return

        # отправляем ответ
        await message.reply(reply_text, mention_author=False)
        return


    # ----- ОБЫЧНЫЕ КАНАЛЫ: модерация + автоответчик + команды -----

    content_lower = message.content.lower()

    # простой автомод
    if any(bad in content_lower for bad in BAD_WORDS):
        try:
            await message.delete()
        except discord.Forbidden:
            pass
        warning = await message.channel.send(
            f"{message.author.mention}, давай без такого 🙃",
        )
        await warning.delete(delay=5)
        logger.info(
            "Удалено сообщение от %s: %r", message.author, message.content
        )
        return

    # автоответчик
    if auto_reply_enabled:
        if content_lower == "привет":
            await message.channel.send(f"Привет, {message.author.mention} 👋")
        elif content_lower == "как дела?":
            await message.channel.send("Живу в консолі, дихаю логами 😼")

    await bot.process_commands(message)


# ---------- ПРЕФИКС-КОМАНДЫ (!) ----------

@bot.command(name="ping")
async def ping_cmd(ctx: commands.Context):
    """!ping — красивый embed с пингом"""
    ping = round(bot.latency * 1000)

    embed = discord.Embed(
        title="🏓 Pong!",
        description="Я на связи.",
        color=0x9b59b6,
    )
    embed.add_field(name="Пінг", value=f"`{ping} ms`", inline=True)
    embed.add_field(name="Сервер", value=ctx.guild.name if ctx.guild else "ЛС", inline=True)
    embed.set_footer(text=f"Вызвал: {ctx.author}", icon_url=ctx.author.display_avatar.url)

    await ctx.send(embed=embed)


@bot.command(name="say")
async def say_cmd(ctx: commands.Context, *, text: str):
    """!say текст — бот повторяет"""
    await ctx.send(text)


@bot.command(name="panel")
async def panel_cmd(ctx: commands.Context):
    """Открыть панель управления с кнопками"""
    view = ControlView(bot)
    embed = discord.Embed(
        title="Панель управления ботом ✨",
        description="Кнопки ниже — только для тебя 😉",
        color=0x1abc9c,
    )
    await ctx.send(embed=embed, view=view)


@bot.command(name="info")
async def info_cmd(ctx: commands.Context):
    """!info — информация о боте (красивый embed)"""
    embed = discord.Embed(
        title="Про бота",
        description="Твой персональный Discord-ассистент 😼",
        color=0xe67e22,
    )
    embed.add_field(name="Автор", value="Фростик 🐾", inline=True)
    embed.add_field(name="Префикс", value="`!`", inline=True)
    embed.add_field(
        name="Основные команды",
        value="`!ping`, `!panel`, `!info`, `!say` и AI-чат в спецканале",
        inline=False,
    )
    if bot.user and bot.user.display_avatar:
        embed.set_thumbnail(url=bot.user.display_avatar.url)

    embed.set_footer(text="Люблю, когда код работает красиво 💜")
    await ctx.send(embed=embed)

# ---------- SLASH: ЭКОНОМИКА ----------

# ---------- ПРЕФИКС: МОДЕРАЦИЯ ----------

@bot.command(name="clear")
@commands.has_permissions(manage_messages=True)
async def clear_cmd(ctx: commands.Context, amount: int):
    """
    !clear N — удалить N сообщений в этом канале (плюс команду).
    Пример: !clear 10
    """
    if amount <= 0:
        await ctx.send("Укажи число сообщений > 0 🙃")
        return

    deleted = await ctx.channel.purge(limit=amount + 1)
    await ctx.send(f"🧹 Удалено **{len(deleted) - 1}** сообщений.", delete_after=5)

    await send_mod_log(
        ctx.guild,
        "Очистка сообщений",
        f"{ctx.author.mention} очистил **{len(deleted) - 1}** сообщений в {ctx.channel.mention}.",
    )


@clear_cmd.error
async def clear_cmd_error(ctx: commands.Context, error: commands.CommandError):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("⛔ Тебе нужны права **Управление сообщениями**.", delete_after=5)
    else:
        raise error


# ---------- SLASH: ЭКОНОМИКА ----------

@bot.tree.command(name="balance", description="Показать твой баланс")
async def balance_slash(interaction: discord.Interaction):
    user = interaction.user
    coins = get_money(user.id)

    embed = discord.Embed(
        title="💰 Твой баланс",
        description=f"У тебя **{coins}** монет.",
        color=0xf1c40f,
    )
    embed.set_footer(text=f"Запрос от {user}", icon_url=user.display_avatar.url)

    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="daily", description="Получить ежедневный бонус (раз в 24 часа)")
async def daily_slash(interaction: discord.Interaction):
    user = interaction.user
    now = int(time.time())

    cooldowns_file = "daily_cooldowns.json"

    # Загружаем/создаём файл кулдаунов
    if os.path.exists(cooldowns_file):
        try:
            with open(cooldowns_file, "r", encoding="utf-8") as f:
                raw = f.read().strip()
                if raw:
                    cooldowns = json.loads(raw)
                else:
                    cooldowns = {}
        except Exception:
            cooldowns = {}
    else:
        cooldowns = {}

    last_time = cooldowns.get(str(user.id), 0)
    cooldown = 60 * 60 * 24  # 24 часа

    if now - last_time < cooldown:
        remaining = cooldown - (now - last_time)
        hours = remaining // 3600
        minutes = (remaining % 3600) // 60
        await interaction.response.send_message(
            f"⏳ Ты уже получал daily. Осталось: **{hours}ч {minutes}м**",
            ephemeral=True,
        )
        return

    # Выдаём бонус
    bonus = 100
    add_money(user.id, bonus)

    cooldowns[str(user.id)] = now
    with open(cooldowns_file, "w", encoding="utf-8") as f:
        json.dump(cooldowns, f, indent=4, ensure_ascii=False)

    await interaction.response.send_message(
        f"🎁 Ты получил ежедневный бонус: **{bonus} монет**!",
        ephemeral=True,
    )


@bot.tree.command(name="give", description="Выдать монеты пользователю (только админам)")
async def give_slash(
    interaction: discord.Interaction,
    member: discord.Member,
    amount: int,
):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message(
            "⛔ У тебя нет прав администратора.",
            ephemeral=True,
        )
        return

    if amount == 0:
        await interaction.response.send_message(
            "Нельзя выдать 0 монет 🙃",
            ephemeral=True,
        )
        return

    add_money(member.id, amount)

    await interaction.response.send_message(
        f"💸 Выдано **{amount} монет** пользователю {member.mention}.",
        ephemeral=True,
    )


@bot.tree.command(name="profile", description="Показать красивый профиль")
async def profile_slash(interaction: discord.Interaction):
    user = interaction.user
    coins = get_money(user.id)

    embed = discord.Embed(
        title=f"Профиль {user.name}",
        color=0x9b59b6,
    )
    embed.add_field(name="Монеты", value=f"💰 {coins}", inline=True)
    embed.add_field(name="ID", value=user.id, inline=True)
    embed.set_thumbnail(url=user.display_avatar.url)

    await interaction.response.send_message(embed=embed, ephemeral=True)

# ---------- SLASH-КОМАНДЫ (/) ----------

@bot.tree.command(name="ping", description="Проверка отклика бота")
async def ping_slash(interaction: discord.Interaction):
    ping = round(bot.latency * 1000)

    embed = discord.Embed(
        title="🏓 Pong! (slash)",
        description="Slash-команда теж працює 😉",
        color=0x9b59b6,
    )
    embed.add_field(name="Пінг", value=f"`{ping} ms`", inline=True)

    await interaction.response.send_message(
        embed=embed,
        ephemeral=True,
    )


@bot.tree.command(name="hello", description="Поздороваться с ботом")
async def hello_slash(interaction: discord.Interaction):
    user = interaction.user
    embed = discord.Embed(
        title="Привіт 🌙",
        description=f"Рада бачити тебе, {user.mention}",
        color=0x3498db,
    )
    await interaction.response.send_message(
        embed=embed,
        ephemeral=True,
    )


# ---------- SLASH: МОДЕРАЦИЯ ----------

@bot.tree.command(name="kick", description="Кикнуть участника (только модераторам)")
async def kick_slash(
    interaction: discord.Interaction,
    member: discord.Member,
    reason: str = "Без причины",
):
    if not interaction.user.guild_permissions.kick_members:
        await interaction.response.send_message(
            "⛔ У тебя нет права **Кикать участников**.",
            ephemeral=True,
        )
        return

    try:
        await member.kick(reason=reason)
    except discord.Forbidden:
        await interaction.response.send_message(
            "Я не могу кикнуть этого пользователя (нет прав или роль выше).",
            ephemeral=True,
        )
        return

    await interaction.response.send_message(
        f"👢 {member.mention} кикнут. Причина: **{reason}**",
        ephemeral=True,
    )

    await send_mod_log(
        interaction.guild,
        "Кик",
        f"{interaction.user.mention} кикнул {member.mention}.\nПричина: **{reason}**",
    )


@bot.tree.command(name="ban", description="Забанить участника (только модераторам)")
async def ban_slash(
    interaction: discord.Interaction,
    member: discord.Member,
    reason: str = "Без причины",
):
    if not interaction.user.guild_permissions.ban_members:
        await interaction.response.send_message(
            "⛔ У тебя нет права **Банить участников**.",
            ephemeral=True,
        )
        return

    try:
        await member.ban(reason=reason, delete_message_days=1)
    except discord.Forbidden:
        await interaction.response.send_message(
            "Я не могу забанить этого пользователя (нет прав или роль выше).",
            ephemeral=True,
        )
        return

    await interaction.response.send_message(
        f"🔨 {member.mention} забанен. Причина: **{reason}**",
        ephemeral=True,
    )

    await send_mod_log(
        interaction.guild,
        "Бан",
        f"{interaction.user.mention} забанил {member.mention}.\nПричина: **{reason}**",
    )


# ---------- ЗАПУСК ----------

if __name__ == "__main__":
    bot.run(DISCORD_TOKEN)
