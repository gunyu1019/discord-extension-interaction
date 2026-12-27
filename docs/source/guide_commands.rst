Commands
========

.. currentmodule:: discord.ext.interaction

Describes the types of commands, subcommands, and how to group commands in a class.

.. note::

   The examples of the guides omit the imports of ``discord`` and ``interaction``, the creation of the ``client`` and ``client.run()``.
   For the complete code, see :doc:`tutorial_first_command`.

Types of commands
-----------------

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * - Type
     - Usage
     - Decorator
   * - Slash command
     - Type ``/`` in a channel
     - :func:`@interaction.command() <command>`
   * - User command
     - Right-click a user and select **Apps**
     - :func:`@interaction.user() <user>`
   * - Message command
     - Right-click a message and select **Apps**
     - :func:`@interaction.message() <message>`

All types receive a context as the first argument and are registered with :meth:`Client.add_interaction_command`.
Responses, permissions and server restrictions are configured in the same way for all types.

Creating a slash command
------------------------

.. code-block:: python

   @interaction.command(name="rules", description="Show a rule of this server")
   async def show_rule(ctx: interaction.ApplicationContext, number: int = 1):
       await ctx.send(f"Rule {number}: Be kind to each other.")


   client.add_interaction_command(show_rule)

``/rules`` responds with "Rule 1: Be kind to each other.". With 2 for ``number``, the response begins with "Rule 2".

If ``name`` is omitted, the name of the function is used as the name of the command.
Each parameter after ``ctx`` is an option. For details, see :doc:`guide_options`.

The other arguments of the decorator are described in the following guides.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Argument
     - Guide
   * - ``options``
     - :doc:`guide_options`
   * - ``name_localizations``, ``description_localizations``
     - :doc:`guide_localization`
   * - ``nsfw``, ``default_member_permissions``, ``contexts``, ``integration_types``
     - :doc:`guide_permissions`
   * - ``scope``
     - :doc:`guide_guild_commands`
   * - ``sync_command``
     - :doc:`guide_synchronization`

Creating a user or message command
----------------------------------

User commands and message commands are executed on a selected user or message, and do not support options.
The selected user or message is available as ``ctx.target``.

.. code-block:: python

   @interaction.user(name="Wave")
   async def wave(ctx: interaction.UserCommandContext):
       await ctx.send(f"{ctx.author.mention} waves at {ctx.target.mention}.")


   @interaction.message(name="Save message")
   async def save_message(ctx: interaction.MessageCommandContext):
       await ctx.send(f"Saved: {ctx.target.jump_url}", hidden=True)


   client.add_interaction_command(wave)
   client.add_interaction_command(save_message)

**Wave** is displayed in the **Apps** menu of a user, and **Save message** in the **Apps** menu of a message.

.. photo:: commands-user-menu

   **Wave** in the **Apps** menu of a user

.. list-table::
   :header-rows: 1
   :widths: 24 38 38

   * - Attribute
     - :class:`UserCommandContext`
     - :class:`MessageCommandContext`
   * - ``ctx.author``
     - The user of the command
     - The user of the command
   * - ``ctx.target``
     - The selected user, a :class:`discord.Member` or :class:`discord.User`
     - The selected message, a :class:`Message`
   * - ``ctx.user``
     - Same as ``ctx.target``
     - Not available
   * - ``ctx.message``
     - Not available
     - Same as ``ctx.target``

* Unlike the names of slash commands, the names can contain spaces and uppercase letters.
* ``description`` is not supported by Discord for these types.
* If the selected user is not a member of the server, ``ctx.target`` is a :class:`discord.User`.

Creating subcommands
--------------------

A command can be divided into subcommands. Each subcommand has its own function and options.

.. code-block:: python

   @interaction.command(description="Short texts that the bot remembers")
   async def note(ctx: interaction.ApplicationContext):
       pass  # Never runs, because the command has subcommands.


   @note.subcommand(description="Show a note")
   async def show(ctx: interaction.ApplicationContext, title: str):
       await ctx.send(f"Here is the note {title}.")


   @note.subcommand(description="Write a new note")
   async def write(ctx: interaction.ApplicationContext, title: str, text: str):
       await ctx.send(f"Saved {title}: {text}")


   client.add_interaction_command(note)

