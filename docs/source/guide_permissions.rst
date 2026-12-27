Permissions
===========

.. currentmodule:: discord.ext.interaction

This guide shows how to decide who can see a command, where it can be used, and how the bot has to be installed for it.
It also shows what your code has to check itself, for example for buttons.

Who can use a command
---------------------

With :func:`@interaction.permission.has_permission <permission.has_permission>`, Discord only shows a command to members who have certain permissions.

.. code-block:: python

   @interaction.command(description="Let members write only every few seconds")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_channels=True, manage_messages=True)
   async def slowmode(ctx: interaction.ApplicationContext, seconds: int):
       await ctx.channel.edit(slowmode_delay=seconds)
       await ctx.send(f"Everyone can write every {seconds} seconds now.")


   client.add_interaction_command(slowmode)

``/slowmode`` is only in the list of members who have both permissions.
Discord checks this, not your bot, so the function needs no code for it.

* With several permissions, a member needs all of them. The names are those of :class:`discord.Permissions`.
* The owner and the administrators of a server can use every command.
* ``has_permission(administrator=True)`` is for commands that only they should use. Otherwise ask for the permission that fits the action, such as ``ban_members`` for a ban, so that moderators can use the command too.
* The permissions apply to the whole command. On a subcommand, a group or the function of a button, the decorators raise a ``TypeError``. Make a separate command if the permissions differ.
* The decorators work for slash, user and message commands, also in a cog. It does not matter if they are above or below ``@interaction.command``.

What administrators can change
------------------------------

``has_permission()`` is the default for every server. The administrators of a server can decide differently for theirs.

1. Open the server settings, choose **Integrations**, and then **Manage** next to the bot.
2. Allow or forbid the use for roles, members and channels, for the whole bot or for a single command.

.. photo:: permissions-integrations

   The settings of one command under **Integrations**

A role that is allowed for a single command can use it even without the permission in ``has_permission()``.
If it is only allowed for the whole bot, its members still need the permission.
Discord deletes the settings of a command when the command is deleted or gets another name.

So do not treat ``has_permission()`` as a lock. If something must never happen without a permission, check it :ref:`in the function <permissions-in-function>` as well.
A web dashboard can change the same settings with the :doc:`guide_permission_api`.

Where a command can be used
---------------------------

Discord knows three kinds of places. Without a decorator, a command is available in all of them.

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Argument
     - Place
   * - ``guild``
     - The channels of a server
   * - ``dm``
     - Direct messages with your bot
   * - ``private``
     - Direct messages with other people, and group messages. This only has an effect if :ref:`users can install the bot <permissions-install>`.

Turn off the places where the command makes no sense with :func:`@interaction.permission.context <permission.context>`. What you leave out stays ``True``.

.. code-block:: python

   @interaction.command(description="Show what the bot has saved about you")
   @interaction.permission.context(guild=False, private=False)
   async def my_data(ctx: interaction.ApplicationContext):
       await ctx.send(f"Your ID is {ctx.author.id}. Nothing else is saved.")


   client.add_interaction_command(my_data)

``/my_data`` is only in the list of the direct messages with the bot. These are the common combinations:

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Where
     - Decorator
   * - Only in servers
     - ``guild_only()``, which is the same as ``context(dm=False, private=False)``
   * - Only in direct messages with the bot
     - ``context(guild=False, private=False)``
   * - In servers and in direct messages with the bot
     - ``context(private=False)``
   * - Everywhere
     - None, or ``context()``

* There are no server permissions in direct messages. That is why ``has_permission()`` nearly always belongs together with ``guild_only()``.
* If all three arguments are ``False``, ``context()`` raises a ``ValueError``.
* A command for :doc:`certain servers <guide_guild_commands>` is only available there. It can have ``guild_only()``, but every other place raises a ``TypeError``, and so does ``install()``.
* Discord keeps the last places if you delete the decorator from your code. Write ``context()`` to allow the command everywhere again.

.. _permissions-install:

Installed by a server or by a user
----------------------------------

A bot is usually added to a server. But users can also add it to their own account, and then have its commands everywhere.

.. list-table::
   :header-rows: 1
   :widths: 16 34 50

   * - Argument
     - Who installs the bot
     - Where the commands are
   * - ``guild``
     - Someone who manages a server, for the server
     - For all members in this server, and in direct messages with the bot
   * - ``user``
     - Any user, for themselves
     - Only for this user, but in all of their servers and direct messages

New applications can only be added to servers. Turn on **User Install** on the page **Installation** of the `Developer Portal <https://discord.com/developers/applications>`__.
Then choose with :func:`@interaction.permission.install <permission.install>` which commands belong to which installation.

.. photo:: permissions-user-install

   **User Install** on the **Installation** page

.. code-block:: python

   @interaction.command(description="Convert a temperature to Fahrenheit")
   @interaction.permission.install(guild=False)
   @interaction.permission.context()
   async def fahrenheit(ctx: interaction.ApplicationContext, celsius: float):
       await ctx.send(f"{celsius} °C = {celsius * 1.8 + 32:.1f} °F")


   client.add_interaction_command(fahrenheit)

Users who have added the bot can now use ``/fahrenheit`` in every conversation, also with friends who do not know the bot.
``install()`` says for whom the command is there, and ``context()`` in which places. Both have to fit.

In a server that has not added the bot itself, some things are different:

