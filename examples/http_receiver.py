"""Receiving interactions over HTTP instead of the gateway.

Install with ``pip install "discord-extension-interaction[http]"``. Run with
``DISCORD_TOKEN`` and ``DISCORD_PUBLIC_KEY`` set, and set the Interactions Endpoint URL
of the application to ``https://<your host>/interactions``.
"""

import os

import discord
from aiohttp import web
from discord.ext import interaction
from discord.ext.interaction.aiohttp_interactions import AiohttpInteractionAdapter

client = interaction.Client(intents=discord.Intents.default())


@interaction.command(description="Receive ping")
async def ping(ctx: interaction.ApplicationContext):
    await ctx.send("Pong!")


async def on_startup(app: web.Application):
    await client.login(os.environ["DISCORD_TOKEN"])  # client.run() is not used.
    # There is no on_ready over HTTP, so synchronize here.
    await client.apply_sync_commands()


async def on_cleanup(app: web.Application):
    await client.close()


client.add_interaction_command(ping)

app = web.Application()
AiohttpInteractionAdapter(client, public_key=os.environ["DISCORD_PUBLIC_KEY"]).register(
    app, "/interactions"
)
app.on_startup.append(on_startup)
app.on_cleanup.append(on_cleanup)
web.run_app(app, port=8080)
