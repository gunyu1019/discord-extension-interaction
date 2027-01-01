# Migrating from 0.6.2 to 1.0

Describes the changes that require modifications of existing code. For new features and fixes, see the [changelog](CHANGELOG.md).

> [!IMPORTANT]
> **Check the commands before upgrading if `global_sync_command=True` is set.**
> Global commands that are not registered in the code are **deleted** when the bot starts.
> In 0.6.2, commands were not synchronized if a subclass of `Client` overrode `on_ready` without calling `super().on_ready()`.
> In 1.0, they are always synchronized.

## Requirements
* discord.py 2.7.1 or newer, below 3. It is installed automatically.
* Forks that use the `discord` namespace, such as Pycord, must be uninstalled. The extra `pycord` is removed.

## Renamed
The old names are available throughout 1.x and emit a `DeprecationWarning`.

| 0.6.2                    | 1.0                              |
|--------------------------|----------------------------------|
| `client.add_interaction` | `client.add_interaction_command` |
| `client.listen`          | `client.listener`                |
| `@interaction.context`   | `@interaction.message`           |
| `ModalContext`           | `ModalSubmitContext`             |

If a subclass overrides a method with an old name, rename the method. The override is not called under the new name.

Import all names from `discord.ext.interaction`. The modules `commands`, `components`, `core` and `interaction` of 0.6.2 are
split or renamed, and remain available as import paths throughout 1.x.

## Removed

### `discord.ext.commands`
The package no longer uses `discord.ext.commands`.

* A client that is also a `commands.Bot`, such as `class Bot(commands.Bot, interaction.Client)`, is not supported.
  Use `interaction.Client` or `interaction.AutoShardedClient`.
* A `discord.app_commands.CommandTree` is not supported. Define all commands with this package.
* The errors are no longer subclasses of the errors of `discord.ext.commands`. Replace, for example, `except commands.CommandNotFound`
  with `except interaction.CommandNotFound`.

### Checks
The module `checks`, the argument `checks` and the event `on_command_permission_error` are removed.
Check decorators of discord.py raise a `TypeError`. Pass the arguments that followed `checks` by keyword, as their positions have changed.

| 0.6.2                                                          | 1.0                                                                                    |
|----------------------------------------------------------------|----------------------------------------------------------------------------------------|
| `has_permissions`, `has_guild_permissions`                     | `@interaction.permission.has_permission()`                                             |
| `guild_only`, `dm_only`                                        | `@interaction.permission.guild_only()`, `@interaction.permission.context(guild=False)` |
| `is_nsfw`                                                      | `@interaction.permission.nsfw()`                                                       |
| `bot_has_permissions`, `bot_has_guild_permissions`             | `ctx.app_permissions` in the function                                                  |
| `has_role`, `has_any_role`, `bot_has_role`, `bot_has_any_role` | `ctx.author.roles` or `ctx.guild.me.roles` in the function                             |
| `is_owner`                                                     | `await client.is_owner(ctx.author)` in the function                                    |
| `check`, `check_any`                                           | A condition in the function, or `Client.can_run`                                       |

The decorators of `interaction.permission` are checked by Discord. Conditions in the function are checked by the bot.

```python
@interaction.command()
@interaction.permission.guild_only()
@interaction.permission.has_permission(manage_messages=True)
async def purge(ctx: interaction.ApplicationContext):
    if not ctx.app_permissions.manage_messages:
        await ctx.send("I need the permission Manage Messages.", hidden=True)
        return
    ...
```

`Client.can_run` applies to all commands and components. If it returns `False` or raises an `interaction.CheckFailure`,
the error is passed to `on_interaction_command_error` or `on_component_permission_error`.

```python
class Bot(interaction.Client):
    async def can_run(self, ctx) -> bool:
        return ctx.guild_id is not None
```

### Events

| 0.6.2                                         | 1.0                            |
|-----------------------------------------------|--------------------------------|
| `on_command`                                  | `on_interaction_command`       |
| `on_payload_receive`, `on_interaction_create` | `on_interaction` of discord.py |

