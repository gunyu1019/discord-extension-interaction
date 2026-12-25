# Changelog

`B-xx` are the bug numbers of the 1.0 work. For what you have to change, read the [migration guide](MIGRATION.md).

## 1.0.0 (changes since 0.6.2)

Entries marked *0.7.0* were already released in 0.7.0.

### Added
* Autocomplete handlers per option (`@command.autocomplete`) and `on_autocomplete_error`.
* Localization of commands, subcommands, groups, options and choices, with a function per language.
* `interaction.permission`: NSFW, default member permissions, contexts and installation types.
* Guild commands, `GuildScope`, `client.cog` and `remove_interaction_cog`.
* `unload_extension` and `reload_extension`.
* Synchronization preview and policies (`plan_sync_commands`, `apply_sync_commands`, `set_sync_command`), `on_command_sync_error`
  and checks of Discord's command limits.
* `fetch_guild_commands` and `overwrite_commands`.
* Entry point commands of Activities and `ctx.launch_activity()`.
* Select menus for users, roles, mentionables and channels, premium buttons, automatic action rows.
* Components V2, including `Collapsible` and `OverflowMenu`; `UnknownComponent`; component validation errors.
* Regex `custom_id`, several IDs in `wait_for_component`, `ignore_component_custom_id`.
* Modal inputs (`Label`, `RadioGroup`, `CheckboxGroup`, `Checkbox`, `FileUpload`, `ColorPicker`), `detect_modal`,
  `wait_for_modal`, `on_modal_complete`, `on_modal_error`.
* Receiving interactions over HTTP (`AiohttpInteractionAdapter`, extra `http`).
* `CommandPermissionsAPI`.
* Context information (`me`, `permissions`, `app_permissions`, `context`, `entitlements`, `envelope`, ...),
  `ctx.fetch()`, `ctx.followup_remaining`, `ctx.resolved_values`.
* `poll`, `silent`, `delete_after`, `nonce` for messages; `min_length`, `max_length` options (*0.7.0*); `file_types` options.
* `Message.from_message()` and `ctx.interaction` (*0.7.0*).

### Changed
* discord.py 2.7.1 or newer, below 3; events are received through discord.py (*0.7.0*).
* The package no longer uses `discord.ext.commands`. Its errors are classes of its own, with the new
  `ExtensionError` and `CheckFailure`. A client that is also a `commands.Bot`, or has an
  `app_commands.CommandTree`, is not supported.
* `add_interaction`, `listen`, `interaction.context` and `ModalContext` are renamed; the old names are deprecated.
* `ctx.target` is a property; the method is `ctx.resolve_target`.
* `ctx.edit()` and `ctx.update()` change only what is passed.
* A component is handled in one place only.
* `TextInput(required=...)` defaults to `True`.
* `add_interaction_cog` needs an instance, and registers the items of a cog in the order they are written.
* Errors of components and modals reach `Client.on_error` too, like those of commands.
* `ctx.locale` is a `discord.Locale` (*0.7.0*).

### Removed
* `checks.py` and `on_command_permission_error`.
* `on_command`: use `on_interaction_command`.
* `MessageCommand` and `MessageSendable` of the module `message`, which nothing used.
* `enums.Locale`.
* `on_payload_receive` and `on_interaction_create` (*0.7.0*).

### Fixed

Responses
* B-01: `update()` after a response sent a new message.
* B-02: `send(hidden=True)` after `defer()` was silently public.
* B-03: `send` and `update` ignored the default `allowed_mentions` (*0.7.0*).
* B-04: a first response with a file was deferred first.
* B-05: `update()` after `defer()` left "thinking" behind.
* B-06: `update(content=...)` removed the components.
* B-07: `edit()` without content removed it (*0.7.0*).
* B-08: `defer()` or `modal()` after a response sent a second initial response.
* B-09: a failed `modal()` or `autocomplete()` counted as a response (*0.7.0*).
* B-10, B-11: `update()` after `defer_update()` responded twice with a file, or failed in threads (*0.7.0*).
* B-12: `suppress_embeds` was ignored in follow-ups.

Received values
* B-13: commands of a guild that is not cached failed. B-14: `ctx.channel` was `None` in threads.
* B-28: attachment options failed (*0.7.0*). B-29: mentionable options were ID strings (*0.7.0*).
* B-30: role options failed without a cached guild (*0.7.0*).
* `ctx.content` of a subcommand shows its name and values instead of an internal object.
* B-31: an empty number failed autocomplete. B-32: the focused option of a subcommand was unknown.

Component events
* B-15: `on_components_cancelled` fired for buttons of a `discord.ui.View`. B-16: it also fired after an error.
* B-17: `custom_id` with capitals was never matched (*0.7.0*). B-18: two handlers both answered.
* B-19: `on_component_complete` fired when a check failed (*0.7.0*). B-20: a rejection by `can_run` fired three events.
* B-21, B-22: waiters piled up or removed each other (*0.7.0*). B-23: `component_type=interaction.Button` never matched.

Commands and synchronization
* B-24, B-25: subcommands in groups failed (*0.7.0*). B-26: options in another order than the arguments mixed values up.
* B-27: `discord.Member` and `discord.Thread` hints failed (*0.7.0*).
* B-33: one failing command stopped synchronization. B-34: a reconnect deleted commands again.
* B-35: an Activity's entry point command broke synchronization.
* B-36, B-37: `edit_command`, `delete_command` and the cache of `fetch_command` used the wrong ID (*0.7.0*).

Extensions, listeners and messages
* B-38: `load_extensions` loaded `__init__.py`. B-39: a failing `setup` left registrations behind.
* B-40: `remove_listener` without a name did nothing. B-41: `remove_setup_hook` added the hook again (*0.7.0*).
* B-42: stickers were sent wrong (*0.7.0*). B-43: keeping attachments on edit failed (*0.7.0*).
