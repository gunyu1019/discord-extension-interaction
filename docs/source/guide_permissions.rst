Permissions
===========

.. currentmodule:: discord.ext.interaction

Describes how to restrict the users, places and installation types for which a command is available, and how to check conditions in the code.

Restricting users
-----------------

:func:`@interaction.permission.has_permission <permission.has_permission>` displays a command only to members with the specified permissions.

.. code-block:: python

   @interaction.command(description="Let members write only every few seconds")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_channels=True, manage_messages=True)
   async def slowmode(ctx: interaction.ApplicationContext, seconds: int):
       await ctx.channel.edit(slowmode_delay=seconds)
       await ctx.send(f"Everyone can write every {seconds} seconds now.")


   client.add_interaction_command(slowmode)

``/slowmode`` is displayed only to members who have both permissions.
Discord performs the check, so no additional code is required in the function.

* If multiple permissions are specified, all of them are required. For the names, see :class:`discord.Permissions`.
* The owner and the administrators of a server can use all commands.
* Use ``has_permission(administrator=True)`` only for commands that are restricted to administrators. In other cases, specify the permission required for the operation, such as ``ban_members``, so that moderators can also use the command.
* Permissions apply to the entire command. Using the decorators on a subcommand, a group or a component handler raises a ``TypeError``. For different permissions, create separate commands.
* The decorators are available for slash, user and message commands, including commands in a cog, and can be placed above or below ``@interaction.command``.

Settings of the server administrator
------------------------------------

``has_permission()`` specifies the default for all servers. Administrators can change the setting for their own server.

1. Select **Integrations** in the server settings, and click **Manage** next to the bot.
2. Allow or deny the use for roles, members and channels, either for the entire bot or for each command.

.. photo:: permissions-integrations

   The settings of a command under **Integrations**

* A role that is allowed for a specific command can use it without the permissions of ``has_permission()``. If the role is allowed only for the entire bot, the permissions are still required.
* If a command is deleted or renamed, its settings are deleted from Discord.

``has_permission()`` therefore does not guarantee that the user has the permission. For operations that strictly require a permission, also check it :ref:`in the function <permissions-in-function>`.
To change these settings from a web dashboard, see :doc:`guide_permission_api`.

Restricting places
------------------

Discord distinguishes three places in which a command can be used. By default, a command is available in all of them.

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Argument
     - Place
   * - ``guild``
     - Channels of a server
   * - ``dm``
     - Direct messages with the bot
   * - ``private``
     - Direct messages with other users and group DMs. Applies only if :ref:`user installation <permissions-install>` is enabled.

Specify ``False`` in :func:`@interaction.permission.context <permission.context>` for places in which the command should not be available. Omitted arguments are ``True``.

.. code-block:: python

   @interaction.command(description="Show what the bot has saved about you")
   @interaction.permission.context(guild=False, private=False)
   async def my_data(ctx: interaction.ApplicationContext):
       await ctx.send(f"Your ID is {ctx.author.id}. Nothing else is saved.")


   client.add_interaction_command(my_data)

``/my_data`` is available only in DMs with the bot. Common combinations are as follows.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Available in
     - Decorator
   * - Servers only
     - ``guild_only()``, equivalent to ``context(dm=False, private=False)``
   * - DMs with the bot only
     - ``context(guild=False, private=False)``
   * - Servers and DMs with the bot
     - ``context(private=False)``
   * - All places
     - None, or ``context()``

* Server permissions do not exist in DMs, so ``has_permission()`` is usually combined with ``guild_only()``.
* If all three arguments are ``False``, a ``ValueError`` is raised.
* :doc:`Guild commands <guide_guild_commands>` are available only in servers. ``guild_only()`` is allowed, but allowing other places or using ``install()`` raises a ``TypeError``.
* If the decorator is removed from the code, Discord keeps the previous setting. To allow all places again, specify ``context()``.

.. _permissions-install:

Restricting the installation type
---------------------------------

A bot can be installed to a server (guild installation) or to the account of a user (user installation).

.. list-table::
   :header-rows: 1
   :widths: 16 34 50

   * - Argument
     - Installed by
     - Commands available to
   * - ``guild``
     - A user with the permission to manage the server
     - All members of the server, in the server and in DMs with the bot
   * - ``user``
     - Any user
     - Only the user, in all servers and DMs of the user

By default, applications support only guild installation. Enable **User Install** on the **Installation** page of the `Developer Portal <https://discord.com/developers/applications>`__,
and specify the installation types for each command with :func:`@interaction.permission.install <permission.install>`.

.. photo:: permissions-user-install

   **User Install** on the **Installation** page

.. code-block:: python

   @interaction.command(description="Convert a temperature to Fahrenheit")
   @interaction.permission.install(guild=False)
   @interaction.permission.context()
   async def fahrenheit(ctx: interaction.ApplicationContext, celsius: float):
       await ctx.send(f"{celsius} °C = {celsius * 1.8 + 32:.1f} °F")


   client.add_interaction_command(fahrenheit)

