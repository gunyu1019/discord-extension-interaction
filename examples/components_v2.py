"""Components V2: layouts, media, collapsibles and overflow menus.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import io
import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(description="Show a notice")
async def notice(ctx: interaction.ApplicationContext):
    await ctx.send(
        file=discord.File(io.BytesIO(b"notice"), "notice.txt"),
        components=[
            interaction.Container(
                [
                    interaction.Section(
                        [interaction.TextDisplay("## Notice")],
                        accessory=interaction.Button(
                            style=discord.ButtonStyle.primary,
                            label="OK",
                            custom_id="notice_ok",
                        ),
                    ),
                    interaction.Separator(spacing=2),
                    interaction.File(
                        interaction.UnfurledMediaItem("attachment://notice.txt")
                    ),
                ],
                accent_color=0x5865F2,
            ),
            interaction.Collapsible(
                [
                    interaction.CollapsibleItem(
                        [interaction.TextDisplay("- Bug fixes")], label="Changes"
                    )
                ]
            ),
            interaction.ActionRow(
                [
                    interaction.OverflowMenu(
                        [
                            interaction.OverflowMenuGroup(
                                [
                                    interaction.MenuActionItem(
                                        "Remind me", custom_id="remind"
                                    )
                                ]
                            )
                        ]
                    )
                ]
            ),
        ],
    )


@interaction.detect_component(custom_id="remind")
async def remind(ctx: interaction.ComponentsContext):
    await ctx.send("I will remind you tomorrow.", hidden=True)


client.add_interaction_command(notice)
client.add_detect_component(remind)

client.run(os.environ["DISCORD_TOKEN"])