* Register `on_interaction_command` with `@client.listener()`. With `@client.event` or as a method of a subclass, it replaces the execution of commands.
* `on_socket_raw_receive` requires `enable_debug_events=True`.
* Remove `super().on_ready()` and `super().on_socket_raw_receive()`. The client does not define these methods.

### Other names
* `enums.Locale`: Use `discord.Locale`. The names of the members are identical.
* `message.MessageSendable`: Use `interaction.MessageTransferable`. `message.MessageCommand` has no replacement.
* Names of other packages, such as `CommandError` and `MissingPermissions` of `discord.ext.commands`, cannot be imported from this package.

## Changed

### Context
* `ctx.target("users")` is renamed to `ctx.resolve_target("users")`. `ctx.target` is the user or message of a context menu command.
* `ctx.guild_id` and `ctx.channel_id` are `int`. `ctx.locale` and `ctx.guild_locale` are `discord.Locale`.
* `ctx.options` contains the names of the options on Discord, not the names of the parameters.
* Mentionable options are objects, not ID strings. Channels that are not cached are an `AppCommandChannel`. Call `fetch()` for the full channel.
* In autocomplete, the focused value is always a `str`. Users, roles and channels without data are a `discord.Object`, not `None`.

### Responses
* `ctx.edit()` and `ctx.update()` change only the passed arguments. To remove the content or the components, pass `content=None` or `components=[]`.
* `ctx.update()` always edits the message of the component. After `ctx.defer()`, it raises a `RuntimeError`. Use `ctx.defer_update()`.
* `ctx.send(hidden=True)` after `ctx.defer()` raises a `RuntimeError`. Use `ctx.defer(hidden=True)`.
* `ctx.send()` after `ctx.defer_update()` sends a new message instead of editing the message of the component.
* `ctx.defer()` and `ctx.modal()` after a response raise a `RuntimeError` instead of a `discord.HTTPException`.
* `ctx.send()` and `ctx.update()` apply the default `allowed_mentions` of the client.

### Components and modals
* `required` of `TextInput` is `True` by default. Specify `required=False` for optional inputs.
* A component is processed only once: by `wait_for_component`, `wait_for_global_component` or `detect_component`, in this order.
  If `check` returns `False`, the component is passed on to the next one.
* `wait_for_component` distinguishes between uppercase and lowercase letters in the `custom_id`.
* `Client.can_run` also applies to `wait_for_component`. A rejection is passed only to `on_component_permission_error`, not to `on_component_error`.
* The client does not call `process_components()`. Use `detect_component` or a listener for `on_components` instead of overriding it.
* `get_detect_component()` returns a copy. Changes to it do not affect the client.
* Invalid components raise a `ComponentError`, which is a `ValueError`, instead of a `discord.HTTPException`.
* `message.components` also contains Components V2, and an `UnknownComponent` for unknown types.
* `on_modal` is not dispatched for a `discord.ui.Modal`.

### Cogs
* `add_interaction_cog` requires an instance. Passing a class raises a `TypeError`.
* The commands of a cog are copied when it is registered. Use `cog.ping` instead of `MyCog.ping` to access a registered command.
* The names of cogs must be unique. To register a second instance of a class, specify `add_interaction_cog(cog, name=...)`.
* The items of a cog are registered in the order of their definition, not by name.
* The attribute `scope` of a cog is reserved for the servers in which its commands are registered.

### Commands
* Options are assigned to the parameter of the same name, then to the remaining parameters in order.
* Type hints such as `discord.TextChannel` restrict the channels that can be selected. For all channels, use `discord.abc.GuildChannel`.
* `choices` with `autocomplete`, and `min_value`, `max_value`, `choices` or `autocomplete` for `bool`, raise a `TypeError`.
* `sync_command` of the decorator is applied by `add_interaction_command` and `delete_interaction`.
* A guild command runs only if it is registered on the client as a guild command, for example with `add_interaction_guild_command`.
* `fetch_commands()` returns four dictionaries: chat input, user, message and entry point commands.
* `edit_command()` resets the permissions, the localizations and `nsfw` if they are not specified for the command.
