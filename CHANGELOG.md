## 1.0.0
> **Note:**
> Some changes require modifications of existing code. For details, see the [migration guide](MIGRATION.md). ([#17](https://github.com/gunyu1019/discord-extension-interaction/issues/17))

* **Require discord.py 2.7.1 or newer, below 3, and receive interactions through its events.** ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
  * Remove the dependency on `discord.ext.commands`. `commands.Bot` and `app_commands.CommandTree` are not supported.
* **Support autocomplete for the options of a command.**
  ```python
  @tag.autocomplete(option_name="name")
  async def suggest_tags(ctx: interaction.AutocompleteContext):
      return [name for name in TAGS if ctx.options["name"] in name][:25]
  ```
  * Add the event `on_autocomplete_error`.
* **Support localization of commands, subcommands, groups, options and choices.**
  ```python
  @schedule.localization(discord.Locale.korean, name="일정", description="다음 모임 날짜를 보여 줍니다")
  async def schedule_korean(ctx: interaction.ApplicationContext):
      await ctx.send("다음 모임은 금요일입니다.")
  ```
* **Support guild commands.**
  ```python
  client.add_interaction_guild_command(usage, 123456789012345678)
  ```
  * Add `GuildScope` to add and remove the servers of a command while the bot is running.
  * Add `fetch_guild_commands` function to retrieve the commands registered in a server.
* **Support Components V2.**
  ```python
  layout = interaction.Container(
      [
          interaction.TextDisplay("## Movie night\nFriday, 8 pm"),
          interaction.Separator(),
          interaction.ActionRow([interaction.Button(discord.ButtonStyle.primary, "Join", custom_id="join")]),
      ]
  )
  await ctx.send(components=[layout])
  ```
  * Add `Section`, `Thumbnail`, `MediaGallery`, `File`, `Collapsible` and `OverflowMenu`.
* **Support more input components in modals.**
  ```python
  await ctx.modal("feedback", "Feedback", [interaction.Label(interaction.FileUpload("image"), label="Image")])
  form = await client.wait_for_modal("feedback", timeout=600)
  ```
  * Add `Label`, `RadioGroup`, `CheckboxGroup`, `Checkbox`, `FileUpload` and `ColorPicker`.
  * Add `detect_modal` decorator and `wait_for_modal` function to handle submissions.
  * Add the events `on_modal_complete` and `on_modal_error`.
* **Support receiving interactions over HTTP.**
  ```python
  adapter = AiohttpInteractionAdapter(client, public_key=PUBLIC_KEY)
  adapter.register(app, "/interactions")
  ```
  * The extra `http` is required.
* **Support the entry point commands of Activities.**
  * Add `add_activity_command` and `ctx.launch_activity()` functions.
* Add `interaction.permission` to restrict the members, places and installation types of a command.
  ```python
  @interaction.command(description="Delete the latest messages")
  @interaction.permission.guild_only()
  @interaction.permission.has_permission(manage_messages=True)
  async def clean(ctx: interaction.ApplicationContext, count: int):
      ...
  ```
* Add functions to control the synchronization of commands.
  * Add `plan_sync_commands` to preview the changes, and `apply_sync_commands` to apply them.
  * Add `set_sync_command` to specify the allowed operations.
  * Add `overwrite_commands` to replace all registered commands.
  * Add the event `on_command_sync_error`, and check commands against the limits of Discord.
* Add `unload_extension`, `reload_extension` and `remove_interaction_cog` functions, and the attribute `client.cog`.
* Add select menus for users, roles, mentionables and channels, and premium buttons.
* Add support for regular expressions in `detect_component` and for multiple IDs in `wait_for_component`.
* Add `ComponentError`, which is raised if invalid components are passed.
* Add `CommandPermissionsAPI` to manage the permissions of commands in a server.
* Add `poll`, `silent` and `delete_after` parameters to responses. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
* Add `Message.from_message` function to convert a message of discord.py. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
* Add `min_length`, `max_length` and `file_types` parameters to options.
* Add `permissions`, `app_permissions`, `context`, `entitlements`, `resolved_values`, `followup_remaining` and `interaction` attributes to the context.
* **Rename `add_interaction`, `listen`, `interaction.context` and `ModalContext`.**
  * Use `add_interaction_command`, `listener`, `interaction.message` and `ModalSubmitContext` instead. The old names are deprecated.
* **Change `ctx.target` from a function to a property.**
  * Use `ctx.resolve_target()` instead of `ctx.target()`.
* **Change `add_interaction_cog` to require an instance.**
  * The items of a cog are registered in the order of their definition.
* Change `ctx.edit()` and `ctx.update()` to modify only the passed arguments.
* Change the default value of `required` in `TextInput` to `True`.
* Pass the errors of components to `Client.on_error`.
* **Remove the module `checks` and the event `on_command_permission_error`.**
  * Use `interaction.permission` or `Client.can_run` instead.
* Remove the events `on_command`, `on_payload_receive` and `on_interaction_create`.
* Remove `enums.Locale`, `message.MessageCommand` and `message.MessageSendable`.
* [Fix] (Response) Edit the message in `ctx.update()` after a response, instead of sending a new message.
* [Fix] (Response) Keep the components if only the content is passed to `ctx.update()`.
* [Fix] (Response) Keep the content if it is not passed to `ctx.edit()`. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
* [Fix] (Response) Correct `ctx.update()` after `ctx.defer_update()` in threads and with files. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
* [Fix] (Response) Raise a `RuntimeError` for `ctx.send(hidden=True)` after `ctx.defer()`, instead of displaying the message to everyone.
* [Fix] (Response) Apply the default `allowed_mentions` of the client. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
* [Fix] (Response) Apply `suppress_embeds` to follow-up messages.
* [Fix] (Message) Correct sending stickers and keeping attachments on edits. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
* [Fix] (Command) Process commands in servers that are not cached.
* [Fix] (Command) Return the thread for `ctx.channel` instead of `None`.
* [Fix] (Command) Process subcommands in groups. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
* [Fix] (Command) Assign options to the parameters of the same name, regardless of their order.
* [Fix] (Command) Support the type hints `discord.Attachment`, `discord.Member` and `discord.Thread`, and pass mentionable options as objects instead of ID strings. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
* [Fix] (Autocomplete) Accept empty `float` options, and return the focused option of subcommands.
* [Fix] (Component) Receive components with uppercase letters in the `custom_id` in `wait_for_component`. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
* [Fix] (Component) Avoid interference between simultaneous calls of `wait_for_component`. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
* [Fix] (Component) Correct the condition of `component_type=interaction.Button`.
* [Fix] (Component) Process a component with only one handler.
* [Fix] (Component) Avoid dispatching `on_components_cancelled` for buttons of a `discord.ui.View` and after errors.
* [Fix] (Modal) Avoid dispatching `on_modal` for a `discord.ui.Modal`.
* [Fix] (Synchronization) Continue the synchronization after a command with an error.
* [Fix] (Synchronization) Avoid deleting commands again after each reconnect.
* [Fix] (Synchronization) Keep the entry point command of an Activity, instead of stopping with an error.
* [Fix] (Synchronization) Use the correct command ID in `edit_command` and `delete_command`. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))
* [Fix] (Extension) Skip `__init__.py` in `load_extensions`.
* [Fix] (Extension) Remove the registered commands if `setup` fails.
* [Fix] (Listener) Remove the listener in `remove_listener` if no name is passed.
* [Fix] (Listener) Remove the hook in `remove_setup_hook` instead of adding it again. ([#19](https://github.com/gunyu1019/discord-extension-interaction/pull/19))

## 0.6.2
* [Fix] Missing type import in `client.py`. ([#15](https://github.com/gunyu1019/discord-extension-interaction/pull/15))

## 0.6.1
* Update `requirements.txt` and add `extras_require`. ([#14](https://github.com/gunyu1019/discord-extension-interaction/pull/14))
