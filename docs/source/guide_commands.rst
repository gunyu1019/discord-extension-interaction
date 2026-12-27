Commands
========

.. currentmodule:: discord.ext.interaction

This guide shows the three kinds of commands, how to put several actions under one name, and how to keep related commands together in a class.

The examples of all guides leave out what every bot has: the imports of ``discord`` and ``interaction``, the ``client`` and ``client.run()``.
They are the same as in :doc:`tutorial_first_command`.

Kinds of commands
-----------------

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * - Kind
     - Where users find it
     - How you define it
   * - Slash command
     - Typing ``/`` in a channel
     - :func:`@interaction.command() <command>`
   * - User command
     - Right-clicking a user, then **Apps**
     - :func:`@interaction.user() <user>`
   * - Message command
     - Right-clicking a message, then **Apps**
     - :func:`@interaction.message() <message>`

All three are functions with a context as the first argument, and all three are added with :meth:`Client.add_interaction_command`.
What they answer, who may use them and where they are registered works in the same way.

Slash commands
--------------

.. code-block:: python

   @interaction.command(name="rules", description="Show a rule of this server")
   async def show_rule(ctx: interaction.ApplicationContext, number: int = 1):
       await ctx.send(f"Rule {number}: Be kind to each other.")


   client.add_interaction_command(show_rule)

``/rules`` answers "Rule 1: Be kind to each other.", and with ``number`` set to 2 the text begins with "Rule 2".

Without ``name``, the command has the name of the function.
Every parameter after ``ctx`` is an option, which :doc:`guide_options` explains.

The other arguments of the decorator belong to topics that have their own guide.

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

User and message commands
-------------------------

These commands belong to something that the user has selected, so they need no options.
The function receives it as ``ctx.target``.

.. code-block:: python

   @interaction.user(name="Wave")
   async def wave(ctx: interaction.UserCommandContext):
       await ctx.send(f"{ctx.author.mention} waves at {ctx.target.mention}.")


   @interaction.message(name="Save message")
   async def save_message(ctx: interaction.MessageCommandContext):
       await ctx.send(f"Saved: {ctx.target.jump_url}", hidden=True)


   client.add_interaction_command(wave)
   client.add_interaction_command(save_message)

A right-click on a user now shows **Wave** in the menu **Apps**, and a right-click on a message shows **Save message**.

.. photo:: commands-user-menu

   **Wave** in the menu **Apps** of a user

.. list-table::
   :header-rows: 1
   :widths: 24 38 38

   * - Attribute
     - :class:`UserCommandContext`
     - :class:`MessageCommandContext`
   * - ``ctx.author``
     - Who used the command
     - Who used the command
   * - ``ctx.target``
     - The selected user, a :class:`discord.Member` or :class:`discord.User`
     - The selected message, a :class:`Message`
   * - ``ctx.user``
     - The same as ``ctx.target``
     - Not available
   * - ``ctx.message``
     - Not available
     - The same as ``ctx.target``

* The names may have spaces and capital letters, unlike those of slash commands.
* There is no ``description``, because Discord does not allow one.
* ``ctx.target`` is a :class:`discord.User` if the selected user is not in the server, for example after leaving it.

Subcommands
-----------

A command can have several actions. Each action is a function of its own with its own options.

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

Users now see ``/note show`` and ``/note write`` in the list. ``/note`` alone is not there any more.
Only the command itself is added to the client. Its subcommands come along.

.. photo:: commands-subcommands

   The subcommands of ``/note``

If there are many of them, a group adds one more level.
Subcommands and groups have to be above the line ``client.add_interaction_command(note)``. The client does not know the options of those that are defined later.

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

These are ``/note reader add`` and ``/note reader show_all``.

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - What it can have
     - Rule
   * - A command
     - Up to 25 subcommands and groups together. It can not have options of its own then.
   * - A group
     - Up to 25 subcommands, but no other group.
   * - Permissions and ``scope``
     - Only the command has them, and they apply to all of its subcommands. Use separate commands if the permissions differ.

Commands in a class
-------------------

A class that keeps commands together is called a *cog*. The commands can share data through ``self``.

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

:meth:`Client.add_interaction_cog` adds everything in the class: commands with their subcommands, :doc:`component <guide_components>` and :doc:`modal <guide_modals>` functions, and :doc:`listeners <guide_events>`.
You do not call ``add_interaction_command()`` for them.

* Pass an object, so ``Counter(client)`` and not ``Counter``. The class alone raises a ``TypeError``.
* ``client.cog["Counter"]`` returns the object later. The key is the name of the class, or the ``name`` that you give to ``add_interaction_cog()``.
* With an attribute ``scope`` in the class, the commands are only available in certain servers. See :doc:`guide_guild_commands`.

Usually every cog has its own file, which :doc:`guide_extensions` is about.

Removing commands
-----------------

.. code-block:: python

   client.delete_interaction(show_rule)
   client.remove_interaction_cog("Counter")

From then on, the client does not run these commands any more.
If they are synchronized, they are deleted at Discord as well, with the permissions that administrators have set for them.

Names and limits
----------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What
     - Limit
   * - Name of a slash command, subcommand or group
     - 1 to 32 characters: lowercase letters of any language, digits, ``-`` and ``_``
   * - Name of a user or message command
     - 1 to 32 characters
   * - Description
     - 1 to 100 characters
   * - Global commands of a bot
     - 100 slash commands, 15 user commands and 15 message commands
   * - Commands of one server
     - The same number again, for each server
   * - One command with everything in it
     - 8000 characters for all names, descriptions and values together

Two commands of the same kind can not have the same name. Adding the second one raises a :exc:`CommandRegistrationError`.
The other limits are checked when the commands are sent to Discord, and a command that breaks one is skipped with a :exc:`CommandLimitError`.

See also
--------

* :doc:`api_commands`: all arguments of the decorators
* :doc:`guide_options`: types, limits and choices of the options
* :doc:`guide_responses`: everything a command can answer