``/note show`` and ``/note write`` are displayed in the command list. ``/note`` alone cannot be used.
Only the top-level command is registered. Its subcommands are registered with it.

.. photo:: commands-subcommands

   The subcommands of ``/note``

Subcommand groups
`````````````````

Subcommands can be divided into groups. The following example defines ``/note reader add`` and ``/note reader show_all``.

.. code-block:: python

   @note.subcommand_group(description="People who can read a note")
   async def reader(ctx: interaction.ApplicationContext):
       pass  # A group is not run either.


   @reader.subcommand(description="Let a member read a note")
   async def add(ctx: interaction.ApplicationContext, title: str, member: discord.Member):
       await ctx.send(f"{member.mention} can read {title} now.")


   @reader.subcommand(description="Show who can read a note")
   async def show_all(ctx: interaction.ApplicationContext, title: str):
       await ctx.send(f"Nobody can read {title} yet.")

.. note::

   Define all subcommands and groups before ``client.add_interaction_command(note)`` is called.
   The options of subcommands that are defined later are not registered.

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - Target
     - Constraints
   * - Command
     - Up to 25 subcommands and groups in total. A command with subcommands cannot have options.
   * - Group
     - Up to 25 subcommands. Groups cannot be nested.
   * - Permissions and ``scope``
     - Specified on the top-level command and applied to all subcommands. For different permissions, create separate commands.

Grouping commands in a cog
--------------------------

A *cog* is a class that groups commands. The commands can share data through ``self``.

.. code-block:: python

   class Counter:
       def __init__(self, bot: interaction.Client):
           self.bot = bot
           self.count = 0

       @interaction.command(description="Count one further")
       async def count_up(self, ctx: interaction.ApplicationContext):
           self.count += 1
           await ctx.send(f"The counter is at {self.count}.")

       @interaction.listener()
       async def on_ready(self):
           print(f"{self.bot.user} is ready to count.")


   client.add_interaction_cog(Counter(client))

:meth:`Client.add_interaction_cog` registers all commands, subcommands, :doc:`component handlers <guide_components>`, :doc:`modal handlers <guide_modals>` and :doc:`listeners <guide_events>` of the class.

* Pass an instance, such as ``Counter(client)``. Passing the class raises a ``TypeError``.
* ``client.cog["Counter"]`` returns the registered instance. The key is the name of the class, or the ``name`` passed to ``add_interaction_cog()``.
* The class attribute ``scope`` restricts the commands to specific servers. See :doc:`guide_guild_commands`.

To place each cog in a separate file, see :doc:`guide_extensions`.

Removing commands
-----------------

.. code-block:: python

   client.delete_interaction(show_rule)
   client.remove_interaction_cog("Counter")

Removed commands are no longer executed.
If the commands are synchronized, they are also deleted from Discord, including the permissions configured by server administrators.

Limits
------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Item
     - Limit
   * - Name of a slash command, subcommand or group
     - 1 to 32 characters. Lowercase letters of any language, digits, ``-`` and ``_``
   * - Name of a user or message command
     - 1 to 32 characters
   * - Description
     - 1 to 100 characters
   * - Global commands per bot
     - 100 slash commands, 15 user commands and 15 message commands
   * - Guild commands per server
     - Same numbers, counted separately for each server
   * - Total size of a command
     - 8000 characters for all names, descriptions and values

Commands of the same type must have different names. Registering a duplicate name raises a :exc:`CommandRegistrationError`.
The other limits are checked during the synchronization. A command that exceeds a limit is skipped with a :exc:`CommandLimitError`.

See also
--------

* :doc:`api_commands` - Arguments of the decorators
* :doc:`guide_options` - Types, ranges and choices of options
* :doc:`guide_responses` - Responding to commands
