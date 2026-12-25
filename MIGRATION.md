# Migrating from 0.6.2 to 1.0

Changes marked **0.7.0** already came with that release. Coming from 0.7.0, skip them.
See the [changelog](CHANGELOG.md) for new features and fixes.

> [!IMPORTANT]
> **Check your commands before upgrading if you use `global_sync_command=True`.**
> Global commands that are not registered in your code are **deleted**.
> A `Client` subclass that overrode `on_ready` without calling `super().on_ready()` never synchronized commands in 0.6.2.
> It does since **0.7.0**.

## Requirements
* **0.7.0**: discord.py 2.7.1 or newer, below 3, is required and installed automatically. Uninstall forks that use the `discord` namespace.

## Renamed
The old names work throughout 1.x and emit a `DeprecationWarning`.

| 0.6.2 | 1.0 |
|---|---|
| `client.add_interaction` | `client.add_interaction_command` |
| `client.listen` | `client.listener` |
| `@interaction.context` | `@interaction.message` |
| `ModalContext` | `ModalSubmitContext` |

A subclass that overrides an old method name is not called under the new one: override the new name.

The modules `commands`, `components`, `core` and `interaction` inside the package are split or renamed. What they had in 0.6.2
can still be imported from there throughout 1.x, without a warning. Import it from `discord.ext.interaction` instead.

## Removed

### `discord.ext.commands`
The package is independent of `discord.ext.commands` and does not import it. A client that is also a `commands.Bot`
(`class Bot(commands.Bot, interaction.Client)`) is not supported: use `interaction.Client` or `interaction.AutoShardedClient`.
Neither is a `discord.app_commands.CommandTree` of the client: declare all commands with this package.

The errors are classes of this package now. `except commands.ExtensionError`, `commands.CommandNotFound` or
`commands.CheckFailure` does not catch them: use the class of the same name in `interaction`.
`CommandNotFound` is a `discord.DiscordException`, no longer a `commands.CommandError`.

### Checks
All of `checks.py` is gone: `check`, `check_any`, `has_role`, `has_any_role`, `bot_has_role`, `bot_has_any_role`,
`has_permissions`, `bot_has_permissions`, `has_guild_permissions`, `bot_has_guild_permissions`, `dm_only`, `guild_only`, `is_owner`
(`Client.is_owner(user)` stays), `is_nsfw`, the `checks=` argument (also of `detect_component`) and `on_command_permission_error`.
Check or permission decorators of discord.py on commands and handlers are a `TypeError`.

Register permissions on Discord with `interaction.permission`, and check the rest in the function.
`has_permission()` without a permission set to `True` is a `ValueError`.

```python
from discord.ext import interaction


@interaction.command()
@interaction.permission.guild_only()
@interaction.permission.has_permission(manage_messages=True)
async def purge(ctx: interaction.ApplicationContext):
    if not ctx.app_permissions.manage_messages:
        await ctx.send("I may not manage messages here.", hidden=True)
        return
    await ctx.send("Done.", hidden=True)
```

A condition for every command and component goes into `Client.can_run`.
A rejection is an `interaction.CheckFailure`, which `can_run` may also raise itself. It is passed to
`on_interaction_command_error` or `on_component_permission_error`. A `commands.CheckFailure` raised there is an error like any other.

```python
import discord
from discord.ext import interaction


class Bot(interaction.Client):
    async def can_run(self, ctx) -> bool:
        return ctx.guild_id is not None


client = Bot(intents=discord.Intents.default())
```

### Events
`on_payload_receive` and `on_interaction_create` are gone (**0.7.0**). Use `on_interaction` of discord.py.
`ctx.envelope` is a read-only copy of the raw data of a received interaction.
For raw gateway frames, pass `enable_debug_events=True` and use `on_socket_raw_receive`.

`on_command` is gone. Listen to `on_interaction_command`, which also fires for a command the client does not have
(`ctx.is_context` is `False` then), as long as it has another one of that type.
Add it as a listener: with `@client.event` or as a method of a subclass it replaces what runs the command, unless it
calls `await client.process_interaction(ctx)`.