Users who have installed the bot can use ``/fahrenheit`` in all servers and DMs, including DMs with other users.
``install()`` specifies the installation type and ``context()`` the place. The command is displayed only if both conditions are met.

If a command is used in a server that has not installed the bot, the following restrictions apply.

* ``ctx.guild`` is ``None``, and only ``ctx.guild_id`` is available. ``ctx.author`` is a :class:`discord.User` without roles.
* The bot can respond with the methods of the context, but cannot perform other operations in the server, such as deleting messages.
* The response is visible to others only if the user can send messages in the channel.
* Up to five additional messages can be sent after the first response. The remaining number is available as ``ctx.followup_remaining``. See :doc:`guide_responses`.

If ``install()`` is omitted, new commands use the settings of the **Installation** page.
Commands that are already registered keep their previous setting when the page is changed, so specify ``install()`` for them.

Age-restricted commands
-----------------------

Use :func:`@interaction.permission.nsfw <permission.nsfw>` for commands with adult content.
Such commands can only be used by users aged 18 or older, and in servers only in age-restricted channels.
In DMs with the bot, the user must first allow age-restricted commands in the user settings.

Bots in the App Directory of Discord cannot provide age-restricted commands.

Recommended settings
--------------------

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Command
     - Decorators
   * - Server management (bans, deleting messages, settings)
     - ``guild_only()`` and ``has_permission(...)``
   * - General information (help, rules)
     - ``context(private=False)``
   * - Personal tools (conversion, translation, notes)
     - ``install(guild=False)`` and ``context()``
   * - Adult content
     - ``nsfw()``, combined with ``guild_only()`` for servers only

If user installation is enabled, add ``install(user=False)`` to server management commands. They do not work in servers in which the bot is not installed.

The same settings can be specified with the arguments ``default_member_permissions``, ``contexts``, ``integration_types`` and ``nsfw`` of :func:`command`, :func:`user` and :func:`message`.

.. _permissions-in-function:

Checking conditions in the function
-----------------------------------

The following conditions are not checked by Discord and must be checked in the code.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Condition
     - Code
   * - The bot has the permission in the channel
     - ``ctx.app_permissions.manage_messages``
   * - The user has the permission in the channel
     - ``ctx.permissions.manage_messages``
   * - The user has a role
     - ``ctx.author.get_role(role_id) is not None``
   * - The user is the owner of the bot
     - ``await client.is_owner(ctx.author)``

``has_permission()`` applies only to the user. Check the permissions of the bot before each operation that requires them, as in :doc:`tutorial_permissions`.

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

:meth:`Client.is_owner` requests the owner of the bot from Discord once. If the bot belongs to a team, members with the role Admin or Developer are owners.
A command that is checked in the function is still displayed to all users. For commands that are used only by the owner, registering them in a specific server is recommended. See :doc:`guide_guild_commands`.

Restricting components
----------------------

Discord has no permission settings for components. Every user who can see the message can use its components, even if the command that sent it is restricted.

.. code-block:: python

   @interaction.detect_component(custom_id="close_signup")
   async def close_signup(ctx: interaction.ComponentsContext):
       if not ctx.permissions.manage_events:
           await ctx.send("You need the permission Manage Events.", hidden=True)
           return
       await ctx.update(content="The sign-up is closed.", components=[])


   client.add_detect_component(close_signup)

``ctx.permissions`` contains the permissions of the user who used the component, not of the user of the command.

* To restrict a component to the user of the command, compare ``ctx.author`` with ``ctx.message.interaction_metadata.user``.
* Components of a message sent with ``hidden=True`` cannot be used by other users.
* ``ctx.permissions`` is also available in modal handlers. Checking the permission before opening the modal is recommended.

Applying a condition to the entire bot
--------------------------------------

To apply a condition to all commands and components, override :meth:`Client.can_run` in a subclass of :class:`Client`.
The method is called before each command and component is processed.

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

In the example, blocked users receive the message of the :exc:`CheckFailure`. Without the two listeners, only the default error of Discord is displayed.

* If ``can_run()`` returns ``False`` or raises a :exc:`CheckFailure`, the function is not called, and ``on_interaction_command_error`` (commands) or ``on_component_permission_error`` (components) occurs.
* If another exception is raised, ``on_interaction_command_error`` or ``on_component_error`` occurs.
* The method must return ``True`` to allow the execution. If ``return True`` is omitted, all commands and components are rejected.
* ``ctx`` is the context of the command or component. Components awaited with :meth:`Client.wait_for_component` are also checked.
* Autocomplete and modals are not checked. The command or component that opens a modal has already been checked.
* A rejected command is logged as an error, a rejected component is not. See :doc:`guide_events`.

See also
--------

* :doc:`api_permissions` - Arguments of the decorators
* :doc:`guide_guild_commands` - Commands for specific servers
* :doc:`guide_events` - Listeners and error events
