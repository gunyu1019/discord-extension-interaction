<h1 align="center">Discord Extension Interaction</h1>
<p align="center">
    <img src="https://img.shields.io/pypi/v/discord-extension-interaction?style=flat" alt="Release" >
    <img src="https://img.shields.io/pypi/dm/discord-extension-interaction?style=flat" alt="Release" >
    <img src="https://img.shields.io/pypi/l/discord-extension-interaction?style=flat" alt="Release" >
</p>

# Introduce
Application commands, message components and modals are supported through [discord.py](https://github.com/Rapptz/discord.py). <br/>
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

To receive interactions over HTTP instead of the gateway, install the `http` extra (PyNaCl):
```commandline
python3 -m pip install -U "discord-extension-interaction[http]"
```

To install the development version, do the following:
```bash
$ git clone https://github.com/gunyu1019/discord-extension-interaction
$ cd discord-extension-interaction
$ python3 -m pip install -U .
```

# Quick Example
```python
import discord
from discord.ext import interaction

intents = discord.Intents.default()
client = interaction.Client(global_sync_command=True, intents=intents)


@interaction.command(description="This is ping")
async def ping(ctx: interaction.ApplicationContext):
    await ctx.send("pong!")


client.add_interaction_command(ping)
client.run("TOKEN")
```

> [!IMPORTANT]
> With `global_sync_command=True`, global commands that are not registered in your code are **deleted**.

# Features
Every file in [examples](examples) runs on its own with `DISCORD_TOKEN` set.

### Commands
Slash commands, and user and message commands of the context menu. [base_command.py](examples/base_command.py)

### Options
Options follow the type hints: `Optional`, `Literal`, `Annotated`, channel types, choices and ranges. [command_option.py](examples/command_option.py)

### Subcommands
Subcommands and one level of subcommand groups. [subcommand.py](examples/subcommand.py)

### Autocomplete
A handler per option, or the `on_autocomplete` event. [autocomplete.py](examples/autocomplete.py)

### Localization
Translated names and descriptions, and a function per language. [localization.py](examples/localization.py)

### Permissions
`interaction.permission` registers who sees a command and where. `CommandPermissionsAPI` edits the settings of one guild with a user's OAuth2 token. [permission.py](examples/permission.py)

### Guild commands and Cogs
Commands of particular guilds, `GuildScope` and Cog classes. [guild_scope.py](examples/guild_scope.py), [base_interaction_cog.py](examples/base_interaction_cog.py)

### Responses
`send`, `defer`, `edit`, `delete`, `fetch`, polls and silent messages. [responses.py](examples/responses.py)

### Components
Buttons and select menus, `detect_component`, `wait_for_component`. [base_component.py](examples/base_component.py)

### Components V2
Containers, sections, media, collapsibles and overflow menus, checked before they are sent. [components_v2.py](examples/components_v2.py)

### Modals
Text, select, radio, checkbox, file and color inputs, with `detect_modal`. [modal_submit.py](examples/modal_submit.py)

### Channel messages
This package's components on ordinary messages. [message_transferable.py](examples/message_transferable.py)

### Extensions
`load_extension`, `unload_extension` and `reload_extension`. [extensions.py](examples/extensions.py)

### Command synchronization
Preview, apply and limit what is changed on Discord. [synchronization.py](examples/synchronization.py)

### Activities
The entry point command of an Activity. [activity.py](examples/activity.py)

### HTTP interactions
An aiohttp endpoint with signature verification. [http_receiver.py](examples/http_receiver.py)

# Upgrading
Coming from 0.6.x or 0.7.0? Read the [migration guide](MIGRATION.md). All changes are listed in the [changelog](CHANGELOG.md).
