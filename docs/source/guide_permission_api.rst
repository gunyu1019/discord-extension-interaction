Command permissions API
=======================

.. currentmodule:: discord.ext.interaction

Changes the command permissions of a server, which administrators otherwise configure under **Integrations** in the server settings.
The API is intended for web dashboards in which administrators log in with their Discord account.

.. note::

   This API has not been tested on the live Discord service.

Comparison with has_permission()
--------------------------------

For most bots, ``has_permission()`` is sufficient, as administrators can change the remaining settings in Discord.

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * -
     - ``has_permission()``
     - Command permissions API
   * - Setting
     - Permissions required to use the command
     - Roles, members and channels for which the command is allowed or denied
   * - Scope
     - All servers
     - A specific server
   * - Changed by
     - The code of the bot
     - Requests on behalf of a user who manages the server

For details on ``has_permission()``, see :doc:`guide_permissions`.

Prerequisites
-------------

* **Access token of a user** - Requires the scope ``applications.commands.permissions.update``. The token of the bot cannot be used.
* **Permissions of the user** - Requires Manage Server and Manage Roles in the server. The user must also be able to use the command and to manage the affected roles, members and channels.
* **IDs** - Of the application, the server and the command. See :ref:`permission-api-ids`.

A dashboard receives the token with the `authorization code grant <https://docs.discord.com/developers/topics/oauth2#authorization-code-grant>`__ when an administrator logs in.
For testing, a token of the owner of the application can be issued with the `client credentials grant <https://docs.discord.com/developers/topics/oauth2#client-credentials-grant>`__. This is not available for applications that belong to a team.
Access tokens are confidential, like the token of the bot, and expire after some time.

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
The example therefore fetches the existing entries first, replaces the entry of the role, and sends all entries together.
Specify the token as issued by Discord, without the prefix ``Bearer``.

Permission entries
------------------

A :class:`CommandPermission` consists of an ID, a type, and a boolean that allows (``True``) or denies (``False``) the command.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Target
     - Entry
   * - Role
     - ``CommandPermission(role_id, CommandPermissionType.ROLE, True)``
   * - Member
     - ``CommandPermission(user_id, CommandPermissionType.USER, True)``
   * - Channel
     - ``CommandPermission(channel_id, CommandPermissionType.CHANNEL, True)``
   * - All members
     - ``CommandPermission.everyone(guild_id, False)``
   * - All channels
     - ``CommandPermission.all_channels(guild_id, False)``

The following function takes the ``api`` of the first example and allows a command only for one role in one channel.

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

* A command can have up to 100 entries. Only one entry is allowed for each role, member and channel.
* An empty list removes all entries of the command.
* Administrators of the server can use all commands regardless of the entries.

Fetching the current settings
-----------------------------

.. code-block:: python

   async def show_settings(api, guild_id: int):
       found = await api.fetch_guild_command_permissions(client.application_id, guild_id)
       for command in found:
           for entry in command.permissions:
               print(command.id, entry.type.name, entry.id, entry.permission)

:meth:`~CommandPermissionsAPI.fetch_guild_command_permissions` returns an object for each command that has entries.
An object whose ``id`` is the ID of the application contains the default for all commands without separate entries.

.. _permission-api-ids:

Getting the IDs
---------------

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - ID
     - Source
   * - Application
     - ``client.application_id`` after the login, or the **General Information** page of the Developer Portal
   * - Command
     - ``(await client.fetch_commands())[0]["slowmode"].id`` for the slash command ``/slowmode``. For guild commands, use ``fetch_guild_commands(guild_id)``
   * - Server, role, member, channel
     - The attribute ``id`` of the objects of discord.py, such as ``ctx.guild.id``. The objects can also be passed directly

Errors
------

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Exception
     - Cause
   * - ``ValueError``
     - The token begins with ``Bot`` or ``Bearer``, the number of entries is exceeded, or the same target is specified twice
   * - :exc:`discord.Forbidden`
     - The user does not have the permission to change the settings
   * - :exc:`discord.NotFound`
     - The command does not exist or has no entries
   * - :exc:`discord.HTTPException`
     - Other errors, such as an expired token (``status`` 401). Base class of the two exceptions above

If the rate limit is exceeded, the methods wait for the time specified by Discord and retry, with up to 5 requests in total.
As this can take a while, use :func:`asyncio.wait_for` to limit the time in web applications.

See also
--------

* :doc:`api_permissions` - Reference of the classes and methods
* :doc:`guide_permissions` - Permission settings in the code
* :doc:`guide_synchronization` - Fetching and managing registered commands
