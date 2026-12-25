<h1 align="center">Discord Extension Interaction</h1>
<p align="center">
    <img src="https://img.shields.io/pypi/v/discord-extension-interaction?style=flat" alt="Release" >
    <img src="https://img.shields.io/pypi/dm/discord-extension-interaction?style=flat" alt="Release" >
    <img src="https://img.shields.io/pypi/l/discord-extension-interaction?style=flat" alt="Release" >
</p>

# Introduce
Slash Command is supported through [discord.py](https://github.com/Rapptz/discord.py). <br/>
Based on discord.ext.commands, compatible with existing frames.


#### Compatibility list
<table>
    <thead>
        <tr>
            <th>Moudle Name</th>
            <th>Version</th>
            <th>Tested</th>
        </tr>
    </thead>
    <tbody>
        <tr>
            <td><a href="https://github.com/Rapptz/discord.py">discord.py</a></td>
            <td>v2.7.1 or newer, below v3</td>
            <td>✔️ (v2.7.1)</td>
        </tr>
    </tbody>
</table>

* Pycord is not supported.

# Installing
**Python 3.10 or higher is required.**<br/>

To install the library, run the following command. discord.py is installed automatically.
```commandline
# Linux/macOS
python3 -m pip install -U discord-extension-interaction

# Windows
py -3 -m pip install -U discord-extension-interaction
```

To install the development version, do the following:
```bash
$ git clone https://github.com/gunyu1019/discord-extension-interaction
$ cd discord-extension-interaction
$ python3 -m pip install -U .
```

# Quick Example
```python
from discord.ext import interaction
from discord import Intents

intents = Intents.default()
bot = interaction.Client(global_sync_command=True, intents = intents)


@interaction.command(description="This is ping")
async def ping(ctx: interaction.ApplicationContext):
    await ctx.send("pong!")
    return

bot.add_interaction(ping)
bot.run("TOKEN")
```

You can find more examples in the [examples](https://github.com/gunyu1019/discord-extension-interaction/tree/main/examples) directory.

# What's new in 0.7.0
* Events are received through discord.py, and `ctx.interaction` exposes the original `discord.Interaction`.
* `Message.from_message()` wraps a `discord.Message`.
* `ctx.send()` and message sending accept `poll`, `silent` and `delete_after`; message sending also accepts `nonce`.
* String options accept `min_length` and `max_length`.
* Options can be annotated with `discord.Member`, `discord.Thread`, `Optional[...]` or string annotations.
* Attachment options and subcommand groups now work.
* `client.is_owner()` is available.

# Migrating from 0.6.x
### Fails with an error
* discord.py 2.7.1 or newer is required and installed automatically; uninstall forks that use the `discord` namespace.
* Construct context classes from a `discord.Interaction` instead of a payload dict.
* Remove `super().on_ready()` and `super().on_socket_raw_receive()` calls; the base client no longer defines these.

### Changes behaviour silently
> [!IMPORTANT]
> **Check your commands before upgrading if you use `global_sync_command=True`.**
> A `Client` subclass that overrode `on_ready` without calling `super().on_ready()` never synchronised commands.
> It does now, and global commands that are not registered in your code are **deleted**.

* `on_payload_receive` and `on_interaction_create` are gone: use `on_interaction`. For raw frames, pass `enable_debug_events=True` and use `on_socket_raw_receive`.
* `ctx.guild_id` and `ctx.channel_id` are `int`, and `ctx.locale` and `ctx.guild_locale` are `discord.Locale`: update comparisons.
* `ctx.channel` is a `DMChannel` in DMs (was `PartialMessageable`) and a `Thread` in threads (was `None`).
* `ctx.guild` is a partial guild, not `None`, where the bot is not a member: do not rely on `None` to detect that.
* Mentionable options are objects, not id strings.
* A channel option that is not cached is an `AppCommandChannel`: use `fetch()` to get the full channel.
* In autocomplete, a user, role or channel option without data from Discord is a `discord.Object` instead of `None`.
* `ctx.edit()` keeps the content: pass `content=None` to remove it.
* `ctx.send()` and `ctx.update()` apply the client's default `allowed_mentions`: pass `allowed_mentions` to allow more for one message.
* `Message.edit()` without content no longer applies the client's default `allowed_mentions`, and it returns the edited message.
* Failing built-in checks (`has_permissions`, ...) now dispatch `on_command_permission_error` or `on_component_permission_error`.
* A component check returning `False` is reported as an error instead of being treated as completed.
* `wait_for_component()` matches the `custom_id` exactly: pass it with the same capitalisation.
* `on_components_cancelled` fires after `on_components`, and `process_components()` only runs the callbacks.
* `bot_has_permissions` uses the permissions Discord sends, also in DMs.

