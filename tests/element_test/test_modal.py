"""Opening a modal and receiving what the user submits."""

import asyncio

import pytest
from discord.ext import interaction

from ..mock_discord import command, modal

ATTACHMENT = {
    "id": "30",
    "filename": "a.txt",
    "size": 1,
    "url": "https://cdn.discordapp.com/a.txt",
    "proxy_url": "https://media.discordapp.net/a.txt",
}


@pytest.fixture
def survey(client):
    @interaction.command(description="Open a survey")
    async def survey(ctx):
        await ctx.modal(
            "survey",
            "Survey",
            [
                interaction.Label(
                    interaction.TextInput("opinion", style=2), label="Opinion"
                ),
                interaction.Label(
                    interaction.FileUpload("files", required=False, min_values=0),
                    label="Files",
                ),
            ],
        )

    client.add_interaction_command(survey)


def submitted(custom_id: str = "survey") -> dict:
    return modal(
        custom_id,
        {"type": 4, "id": 2, "custom_id": "opinion", "value": "Good"},
        {"type": 19, "id": 3, "custom_id": "files", "values": ["30"]},
        resolved={"attachments": {"30": ATTACHMENT}},
    )


async def test_modal_is_opened_and_submitted(client, mock_discord, survey):
    @interaction.detect_modal(custom_id="survey")
    async def submit(ctx):
        files = [x.filename for x in ctx.file_uploads["files"]]
        await ctx.send(f"{ctx.get_component('opinion').value} {files}", hidden=True)

    client.add_detect_modal(submit)
    async with mock_discord.run(client):
        opened = await mock_discord.interact(command("survey"))
        response = await mock_discord.interact(submitted())
    assert opened["type"] == 9
    assert (opened["data"]["custom_id"], opened["data"]["title"]) == (
        "survey",
        "Survey",
    )
    inputs = [x["component"] for x in opened["data"]["components"]]
    assert [(x["type"], x["custom_id"]) for x in inputs] == [
        (4, "opinion"),
        (19, "files"),
    ]
    assert response["data"]["content"] == "Good ['a.txt']"
    assert response["data"]["flags"] == 64


async def test_wait_for_modal(client, mock_discord):
    async with mock_discord.run(client):
        waiting = asyncio.create_task(client.wait_for_modal("survey", timeout=3))
        await asyncio.sleep(0)
        await mock_discord.send("INTERACTION_CREATE", submitted("other"))
        await mock_discord.send("INTERACTION_CREATE", submitted("survey"))
        ctx = await waiting
    assert ctx.custom_id == "survey"
    assert ctx.get_component("opinion").value == "Good"
