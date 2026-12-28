# Changelog

## 1.0.0

Changes since 0.6.2. For the changes that require modifications of existing code, see the [migration guide](MIGRATION.md).

### Added
* Autocomplete with `@command.autocomplete` and the event `on_autocomplete_error`
* Localization of commands, subcommands, groups, options and choices
* `interaction.permission` for default member permissions, contexts, installation types and age-restricted commands
* Guild commands with `GuildScope` and `add_interaction_guild_command`
* Synchronization with `plan_sync_commands`, `apply_sync_commands`, `set_sync_command`, `overwrite_commands` and the event
  `on_command_sync_error`. Commands are checked against the limits of Discord.
* `unload_extension`, `reload_extension`, `remove_interaction_cog` and `client.cog`
* Entry point commands of Activities and `ctx.launch_activity()`
* Select menus for users, roles, mentionables and channels, and premium buttons
* Components V2, including `Collapsible` and `OverflowMenu`
* Validation of components before they are sent (`ComponentError`)
* Regular expressions as the `custom_id` of `detect_component`, and multiple IDs in `wait_for_component`
* Modals with `Label`, `RadioGroup`, `CheckboxGroup`, `Checkbox`, `FileUpload` and `ColorPicker`, `detect_modal`,
  `wait_for_modal` and the events `on_modal_complete` and `on_modal_error`
* Receiving interactions over HTTP with `AiohttpInteractionAdapter` (extra `http`)
* `CommandPermissionsAPI`
* Attributes of the context, such as `permissions`, `app_permissions`, `context`, `entitlements`, `resolved_values`,
  `followup_remaining` and `interaction`
* `poll`, `silent` and `delete_after` for responses, and `Message.from_message()`
* `min_length`, `max_length` and `file_types` for options

### Changed
* discord.py 2.7.1 or newer, below 3, is required. Interactions are received through its events.
* The package no longer uses `discord.ext.commands`. `commands.Bot` and `app_commands.CommandTree` are not supported.
* `add_interaction`, `listen`, `interaction.context` and `ModalContext` are renamed. The old names are deprecated.
* `ctx.target` is a property. The method is renamed to `ctx.resolve_target()`.
* `ctx.edit()` and `ctx.update()` change only the passed arguments.
* A component or a modal is processed by only one waiting function or handler.
* `required` of `TextInput` is `True` by default.
* `add_interaction_cog` requires an instance and registers the items of a cog in the order of their definition.
* Errors of components are also passed to `Client.on_error`.

### Removed
* The module `checks` and the event `on_command_permission_error`
* The events `on_command`, `on_payload_receive` and `on_interaction_create`
* `enums.Locale`, `message.MessageCommand` and `message.MessageSendable`

### Fixed

Responses
* `ctx.update()` sent a new message if a response had already been sent, and removed the components if only `content` was passed.
* `ctx.update()` failed after `ctx.defer_update()` in threads and with files.
* `ctx.edit()` removed the content if `content` was not passed.
* `ctx.send(hidden=True)` after `ctx.defer()` was displayed to everyone. It now raises a `RuntimeError`.
* The default `allowed_mentions` of the client, and `suppress_embeds` of follow-ups, were ignored.
* Stickers could not be sent, and attachments could not be kept when a message was edited.

Commands and options
* Commands failed in servers that are not cached, and `ctx.channel` was `None` in threads.
* Subcommands in groups failed.
* Options were passed to the wrong parameters if their order was different.
* Options with the type hints `discord.Attachment`, `discord.Member` and `discord.Thread` failed, and mentionable options were passed as ID strings.
* Autocomplete failed for empty `float` options, and the focused option of a subcommand was not available.

Components and modals
* `wait_for_component` did not receive components with uppercase letters in the `custom_id`, and `component_type=interaction.Button` never matched.
* Multiple handlers responded to the same component, and simultaneous calls of `wait_for_component` affected each other.
* `on_components_cancelled` was dispatched for buttons of a `discord.ui.View` and after errors, and `on_modal` for a `discord.ui.Modal`.

Synchronization and extensions
* A command with an error stopped the synchronization, and commands were deleted again after each reconnect.
* The synchronization failed for applications with the entry point command of an Activity.
* `edit_command` and `delete_command` used the wrong ID.
* `load_extensions` loaded `__init__.py`, and commands remained registered if `setup` failed.
* `remove_listener` without a name had no effect, and `remove_setup_hook` added the hook again.
