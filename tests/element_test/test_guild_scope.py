"""Commands that are only registered in particular guilds."""

from discord.ext import interaction

from ..mock_discord import GUILD_ID, command


async def test_guild_scope(client, mock_discord):
    scope = interaction.GuildScope()

    @interaction.command(description="Premium only", scope=scope)
    async def premium(ctx):
        await ctx.send("Premium!")

    client.add_interaction_command(premium)
    in_guild = command("premium", data={"guild_id": str(GUILD_ID)})
    async with mock_discord.run(client):
        assert not (await scope.add_guild(GUILD_ID)).failures
        (registered,) = mock_discord.commands[str(GUILD_ID)]
        assert registered["name"] == "premium"
        response = await mock_discord.interact(in_guild)
        assert response["data"]["content"] == "Premium!"

        assert not (await scope.remove_guild(GUILD_ID)).failures
    assert not mock_discord.commands[str(GUILD_ID)]
    assert not mock_discord.commands.get(None)  # It was never a global command.
