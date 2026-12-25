"""Components that Discord would reject are refused before they are sent."""

import discord
import pytest
from discord.ext import interaction
from discord.ext.interaction import (
    ActionRow,
    Button,
    ComponentFieldError,
    ComponentLimitError,
    ComponentPlacementError,
    Container,
    DuplicateComponentError,
    File,
    Label,
    MissingAttachmentError,
    Section,
    Selection,
    SelectOption,
    TextDisplay,
    TextInput,
)

from ..mock_discord import CHANNEL_ID, command


def button(custom_id: str = "button", **fields) -> Button:
    return Button(style=1, label="Button", custom_id=custom_id, **fields)


OPTIONS = [SelectOption(label=str(x), value=str(x)) for x in range(26)]


async def send(client, components, **arguments):
    channel = discord.Object(CHANNEL_ID)
    message = interaction.MessageTransferable(client._connection, channel)
    await message.send(components=components, **arguments)


async def test_valid_components_are_sent(client, mock_discord):
    async with mock_discord.run(client):
        await send(client, [button(), ActionRow([button("a"), button("b")])])
        await send(client, [Container([TextDisplay("Text")])])
    legacy, v2 = [x.json for x in mock_discord.requests if "/messages" in x.path]
    # A button without a row gets one.
    assert [x["type"] for x in legacy["components"]] == [1, 1]
    assert not legacy.get("flags")
    assert [x["type"] for x in v2["components"]] == [17]
    assert v2["flags"] == discord.MessageFlags(components_v2=True).value


@pytest.mark.parametrize(
    "error, components, arguments",
    [
        (
            ComponentPlacementError,
            [Label(TextInput("a", style=1), label="Modal only")],
            {},
        ),
        (ComponentPlacementError, [Container([button()])], {}),
        (ComponentLimitError, [ActionRow([button(str(x)) for x in range(6)])], {}),
        (ComponentLimitError, [button(str(x)) for x in range(6)], {}),
        (ComponentLimitError, [button("a" * 101)], {}),
        (ComponentLimitError, [TextDisplay("a" * 4001)], {}),
        (ComponentLimitError, [Selection("select", options=OPTIONS)], {}),
        (ComponentFieldError, [button(url="https://example.com")], {}),
        (ComponentFieldError, [TextDisplay("V2")], {"content": "not with V2"}),
        (DuplicateComponentError, [button(), button()], {}),
        (MissingAttachmentError, [File("attachment://a.txt")], {}),
    ],
    ids=[
        "modal input in a message",
        "button without a row in a container",
        "6 buttons in a row",
        "6 rows",
        "custom_id",
        "text",
        "26 options",
        "url and custom_id",
        "content with V2",
        "duplicate custom_id",
        "missing file",
    ],
)
async def test_invalid_message(client, error, components, arguments):
    with pytest.raises(error):
        await send(client, components, **arguments)


@pytest.mark.parametrize(
    "error, title, components",
    [
        (ComponentLimitError, "a" * 46, [Label(TextInput("a", style=1), label="A")]),
        (ComponentLimitError, "Title", []),
        (ComponentPlacementError, "Title", [button()]),
        (ComponentPlacementError, "Title", [Section([TextDisplay("A")], button())]),
    ],
    ids=["title", "empty", "button", "section"],
)
async def test_invalid_modal(client, mock_discord, error, title, components):
    errors = []

    @interaction.command(description="Open a modal")
    async def survey(ctx):
        try:
            await ctx.modal("survey", title, components)
        except interaction.ComponentError as e:
            errors.append(type(e))
        await ctx.send("Still unanswered")

    client.add_interaction_command(survey)
    async with mock_discord.run(client):
        response = await mock_discord.interact(command("survey"))
    assert errors == [error]
    assert response["data"]["content"] == "Still unanswered"
