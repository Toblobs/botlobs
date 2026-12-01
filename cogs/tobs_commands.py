# cogs > tobs_commands.py // @toblobs // 21.03.26

from datetime import timedelta
from zoneinfo import ZoneInfo
import time
from .__init__ import *
import ast

import pty

import re
import io
import asyncio
import textwrap

from typing import List, Tuple

from discord import app_commands
from discord.ext import commands
from discord.utils import remove_markdown, escape_mentions

import numpy as np
import random

from database.dbio import db

from cogs import get_top_colored_role, upload_asset
from cogs.utils.embeds import basic_embed
from cogs.utils.permissions import *
from cogs.utils.music import *

from database import users, statuses

from cogs.general_commands import send_about, send_introduction
from cogs.utils.emoji import *

class TobsCommands(commands.Cog):
    
    def __init__(self, bot: commands.Bot, wakeup: asyncio.Event, views):
        
        self.bot = bot # type: ignore
        self.wakeup = wakeup
        self.intro_view = views[0]
        self.reaction_views = [views[1], views[2], views[3], views[4], views[5]]
        
    ### generally used submodule
    def generate_progress_bar(self, percent: float, size: Tuple[int, int] = (512, 32)) -> io.BytesIO:

        gen_cog = self.bot.get_cog("GeneralCommands") # type: ignore
        
        width, height = size
        
        img = Image.new("RGB", size, (30, 33, 36))
        fill_width = int(width * max(0.0, min(100.0, percent)) / 100.0)

        if fill_width > 0:
            
            gradient = Image.open(gen_cog.generate_color_image(size, ["b775db", "8205c1"]))
            img.paste(gradient.crop((0, 0, fill_width, height)), (0, 0))

        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        buffer.seek(0)
        return buffer

    ### commands
    
    # /status
    @app_commands.command(name = "status", description = "View the daily status update history.")
    @app_commands.describe(date = "The date to look for in YYYY-MM-DD format, optional", num = "The status number to look for, optional", match = "The first matching text to look for, optional", modify = "Modify a previous status when given date or num, optional")
    async def status(self, interaction: discord.Interaction, num: int | None = None, date: str | None = None, match: str | None = None, modify: str | None = None):
        
        await interaction.response.defer()

        guild = self.bot.get_guild(int(GUILD_ID)) # type: ignore
        toblobs_role = guild.get_role(TOBLOBS_ROLE) # type: ignore
        
        if not toblobs_role in interaction.user.roles: # type: ignore
            await interaction.followup.send(embed = basic_embed(title = "Error Encountered!", description = f"This command is reserved for {toblobs_role.mention}.", bot = self.bot), ephemeral = True, allowed_mentions = discord.AllowedMentions(roles = True)) # type: ignore
            return
        
        if num == date == match == None:
            await interaction.followup.send(embed = basic_embed(title = "Error Encountered!", description = f"At least one of `num`, `date` and `match` must be provided.", bot = self.bot), ephemeral = True) # type: ignore
            return
        
        timestamp = None
        
        if date:
            
            try: 
                _date = datetime.strptime(date, "%Y-%m-%d")
                timestamp = int(_date.timestamp())
            
            except ValueError: 
                
                await interaction.followup.send(embed = basic_embed(title = "Error Encountered!", description = f"`date` is invalid and must be in `YYYY-MM-DD` format.", bot = self.bot), ephemeral = True) # type: ignore
                return

        if not modify:
            
            status = await statuses.get_status(num, timestamp, match)
            
            if not status:
                
                await interaction.followup.send(embed = basic_embed(title = "Error Encountered!", description = f"Could not find this status with the provided arguments.", bot = self.bot), ephemeral = True) # type: ignore
                return
                
            text = status[2] # type: ignore
            emoji = content = None
            
            if text:
                emoji = text.split(':')[1]
                content = text.split(':')[2]
                
            await interaction.followup.send(embed = basic_embed(title = "Daily Statuses", description = f"### Daily Status #{status[0]}\n> - **Status Date**: <t:{status[1]}:D>\n> - **Status Text**: {content if content else ""}\n> - **Status Emoji**: {":" + emoji + ":" if emoji else ""}", bot = self.bot), ephemeral = True) # type: ignore
            
        elif modify:
            
            status = await statuses.get_status(num, timestamp, match)
            
            if not status:
                
                await interaction.followup.send(embed = basic_embed(title = "Error Encountered!", description = f"Could not find this status with the provided arguments.", bot = self.bot), ephemeral = True) # type: ignore
                return
            
            text = status[2] # type: ignore
            emoji = content = None
            
            if text:
                emoji = text.split(':')[1]
                content = text.split(':')[2]
                
            n = status[0]
            await statuses.update_status(n, f":{emoji}:" + modify)
            
            await interaction.followup.send(embed = basic_embed(title = "Daily Statuses", description = f"Status updated.", bot = self.bot), ephemeral = True) # type: ignore        
    
    # /bot
    @app_commands.command(name = "bot", description = "Manage the Botlobs container and service.")
    @app_commands.describe(action = "Restart, update or view logs for the bot.", lines = "Number of lines to display, max 100.")
    @app_commands.choices(action = [app_commands.Choice(name = "Restart", value = "restart"), app_commands.Choice(name = "Update", value = "update"), app_commands.Choice(name = "Logs", value = "logs"),])
    async def bot(self, interaction: discord.Interaction, action: app_commands.Choice[str], lines: int = 30):
        
        guild = self.bot.get_guild(int(GUILD_ID)) # type: ignore
        toblobs_role = guild.get_role(TOBLOBS_ROLE) # type: ignore

        if not toblobs_role in interaction.user.roles: # type: ignore

            await interaction.response.send_message(
                embed = basic_embed(
                    title = "Error Encountered!",
                    description = f"This command is reserved for {toblobs_role.mention}.",
                    bot = self.bot, # type: ignore
                ),
                allowed_mentions = discord.AllowedMentions(roles = True)
            )

            return

        await interaction.response.defer(ephemeral = True)

        lines = max(1, min(lines, 100))

        if action.value == "logs":
        
            process = await asyncio.create_subprocess_exec("journalctl", "-u", "botlobs", "-n", str(lines), "--no-pager", "-o", "cat", stdout = asyncio.subprocess.PIPE, stderr = asyncio.subprocess.PIPE)
            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                
                error = stderr.decode(errors = "replace")
                await interaction.followup.send(embed = basic_embed(title = "Error Encountered!", description = f"Could not retrieve Botlobs logs.\n\n```text\n{error[:3000]}\n```", bot = self.bot)) # type: ignore 
                return

            logs = stdout.decode(errors = "replace").strip()
            if not logs: logs = "No log entries found."
            logs = logs[-3500:]

            await interaction.followup.send(embed = basic_embed(title = "Botlobs Logs", description = f"Latest **{lines}** journal entries:\n\n```text\n{logs}\n```", bot = self.bot)) # type: ignore

            return

        elif action.value == "restart":
            
            unit_name = f"botlobs-discord-restart-{interaction.id}"

            await interaction.followup.send(embed = basic_embed(title = "Botlobs", description = "Restarting Botlobs...", bot = self.bot), ephemeral = True) # type: ignore
            await asyncio.create_subprocess_exec("systemd-run", f"--unit={unit_name}", "--on-active=2s", "/usr/bin/systemctl", "restart", "botlobs")
            return

        elif action.value == "update":
            
            unit_name = f"botlobs-discord-update-{interaction.id}"

            await interaction.followup.send(embed = basic_embed(title = "Botlobs", description = "Pulling the latest version from GitHub and restarting Botlobs...", bot = self.bot)) # type: ignore
            await asyncio.create_subprocess_exec("systemd-run", f"--unit={unit_name}", "--on-active=2s", "/usr/local/bin/update-botlobs")
            return

    # /metrics-flush
    @app_commands.command(name = "metrics-flush", description = "Resend startup embeds.")
    @app_commands.describe(send_embeds = "Send the startup embeds in relevant channels.")
    async def metrics_flush(self, interaction: discord.Interaction, send_embeds: bool = True):
        
        guild = self.bot.get_guild(int(GUILD_ID)) # type: ignore
        toblobs_role = guild.get_role(TOBLOBS_ROLE) # type: ignore

        if not toblobs_role in interaction.user.roles: # type: ignore

            await interaction.response.send_message(
                embed = basic_embed(
                    title = "Error Encountered!",
                    description = f"This command is reserved for {toblobs_role.mention}.",
                    bot = self.bot # type: ignore
                ),
                ephemeral = True,
                allowed_mentions = discord.AllowedMentions(roles = True)
            )

            return

        await interaction.response.defer()
        
        if send_embeds:
            
            metrics_channel = guild.get_channel(METRICS_CHANNEL) # type: ignore
            
            e = basic_embed(title = "Set Your Introduction",
                            description = "Welcome to the server!\nThis is where you can set your introduction (you can also use `/introduce` manually). In the form, add your:\n> - **About Me** with some basic info about yourself.\n> - **Birthdate** in the format (DD-MM), like `24-07`.\n> - **Country** being a Unicode country emoji, check out [Emojipedia](https://emojipedia.org/flag-united-kingdom) as an example.\nTo set the introduction, just click on the button below.",
                            bot = self.bot # type: ignore
            )
            
            await metrics_channel.send(content = "", file = discord.File(BANNER_PATH  / "introductions-banner-wide.png")) # type: ignore     
            await metrics_channel.send(embed = e, view = self.intro_view) # type: ignore
            
            await metrics_channel.send(content = "", file = discord.File(BANNER_PATH  / "reaction-roles-banner-wide.png")) # type: ignore     
            
            misc_channel = guild.get_channel(1140032670001275000) # type: ignore
            events_channel = guild.get_channel(1140054643729252422) # type: ignore
            
            misc_role = guild.get_role(1154296386469232693) # type: ignore
            event_role = guild.get_role(1154296321897926676) # type: ignore
            
            shades_role = guild.get_role(SHADES_ROLE) # type: ignore
            
            red_tie_role = guild.get_role(1140058151127887893) # type: ignore
            tangerina_role = guild.get_role(1140058044215066734) # type: ignore
            scottish_xanadu_role = guild.get_role(1140057941010022451) # type: ignore
            
            shades_plus_role = guild.get_role(SHADES_PLUS_ROLE) # type: ignore
            
            saffron_shades_role = guild.get_role(1237465948055933059) # type: ignore
            tealoblobs_role = guild.get_role(1237465819450179674) # type: ignore
            carmine_cuffs_role = guild.get_role(1237465605230035056) # type: ignore
            
            shades_plus_plus_role = guild.get_role(SHADES_PLUS_PLUS_ROLE) # type: ignore
            
            tobluebs_role = guild.get_role(1237473082923286528) # type: ignore
            blossom_blitz_role = guild.get_role(1237474170624016527) # type: ignore
            celadon_cultist_role = guild.get_role(1237474304229113908) # type: ignore
            
            e_1 = basic_embed(title = "Announcements Roles",
                            description = f"Press the {get_emoji("miscannouncements")} button for {misc_role.mention} in {misc_channel.mention} about minor pieces of news or achievements by server members.\n\nPress the {get_emoji("eventannouncements")} button for {event_role.mention} in {events_channel.mention} for keeping up to date with official server events and giveaways.", # type: ignore
                            bot = self.bot # type: ignore
            )
            
            e_2 = basic_embed(title = "Topical Roles",
                            description = f"Press the following buttons to be pinged for a certain topic/niche:\n> - {get_emoji("videogames")} | **Video Games**\n> - {get_emoji("algodoo")} | **Algodoo**\n> - {get_emoji("artandcreatives")} | **Art and Creatives**\n> - {get_emoji("music")} | **Music**\n> - {get_emoji("writingandbooks")} | **Writing and Books**\n> - {get_emoji("sports")} | **Sports**\n> - {get_emoji("pollnotifs")} | **Poll Notifications**\n ", # type: ignore
                            bot = self.bot # type: ignore
            ) 
            
            e_3 = basic_embed(title = "Shades (Level 25) Roles",
                            description = f"Press the following buttons to assign or swap your {shades_role.mention} {get_emoji("shades")} level up role:\n> - {get_emoji("redtie")} | {red_tie_role.mention}\n> - {get_emoji("tangerina")} | {tangerina_role.mention}\n> - {get_emoji("scottishxanadu")} | {scottish_xanadu_role.mention}", # type: ignore
                            bot = self.bot # type: ignore
            )
            
            e_4 = basic_embed(title = "Shades+ (Level 40) Roles",
                            description = f"Press the following buttons to assign or swap your {shades_plus_role.mention} {get_emoji("shadesplus")} level up role:\n> - {get_emoji("saffronshades")} | {saffron_shades_role.mention}\n> - {get_emoji("tealoblobs")} | {tealoblobs_role.mention}\n> - {get_emoji("carminecuffs")} | {carmine_cuffs_role.mention}", # type: ignore
                            bot = self.bot # type: ignore
            )
            
            e_5 = basic_embed(title = "Shades++ (Level 55) Roles",
                            description = f"Press the following buttons to assign or swap your {shades_plus_plus_role.mention} {get_emoji("shadesplusplus")} level up role:\n> - {get_emoji("tobluebs")} | {tobluebs_role.mention}\n> - {get_emoji("blossomblitz")} | {blossom_blitz_role.mention}\n> - {get_emoji("celadoncultist")} | {celadon_cultist_role.mention}", # type: ignore
                            bot = self.bot # type: ignore
            )
            
            for i, e in enumerate([e_1, e_2, e_3, e_4, e_5]):
                
                view = self.reaction_views[i]
                await metrics_channel.send(embed = e, view = view) # type: ignore

            #about_me_file = discord.File(BANNER_PATH + r"\about-banner-wide.png")
            #await metrics_channel.send(content = "", file = await upload_asset(self.bot, about_me_file)) # type: ignore     
            
            #await send_about(bot = self.bot, guild = guild, channel = metrics_channel)
            
            # ---
            await interaction.followup.send(embed = basic_embed(title = "Flushed", description = f"Metrics channel has been flushed.", bot = self.bot), ephemeral = True) # type: ignore        

    # /export
    @app_commands.command(name = "export", description = "Export channel logs to the Botlobs container.")
    @app_commands.describe(media = "Whether to add media files to the export.", channels = "Space or comma-separated channel mentions or IDs.")
    async def export(self, interaction: discord.Interaction, media: bool = False, channels: str | None = None):

        guild = self.bot.get_guild(int(GUILD_ID)) # type: ignore
        toblobs_role = guild.get_role(TOBLOBS_ROLE) # type: ignore

        if not toblobs_role in interaction.user.roles: # type: ignore

            await interaction.response.send_message(
                embed = basic_embed(
                    title = "Error Encountered!",
                    description = f"This command is reserved for {toblobs_role.mention}.",
                    bot = self.bot # type: ignore
                ),
                ephemeral = True,
                allowed_mentions = discord.AllowedMentions(roles = True)
            )

            return

        await interaction.response.defer(ephemeral = True)
        
        target_channels: list[discord.abc.GuildChannel | discord.Thread] = []

        if channels:
            channel_ids = [int(cid) for cid in re.findall(r"\d{17,20}", channels)]

            for cid in channel_ids:
                ch = guild.get_channel_or_thread(cid)

                # 
                if ch is None:
                    try:
                        ch = await guild.fetch_channel(cid)
                    except (discord.NotFound, discord.Forbidden):
                        ch = None

                if ch:
                    target_channels.append(ch) 

            if not target_channels:
                await interaction.followup.send(
                    embed = basic_embed(title = "Error Encountered!", description = "No valid channels or threads found in input.", bot = self.bot),  # type: ignore
                    ephemeral = True
                )
                return
        else:
            target_channels = [interaction.channel]  # type: ignore
        
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        output_dir = BASE_DIR.parent / "exports" / timestamp
        os.makedirs(output_dir, exist_ok = True)
        
        mode_text = "with images/media" if media else "text-only"
        
        init_bar = discord.File(self.generate_progress_bar(0.0), filename="progress.png")
        embed = basic_embed(
            title = "Exporting Channels (0%)",
            description = f"Exporting {len(target_channels)} channel(s) ({mode_text}) to `{output_dir}/`...",
            bot = self.bot # type: ignore
        )
        
        embed.set_image(url = await upload_asset(self.bot, init_bar)) # type: ignore

        await interaction.followup.send(embed = basic_embed(title = "Export Started", description = "Tracking progress below.", bot = self.bot), ephemeral = True) # type: ignore
        status_msg = await interaction.channel.send(embed = embed) # type: ignore
        
        exporter_path = BASE_DIR.parent / "exports" / "exporter" / "DiscordChatExporter.Cli"
        cmd_args = [str(exporter_path), "export", "-t", BOT_TOKEN, "-f", "HtmlDark", "--partition", "25mb", "-o", f"{output_dir}/%c.html"]
        
        if media: cmd_args.extend(["--media", "--reuse-media"])
        for ch in target_channels: cmd_args.extend(["-c", str(ch.id)])
        
        clean_env = os.environ.copy()
        clean_env["NO_COLOR"] = "1"
        clean_env["COLUMNS"] = "120"

        master_fd, slave_fd = pty.openpty()

        process = await asyncio.create_subprocess_exec(
            *cmd_args,
            stdin = slave_fd,
            stdout = slave_fd,
            stderr = asyncio.subprocess.PIPE,
            env = clean_env,
            close_fds = True
        )
        os.close(slave_fd) 

        loop = asyncio.get_running_loop()
        last_percent = 0.0
        completed_channels = 0
        last_edit_time = loop.time()

        while True:
            try:
                chunk = await loop.run_in_executor(None, os.read, master_fd, 512)
                if not chunk:
                    break
            except OSError:
                break

            text = chunk.decode("utf-8", errors = "ignore")

            if "Exporting channel" in text:
                completed_channels += text.count("Exporting channel")

            matches = re.findall(r"(\d+(?:\.\d+)?)%", text)

            if matches:
                raw_percent = float(matches[-1])
                channel_idx = max(0, min(completed_channels - 1, len(target_channels) - 1))
                overall_percent = ((channel_idx + (raw_percent / 100.0)) / len(target_channels)) * 100.0

                now = loop.time()
                
                if overall_percent > last_percent and (now - last_edit_time) >= 3.0:
                    last_percent = overall_percent
                    last_edit_time = now

                    bar_file = discord.File(self.generate_progress_bar(overall_percent), filename = "progress.png")
                    prog_embed = basic_embed(
                        title = f"Exporting Channels ({overall_percent:.0f}%)",
                        description = f"Exporting {len(target_channels)} channel(s) ({mode_text}) to `{output_dir}/`...",
                        bot = self.bot # type: ignore
                    )
                    prog_embed.set_image(url = await upload_asset(self.bot, bar_file)) # type: ignore
                    await status_msg.edit(embed = prog_embed)

        os.close(master_fd)
        stderr_bytes = await process.stderr.read() if process.stderr else b""
        return_code = await process.wait()

        # final completion
        if return_code == 0:
            
            done_bar = discord.File(self.generate_progress_bar(100.0), filename = "progress.png")
            done_embed = basic_embed(
                title = "Export Complete!",
                description = f"Saved {len(target_channels)} channel(s) ({mode_text}) to `{output_dir}/`.",
                bot = self.bot # type: ignore
            )
            
            done_embed.set_image(url = await upload_asset(self.bot, done_bar)) # type: ignore
            await status_msg.edit(embed = done_embed)
            
        else:
            
            err_text = stderr_bytes.decode("utf-8", errors = "ignore")[:1800]
            
            err_embed = basic_embed(
                title = "Export Failed!",
                description = f"```\n{err_text}\n```",
                bot = self.bot # type: ignore
            )
            
            await status_msg.edit(embed = err_embed)
        
async def import_dates():
    
    timestamps = list(range(1681603200 + 86400, 1773705600 + (2 * 86400), 86400))
    
    for i, timestamp in enumerate(timestamps):
        
        await db.conn.execute(
                """
                UPDATE statuses
                SET date = ?
                WHERE number = ?
                """, ((timestamp, i + 1,)))
    
    await db.conn.commit()             