* ``ctx.guild`` is ``None``, and only ``ctx.guild_id`` is set. ``ctx.author`` is a :class:`discord.User` without roles.
* The bot can answer with the methods of the context, but it can not do anything else there, such as deleting messages.
* Others only see the answer if the user may write in the channel.
* After the first answer, the bot can send at most five more messages. ``ctx.followup_remaining`` is the number that is left, see :doc:`guide_responses`.

Without ``install()``, new commands follow the page **Installation**.
Commands that Discord already knows keep their old value when you change something there, so write ``install()`` for them.

Age-restricted commands
-----------------------

Add :func:`@interaction.permission.nsfw <permission.nsfw>` to a command with content for adults.
Only users who are at least 18 years old can use it then, and in a server only in channels that are age-restricted.
In direct messages with the bot, they have to allow such commands in their settings first.

A bot in Discord's App Directory can not have age-restricted commands.

Which settings for which command
--------------------------------

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Command
     - Decorators
   * - Managing a server: bans, deleting messages, settings
     - ``guild_only()`` and ``has_permission(...)``
   * - Information for everyone: help, rules
     - ``context(private=False)``
   * - Personal tools: converting, translating, notes
     - ``install(guild=False)`` and ``context()``
   * - Content for adults
     - ``nsfw()``, and ``guild_only()`` if it belongs in servers

If users can install your bot too, add ``install(user=False)`` to the commands that manage a server. Without the bot in the server, they can not work.

The decorators of :func:`command`, :func:`user` and :func:`message` take the same settings as arguments: ``default_member_permissions``, ``contexts``, ``integration_types`` and ``nsfw``.

.. _permissions-in-function:

Checks in the function
----------------------

Discord does not know what your function does, so you check these things yourself.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Question
     - Code
   * - Does the bot have the permission in this channel?
     - ``ctx.app_permissions.manage_messages``
   * - Does the user have the permission in this channel?
     - ``ctx.permissions.manage_messages``
   * - Does the user have a role?
     - ``ctx.author.get_role(role_id) is not None``
   * - Is the user the owner of the bot?
     - ``await client.is_owner(ctx.author)``

Check the permission of the bot before every action that needs one, as in :doc:`tutorial_permissions`. ``has_permission()`` only concerns the user.

.. code-block:: python

   SUPPORT_TEAM = 123456789012345678  # The ID of a role


   @interaction.command(description="Take the next question")
   @interaction.permission.guild_only()
   async def next_question(ctx: interaction.ApplicationContext):
       if ctx.author.get_role(SUPPORT_TEAM) is None:
           await ctx.send("Only the support team takes questions.", hidden=True)
           return
       await ctx.send(f"{ctx.author.mention} takes the next question.")


   client.add_interaction_command(next_question)

:meth:`Client.is_owner` asks Discord once who owns the bot. If it belongs to a team, these are the members with the role Admin or Developer.
Everyone sees a command with such a check in the list. Commands that only you use are better registered in your own server, see :doc:`guide_guild_commands`.

Buttons and select menus
------------------------

Discord has no permissions for components. Whoever sees a button can press it, even if only moderators can use the command that sent it.

.. code-block:: python

   @interaction.detect_component(custom_id="close_signup")
   async def close_signup(ctx: interaction.ComponentsContext):
       if not ctx.permissions.manage_events:
           await ctx.send("You need the permission Manage Events.", hidden=True)
           return
       await ctx.update(content="The sign-up is closed.", components=[])


   client.add_detect_component(close_signup)

``ctx.permissions`` belongs to the person who pressed the button, not to the one who used the command.

* If only the person who used the command may press the button, compare ``ctx.author`` with ``ctx.message.interaction_metadata.user``.
* Nobody else can press the buttons of a message that you sent with ``hidden=True``.
* The functions of modals have ``ctx.permissions`` too. It is better to check before you open the modal, so that nobody fills it out in vain.

One condition for everything
----------------------------

For a condition that applies to the whole bot, make a subclass of :class:`Client` and override :meth:`Client.can_run`.
The bot asks this method before every command and every component.

.. code-block:: python

   class Bot(interaction.Client):
       blocked = {123456789012345678}  # IDs of users

       async def can_run(self, ctx):
           if ctx.author.id in self.blocked:
               raise interaction.CheckFailure("You can not use this bot any more.")
           return True


   client = Bot(global_sync_command=True, intents=discord.Intents.default())


   @client.listener()
   async def on_interaction_command_error(ctx, error):
       if isinstance(error, interaction.CheckFailure):
           await ctx.send(str(error), hidden=True)


   @client.listener()
   async def on_component_permission_error(ctx, error):
       await ctx.send(str(error), hidden=True)

A blocked user gets the text of the :exc:`CheckFailure` as an answer. Without the two listeners, the user only sees an error from Discord.

* If ``can_run()`` returns ``False`` or raises :exc:`CheckFailure`, the function does not run. The event ``on_interaction_command_error`` follows for a command, and ``on_component_permission_error`` for a component.
* After another exception, it is ``on_interaction_command_error`` or ``on_component_error``.
* Do not forget ``return True`` at the end. Without it, the bot rejects everything.
* ``ctx`` is the context of the command or of the component. A component for :meth:`Client.wait_for_component` is checked too.
* Autocomplete and modals are not checked. The command or button that opens a modal has been checked already.
* A rejected command also appears as an error in the log, a rejected component does not. See :doc:`guide_events`.

See also
--------

* :doc:`api_permissions`: all decorators with their arguments
* :doc:`guide_guild_commands`: commands that only certain servers have
* :doc:`guide_events`: listeners, and where errors arrive
