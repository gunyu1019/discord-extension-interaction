"""discord.py can read the built payloads, and the HTTP recorder works."""

import asyncio

import discord
import pytest
from discord.http import Route

from tests.helpers import (
    FOREIGN_GUILD_ID,
    USER_ID,
    make_attachment,
    make_autocomplete_interaction,
    make_component_interaction,
    make_guild,
    make_modal_input,
    make_modal_interaction,
    make_thread,
    make_user_installed_interaction,
    record_http,
)


def parse(client, payload):
    return discord.Interaction(data=payload, state=client._connection)


def test_thread_and_attachment_payloads(client):
    guild = discord.Guild(data=make_guild(), state=client._connection)
    thread = discord.Thread(guild=guild, state=client._connection, data=make_thread())
    assert thread.type is discord.ChannelType.public_thread
    attachment = discord.Attachment(data=make_attachment(), state=client._connection)
    assert attachment.filename == "file.txt"


def test_component_payload(client):
    button = parse(client, make_component_interaction())
    assert button.type is discord.InteractionType.component
    assert "values" not in button.data
    assert button.message is not None
    selected = make_component_interaction("menu", 3, ["a"], guild=make_guild())
    assert parse(client, selected).data["values"] == ["a"]
    assert selected["message"]["guild_id"] == selected["guild_id"]


def test_modal_payload_wraps_inputs_in_labels(client):
    inputs = [make_modal_input(), {"type": 19, "custom_id": "file", "values": ["1"]}]
    data = parse(client, make_modal_interaction(inputs)).data
    assert [x["type"] for x in data["components"]] == [18, 18]
    assert [x["component"]["type"] for x in data["components"]] == [4, 19]
    ids = [n for x in data["components"] for n in (x["id"], x["component"]["id"])]
    assert ids == [1, 2, 3, 4]
    assert "id" not in inputs[0]


def test_autocomplete_payload_focuses_an_option_of_a_subcommand(client):
    data = parse(client, make_autocomplete_interaction("te")).data
    (subcommand,) = data["options"]
    assert subcommand["type"] == 1
    assert subcommand["options"][0]["value"] == "te"
    assert subcommand["options"][0]["focused"] is True


def test_user_installed_payload(client):
    interaction = parse(client, make_user_installed_interaction())
    assert interaction.guild_id == FOREIGN_GUILD_ID
    assert client.get_guild(FOREIGN_GUILD_ID) is None
    assert interaction.context.guild
    assert interaction.is_user_integration()
    assert not interaction.is_guild_integration()
    assert interaction.user.id == USER_ID


def test_record_http(client):
    recorder = record_http(client, default={"id": "0"})
    recorder.queue({"id": "1"})
    recorder.fail(404, code=10008)
    route = Route("POST", "/channels/{channel_id}/messages", channel_id=1)
    form = [{"name": "payload_json", "value": '{"content": "b"}'}]

    async def scenario():
        first = await client.http.request(route, json={"content": "a"})
        with pytest.raises(discord.HTTPException) as error:
            await client.http.request(route, form=form, files=[], params={"q": 1})
        third = await client.http.request(route)
        return first, error.value, third

    first, error, third = asyncio.run(scenario())
    assert (first, third) == ({"id": "1"}, {"id": "0"})
    assert (error.status, error.code) == (404, 10008)
    assert recorder.requests == [("POST", "/channels/1/messages")] * 3
    assert recorder.calls[0].payload == {"content": "a"}
    assert recorder.calls[1].payload == {"content": "b"}
    assert (recorder.calls[1].files, recorder.calls[1].params) == ([], {"q": 1})
