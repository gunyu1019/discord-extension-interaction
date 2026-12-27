Command permissions API
=======================

.. currentmodule:: discord.ext.interaction

With this API, your code changes what administrators otherwise set by hand in the server settings under **Integrations**: who can use a command in their server, and in which channels.
It is meant for a web dashboard where the administrators of a server log in with Discord.

.. note::

   This API has not been tried on the real Discord yet.

Do you need it?
---------------

For most bots, ``has_permission()`` is enough, because administrators can change the rest in Discord.

``has_permission()`` names the permissions that a member needs. It is part of the code and applies to all servers, see the guide :doc:`guide_permissions`.
This API allows or forbids a command for certain roles, members and channels of one server. It can do that at any time, but only in the name of someone who manages the server.

What you need
-------------

* **An access token of a user** with the scope ``applications.commands.permissions.update``. The token of the bot does not work.
* **The rights of this user.** They need the permissions Manage Server and Manage Roles in the server. They also have to be able to use the command, and to manage the roles, members and channels in question.
* **The IDs** of the application, the server and the command, see :ref:`below <permission-api-ids>`.

A dashboard gets the token when an administrator logs in, through Discord's `authorization code grant <https://docs.discord.com/developers/topics/oauth2#authorization-code-grant>`__.
To try the API on your own server, the `client credentials grant <https://docs.discord.com/developers/topics/oauth2#client-credentials-grant>`__ gives you a token of your own account, unless the application belongs to a team.
Keep these tokens as secret as the token of the bot. They expire after some time.

Allowing a command for a role
-----------------------------

.. code-block:: python

   import aiohttp


   async def allow_role(token: str, guild_id: int, command_id: int, role_id: int):
       new = interaction.CommandPermission(
           role_id, interaction.CommandPermissionType.ROLE, True
       )
       command = (client.application_id, guild_id, command_id)
       async with aiohttp.ClientSession() as session:
           api = interaction.CommandPermissionsAPI(session, token)
           try:
               current = await api.fetch_command_permissions(*command)
               entries = [x for x in current.permissions if x.id != role_id]
           except discord.NotFound:
               entries = []  # Nothing has been set for this command yet.
           await api.edit_command_permissions(*command, [*entries, new])

:meth:`~CommandPermissionsAPI.edit_command_permissions` replaces all entries of the command.
That is why the function reads the entries first, takes out an old one for the same role, and sends the others again together with the new one.
Pass the token as Discord gives it to you, without ``Bearer`` in front.

Roles, members and channels
---------------------------

An entry is a :class:`CommandPermission` with an ID, a type, and ``True`` to allow the command or ``False`` to forbid it.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - For
     - Entry
   * - A role
     - ``CommandPermission(role_id, CommandPermissionType.ROLE, True)``
   * - A member
     - ``CommandPermission(user_id, CommandPermissionType.USER, True)``
   * - A channel
     - ``CommandPermission(channel_id, CommandPermissionType.CHANNEL, True)``
   * - Everyone
     - ``CommandPermission.everyone(guild_id, False)``
   * - All channels
     - ``CommandPermission.all_channels(guild_id, False)``

This function gets the ``api`` of the first example, and allows a command only for one role and only in one channel:

.. code-block:: python

   async def limit_to(api, guild_id: int, command_id: int, role_id: int, channel_id: int):
       entry, kind = interaction.CommandPermission, interaction.CommandPermissionType
       await api.edit_command_permissions(
           client.application_id,
           guild_id,
           command_id,
           [
               entry.everyone(guild_id, False),
               entry(role_id, kind.ROLE, True),
               entry.all_channels(guild_id, False),
               entry(channel_id, kind.CHANNEL, True),
           ],
       )

* A command can have up to 100 entries, and only one for each role, member or channel.
* An empty list removes all entries of the command.
* Administrators can still use every command.

Showing the current settings
----------------------------

.. code-block:: python

   async def show_settings(api, guild_id: int):
       found = await api.fetch_guild_command_permissions(client.application_id, guild_id)
       for command in found:
           for entry in command.permissions:
               print(command.id, entry.type.name, entry.id, entry.permission)

:meth:`~CommandPermissionsAPI.fetch_guild_command_permissions` returns one object for each command that has entries.
If the ``id`` of an object is that of the application, its entries apply to all commands without entries of their own.

.. _permission-api-ids:

Where to find the IDs
---------------------

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - ID
     - Where
   * - Application
     - ``client.application_id`` once the bot is logged in, or the page **General Information** of the Developer Portal
   * - Command
     - ``(await client.fetch_commands())[0]["slowmode"].id`` for the slash command ``/slowmode``. Use ``fetch_guild_commands(guild_id)`` for the commands of a single server.
   * - Server, role, member, channel
     - The attribute ``id`` of the objects of discord.py, such as ``ctx.guild.id``. You can also pass the objects themselves.

Errors
------

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Exception
     - Reason
   * - ``ValueError``
     - The token begins with ``Bot`` or ``Bearer``, or there are too many entries or two for the same target.
   * - :exc:`discord.Forbidden`
     - The user may not change these settings.
   * - :exc:`discord.NotFound`
     - The command does not exist, or nothing has been set for it.
   * - :exc:`discord.HTTPException`
     - Everything else that Discord refuses, such as an expired token with the ``status`` 401. The two exceptions above belong to it too.

If there are too many requests, the methods wait as long as Discord asks for and try again, with five requests at most.
This can take a while. Use :func:`asyncio.wait_for` if your website has to answer in time.

See also
--------

* :doc:`api_permissions`: all methods and attributes in the API reference
* :doc:`guide_permissions`: the guide on the settings in the code of the bot
* :doc:`guide_synchronization`: fetching and managing registered commands
