"""Sending the ``File`` components of a received message back.

Discord returns them with the URL of the attachment, but only accepts
``attachment://<filename>``: it answers 400 to anything else. Seen on a real server.
"""

import copy

import discord
import pytest

import discord.ext.interaction as interaction
from discord.ext.interaction.components import component_from_payload

from tests.helpers import (
    feed,
    make_component_interaction,
    make_message,
    record_http,
    run,
)

CDN = "https://cdn.discordapp.com/attachments/1/2/"


def received_file(filename, spoiler=False, **media):
    return {
        "type": 13,
        "id": 4,
        "file": {
            "url": f"{CDN}{filename}?ex=1&is=2&hm=3&",
            "proxy_url": f"https://media.discordapp.net/attachments/1/2/{filename}",
            "content_type": "text/plain",
            **media,
        },
        "spoiler": spoiler,
        "name": filename,
        "size": 5,
    }


def received_message():
    return make_message(
        flags=1 << 15,
        content="",
        components=[
            {"type": 10, "id": 1, "content": "# Components V2"},
            {
                "type": 17,
                "id": 2,
                "spoiler": False,
                "components": [
                    received_file("check.txt", attachment_id="5"),
                    received_file("SPOILER_secret.txt", spoiler=True) | {"id": 5},
                ],
            },
        ],
    )


def sent_urls(payload):
    return [x["file"]["url"] for x in payload["components"][1]["components"]]


@pytest.mark.parametrize("first", [True, False])
def test_received_files_are_sent_as_attachments(client, first):
    http = record_http(client, default=received_message())

    @interaction.detect_component(custom_id="button")
    async def handler(ctx):
        if not first:
            await ctx.defer_update()
        await ctx.update(components=ctx.message.components)

    client.add_detect_component(handler)
    event = make_component_interaction(message=received_message())
    run(client, feed(client, "INTERACTION_CREATE", event))

    payload = http.calls[-1].payload
    assert sent_urls(payload.get("data", payload)) == [
        "attachment://check.txt",
        "attachment://SPOILER_secret.txt",
    ]


def test_the_received_url_stays_readable():
    file = component_from_payload(received_file("check.txt"))

    file.to_dict()

    assert file.file.url.startswith(CDN)
    assert (file.name, file.size) == ("check.txt", 5)
    assert file.file.to_dict() == {"url": file.file.url}


def test_a_received_file_in_a_new_component():
    media = component_from_payload(received_file("check.txt", attachment_id="5")).file

    assert interaction.File(media).to_dict()["file"] == {
        "url": "attachment://check.txt"
    }


def test_a_replaced_file_is_sent_as_it_was_given():
    file = component_from_payload(received_file("check.txt"))

    file.file = "attachment://other.txt"

    assert file.to_dict()["file"] == {"url": "attachment://other.txt"}


def test_a_received_file_needs_the_attachment(client):
    message = interaction.Message(
        state=client._connection,
        channel=client.get_partial_messageable(1),
        data=copy.deepcopy(received_message()),
    )
    channel = interaction.MessageTransferable(client._connection, message.channel)
    http = record_http(client, default=received_message())

    async def scenario():
        with pytest.raises(interaction.MissingAttachmentError) as caught:
            await channel.send(components=message.components)
        assert caught.value.path == "components[1].components[0]"
        assert http.calls == []
        await channel.send(
            components=message.components,
            files=[
                discord.File(__file__, "check.txt"),
                discord.File(__file__, "SPOILER_secret.txt"),
            ],
        )

    run(client, scenario())

    assert len(http.calls) == 1
