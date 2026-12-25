"""Modals and their handlers.

Run with ``DISCORD_TOKEN`` set to the token of a test bot.
"""

import os

import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(description="Open a survey")
async def survey(ctx: interaction.ApplicationContext):
    await ctx.modal(
        "survey",
        "Survey",
        [
            interaction.TextDisplay("Tell us what you think."),
            interaction.Label(
                interaction.TextInput("opinion", style=2), label="Opinion"
            ),
            interaction.Label(
                interaction.RadioGroup(
                    "score",
                    [
                        interaction.RadioGroupOption("good", "Good"),
                        interaction.RadioGroupOption("bad", "Bad"),
                    ],
                ),
                label="Score",
            ),
            interaction.Label(
                interaction.FileUpload("files", required=False, min_values=0),
                label="Attachments",
            ),
        ],
    )


@interaction.detect_modal(custom_id="survey")
async def survey_submit(ctx: interaction.ModalSubmitContext):
    opinion = ctx.get_component("opinion").value
    score = ctx.get_component("score").value
    files = ctx.file_uploads.get("files", [])
    await ctx.send(f"{opinion} / {score} / {len(files)} file(s)", hidden=True)


client.add_interaction_command(survey)
client.add_detect_modal(survey_submit)

client.run(os.environ["DISCORD_TOKEN"])
