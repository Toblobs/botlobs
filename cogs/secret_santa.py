import asyncio
import random

from datetime import datetime

import discord
from discord import app_commands
from discord.ext import commands

from cogs import BOT_ID, parse_time_string
from cogs.utils.embeds import basic_embed
from cogs.utils.permissions import is_moderator

from database import reminders
from database.dbio import db

MIN_ENTRANTS = 3

THUMBNAIL = f"https://twemoji.maxcdn.com/v/latest/72x72/{ord("🎁"):x}.png"

def make_pairs(user_ids: list[int]) -> dict[int, int]:

    order = random.sample(user_ids, len(user_ids))
    return {santa: order[(i + 1) % len(order)] for i, santa in enumerate(order)}

async def get_entries(message_id: int) -> dict[int, int | None]:

    cur = await db.conn.execute("SELECT user_id, recipient_id FROM secret_santa WHERE message_id = ?", (message_id,))
    return dict(await cur.fetchall())

class SecretSanta(commands.Cog):

    def __init__(self, bot: commands.Bot, wakeup: asyncio.Event):

        self.bot = bot
        self.wakeup = wakeup
        self.lock = asyncio.Lock()

    async def cog_load(self):

        self.bot.add_view(EntryView(self))
        self.bot.add_view(RevealView(self))

    def embed(self, description: str) -> discord.Embed:

        return basic_embed(title = "Secret Santa", description = description, bot = self.bot, thumbnail = THUMBNAIL)

    @app_commands.command(name = "secret-santa", description = "Starts a Secret Santa that members can enter.")
    @app_commands.guild_only()
    @app_commands.describe(duration = "How long entries stay open, e.g. 1h30m or 3d", details = "A theme or any extra info to show on the message, optional")
    async def secret_santa(self, interaction: discord.Interaction, duration: str, details: app_commands.Range[str, 1, 1000] | None = None):

        if not is_moderator(interaction.user):

            await interaction.response.send_message(embed = self.embed("Only moderators and above can start a Secret Santa."), ephemeral = True)
            return

        try:

            now = datetime.now()
            end = now + parse_time_string(duration)
            if end <= now: raise ValueError("`duration` must be longer than zero.")

        except (ValueError, OverflowError) as e:

            await interaction.response.send_message(embed = self.embed(f"{e}"), ephemeral = True)
            return

        await interaction.response.defer(ephemeral = True)
        timestamp = int(end.timestamp())

        description = f"{interaction.user.mention} is hosting a Secret Santa! Press **Enter** to join.\n> - **Entries Close**: <t:{timestamp}:F> (<t:{timestamp}:R>)"
        if details: description += f"\n> - **Details**: {details}"
        description += "\n\nWhen entries close, I'll DM everyone the person they're gifting."

        message = await interaction.channel.send(embed = self.embed(description), view = EntryView(self))

        await reminders.add_reminder(BOT_ID, timestamp, message.channel.id, message = f"secretsanta:{message.id}")
        self.wakeup.set()

        await interaction.followup.send(embed = self.embed("Secret Santa started."), ephemeral = True)

    async def draw(self, channel_id: int, message_id: int):

        channel = self.bot.get_channel(channel_id) or await self.bot.fetch_channel(channel_id)
        message = await channel.fetch_message(message_id)

        async with self.lock:

            pairs = await get_entries(message_id)

            if not any(pairs.values()):

                entrants = [u for u in pairs if message.guild.get_member(u)]
                pairs = make_pairs(entrants) if len(entrants) >= MIN_ENTRANTS else {}

                await db.conn.execute("DELETE FROM secret_santa WHERE message_id = ?", (message_id,))
                await db.conn.executemany("INSERT INTO secret_santa(message_id, user_id, recipient_id) VALUES (?,?,?)", [(message_id, s, r) for s, r in pairs.items()])
                await db.conn.commit()

        if not pairs:

            await message.edit(view = None)
            await message.reply(embed = self.embed(f"Entries closed, but at least `{MIN_ENTRANTS}` people are needed, so there's no draw this time."))
            return

        await message.edit(view = RevealView(self))
        await message.reply(embed = self.embed(f"Names have been drawn for `{len(pairs)}` people! Check your DMs.\nNo DM? Press **Who am I gifting?** on the message above."))

        for santa_id, recipient_id in pairs.items():

            try: await self.bot.get_user(santa_id).send(embed = self.recipient_embed(recipient_id, message))
            except Exception: pass

    def recipient_embed(self, recipient_id: int, message: discord.Message) -> discord.Embed:

        user = self.bot.get_user(recipient_id)
        name = f" (`{user.name}`)" if user else ""

        return self.embed(f"🤫 You're the Secret Santa for <@{recipient_id}>{name}!\nKeep it a secret. The details are in [the original message]({message.jump_url}).")

class EntryView(discord.ui.View):

    def __init__(self, cog: SecretSanta):

        super().__init__(timeout = None)
        self.cog = cog

    async def update_entry(self, interaction: discord.Interaction, query: str, reply: str):

        message_id = interaction.message.id

        async with self.cog.lock:

            if any((await get_entries(message_id)).values()): reply = "Entries have already closed."

            else:

                await db.conn.execute(query, (message_id, interaction.user.id))
                await db.conn.commit()

            count = len(await get_entries(message_id))

        await interaction.response.send_message(embed = self.cog.embed(f"{reply}\n> - **Entrants**: `{count}`"), ephemeral = True)

    @discord.ui.button(label = "Enter", emoji = "🎁", style = discord.ButtonStyle.success, custom_id = "secret_santa_enter")
    async def enter(self, interaction: discord.Interaction, button: discord.ui.Button):

        await self.update_entry(interaction, "INSERT OR IGNORE INTO secret_santa(message_id, user_id) VALUES (?,?)", "You're in! Keep your DMs open for the draw.")

    @discord.ui.button(label = "Leave", style = discord.ButtonStyle.secondary, custom_id = "secret_santa_leave")
    async def leave(self, interaction: discord.Interaction, button: discord.ui.Button):

        await self.update_entry(interaction, "DELETE FROM secret_santa WHERE message_id = ? AND user_id = ?", "You're not in this Secret Santa.")

class RevealView(discord.ui.View):

    def __init__(self, cog: SecretSanta):

        super().__init__(timeout = None)
        self.cog = cog

    @discord.ui.button(label = "Who am I gifting?", emoji = "🤫", style = discord.ButtonStyle.primary, custom_id = "secret_santa_reveal")
    async def reveal(self, interaction: discord.Interaction, button: discord.ui.Button):

        recipient_id = (await get_entries(interaction.message.id)).get(interaction.user.id)

        if recipient_id: embed = self.cog.recipient_embed(recipient_id, interaction.message)
        else: embed = self.cog.embed("You didn't enter this Secret Santa.")

        await interaction.response.send_message(embed = embed, ephemeral = True)
