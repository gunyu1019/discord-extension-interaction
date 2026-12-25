"""Guild commands: a fixed guild and GuildScope in a Cog.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(description="Only in the staff guild")
async def audit(ctx: interaction.ApplicationContext):
    await ctx.send("Audit log.", hidden=True)


class Premium:
    scope = interaction.GuildScope()  # Without this the commands are global.

    @interaction.command(name="premium", description="Premium only")
    async def premium(self, ctx: interaction.ApplicationContext):
        await ctx.send("Premium!")


@interaction.command(description="Turn premium commands on or off here")
@interaction.permission.guild_only()
@interaction.permission.has_permission(manage_guild=True)
async def set_premium(ctx: interaction.ApplicationContext, enabled: bool):
    await ctx.defer(hidden=True)
    scope = client.cog["Premium"].scope
    change = scope.add_guild if enabled else scope.remove_guild
    result = await change(ctx.guild_id)
    await ctx.send(f"Done, {len(result.failures)} failure(s).")


# The guild ID comes from the environment; 0 registers nothing.
if int(os.environ.get("STAFF_GUILD_ID", "0")):
    client.add_interaction_guild_command(audit, int(os.environ["STAFF_GUILD_ID"]))
client.add_interaction_cog(Premium())
client.add_interaction_command(set_premium)

client.run(os.environ["DISCORD_TOKEN"])