```python
import discord
from discord.ext import interaction

client = interaction.Client(intents=discord.Intents.default())


@client.listener()
async def on_interaction_command(ctx: interaction.ApplicationContext):
    print(f"{ctx.author} used {ctx.content}")
```

### Other names
* `enums.Locale`: use `discord.Locale`. The member names are the same.
* `message.MessageCommand` is gone. `message.MessageSendable`: use `interaction.MessageTransferable`.
* No longer importable from this package: `BaseCommand`, `Callable`, `discord`, `functools`, `inspect` and the errors of
  `discord.ext.commands` (`CommandError`, `MissingPermissions`, `NotOwner`, ...). Import those from discord.py.
* **0.7.0**: remove `super().on_ready()` and `super().on_socket_raw_receive()` calls; the base client does not define these.
* **0.7.0**: context classes are built from a `discord.Interaction`, not a payload dict.

## Changes that need other code

### `ctx.target`
The method `ctx.target("users")` is now `ctx.resolve_target("users")`. `ctx.target` is a property of user and message commands.

### `TextInput(required=...)`
The default is now `True`, as on Discord. Write `required=False` for optional inputs.

```python
from discord.ext import interaction

optional = interaction.TextInput("comment", style=2, label="Comment", required=False)
```

### Cogs
`add_interaction_cog` needs an instance: a class is a `TypeError`. The commands are copied on registration, so `cog.ping`
is the registered command and `MyCog.ping` the unbound original. Cog names are unique (the class name by default):
a second instance needs `add_interaction_cog(cog, name=...)`, or `discord.ClientException` is raised.

The items of a cog are registered in the order they are written, those of base classes first, and no longer by name.
This decides which pattern gets a component or modal if several match: write the most specific one first.

### Responses
* `ctx.edit()` and `ctx.update()` change only what you pass. Pass `content=None` or `components=[]` to remove something.
* `ctx.update()` always changes the message with the component. After `defer()` it is a `RuntimeError`: use `defer_update()`.
* Whether a response is hidden is decided by the first one: `defer()` followed by the first `send(hidden=True)` is a `RuntimeError`. Use `defer(hidden=True)`.
* `send()` after `defer_update()` posts a new message instead of overwriting the component's message.
* `update(file=...)` replaces the attachments of the message.
* A `discord.File` can be sent once. Retry with a new one.
* **0.7.0**: `ctx.send()` and `ctx.update()` apply the client's default `allowed_mentions`.
* **0.7.0**: `Message.edit()` without content does not apply the default `allowed_mentions`.
* `Message.edit()` and `MessageEditable.edit()` return the edited message.
* More than 3 stickers are a `ValueError`.

### Components
* A component or modal is handled in **one** place: `wait_for_component`, then `wait_for_global_component`, then
  `detect_component` with the same `custom_id`, then a pattern. A `check` returning `False` passes it on.
* A pending `wait_for_global_component` also receives components that a `discord.ui.View` handles, unless its `check` returns `False`.
* **0.7.0**: `custom_id` is matched with its capitalisation.
* `on_components` fires after the handlers finished, then `on_components_cancelled` if nothing handled the component.
  `process_components()` asks `can_run` and runs the `detect_component` callbacks.
* An error in a `detect_component` or `detect_modal` function is passed to `on_component_error` or `on_modal_error` and then
  to `Client.on_error`, which logs it by default, as for commands. The event names there are `detect_component` and
  `detect_modal`. A rejection by `can_run` only fires `on_component_permission_error`.
* `get_detect_component()` returns a copy.
* Every button or select menu passed without an `ActionRow` gets a row of its own. Put buttons that belong side by side into one `ActionRow`.
* `disabled` of a select menu is sent only when true.
* Components are checked before anything is sent: `ComponentError` and its subclasses, which are also `ValueError`. A modal needs 1 to 5 components.
* Component types the package does not know arrive as `UnknownComponent`. Received messages keep V2 components.

