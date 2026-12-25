"""An extension: ``setup`` registers, ``teardown`` is optional."""

from discord.ext import interaction


class General:
    @interaction.command(name="hello", description="Say hello")
    async def hello(self, ctx: interaction.ApplicationContext):
        await ctx.send("Hello!")


def setup(client: interaction.Client):
    client.add_interaction_cog(General())


def teardown(client: interaction.Client):
    print("general unloaded")