### Modals
* `client.wait_for("modal")` receives only submissions that no `detect_modal` or `wait_for_modal` takes; `on_modal` likewise.
* `RadioGroupOption` and `CheckboxGroupOption` take `value` first.
* `ctx.get_component(custom_id)` returns `None` for an unknown ID.

### Command definitions
* Options are matched to arguments by name first, then in order.
* `Optional[T]` without a default is an optional option and passes `None`. Required options are sent before optional ones.
* `choices` together with `autocomplete`, and `min_value`, `max_value`, `choices` or `autocomplete` on `bool`, are a `TypeError`.
* Options on a command with subcommands are a `TypeError`. An unknown subcommand is ignored instead of running the parent.
* An option the code does not know raises a `TypeError` that names it: the command on Discord is out of date.
* `ctx.options` keeps Discord's option names.
* `sync_command` given to the decorator is used by `add_interaction_command` and `delete_interaction`
  (argument first, then the decorator, then the client's default).
* A command added with `register_command(scope=guild)` runs only if it was also added for that guild.

### Values you receive
* A guild that is not cached: `ctx.guild` is `None` and `ctx.author` a `discord.User`; member data is in `ctx.envelope.member`.
* A focused autocomplete value is always a `str`.
* `ctx.permissions` is empty outside a guild.
* Objects that Discord sends no data for are `discord.Object` in `resolved_values`, `get_resolved_values` and `file_uploads`.
* **0.7.0**: `ctx.guild_id` and `ctx.channel_id` are `int`; `ctx.locale` and `ctx.guild_locale` are `discord.Locale`.
* **0.7.0**: `ctx.channel` is a `DMChannel` in DMs and a `Thread` in threads.
* `ctx.channel` is never `None`: a channel nothing is known about is a `PartialMessageable`.
* **0.7.0**: mentionable options are objects, not ID strings. An uncached channel option is an `AppCommandChannel`: `fetch()` the full channel.
* **0.7.0**: in autocomplete, a user, role or channel option without data is a `discord.Object`.
* `fetch_commands()` returns four dictionaries: chat input, user, message and entry point.
* `overwrite_commands([])` keeps the entry point command of an Activity.
* An edit of a command sends every field to Discord.

## Behaviour worth knowing

### Autocomplete
A handler that returns `None` without responding sends nothing, and Discord shows an error: return `[]` for "no choices".
Listeners of `on_autocomplete` respond with `ctx.autocomplete(...)`; their return value is ignored.

### Localization
A translation given only in `name_localizations=` runs the original function.
`localization()` and `name_localizations=` for the same language are a `ValueError`.
Compiled functions (Cython, Nuitka) need `call_original=True`; without it a `RuntimeWarning` is shown and the translation runs.

### Limits and synchronization
Command limits are checked when a command is sent to Discord, not when it is added. Synchronization reports a violation
through `on_command_sync_error` and `SyncResult.failures`; `register_command`, `edit_command` and `overwrite_commands`
raise `CommandLimitError`. `followup_remaining` does not count follow-ups sent through `ctx.interaction.followup`.

### Extensions
* The `interaction.Extension*` errors are subclasses of `interaction.ExtensionError`.
* An exception in `teardown` is logged and the unload continues. `teardown` is not called when `setup` failed.
* `sync_command=False` does not protect a global command from a later synchronization that deletes what is missing in the code.
* Setup hooks added by a reload are not executed.
* A reload fails, and is rolled back, if the extension added an autocomplete handler or translation to a command of a module that is not reloaded.

### HTTP interactions
* A client that only receives over HTTP is never ready. `GuildScope([...])` and static guild commands need `add_guild` or
  `apply_sync_commands(scope=guild)`; call `apply_sync_commands()` at startup and after unloading or reloading.
* Serverless platforms that freeze the process after the response need `inline_handler`; its responses are raw JSON.
* Proxies must not change the request body.
* discord.py's `login()` logs a harmless warning about the endpoint URL.
* Replay protection is per process: lower `max_timestamp_age` if you run several.

### Attachments
`attachment://` names have to match a file; a spoiler file is `attachment://SPOILER_name`.
