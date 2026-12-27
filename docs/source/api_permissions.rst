Permissions
===========

.. currentmodule:: discord.ext.interaction

There are two ways to decide who can use a command.
The decorators declare it in the code, for all guilds.
:class:`CommandPermissionsAPI` changes the settings of a single guild.

Decorators
----------


.. py:module:: discord.ext.interaction.permission

The decorators are in the module ``interaction.permission``.
Discord hides the command from everyone else; the package does not check the permissions when the command runs.

.. code-block:: python

   @interaction.command(description="Delete messages")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_messages=True)
   async def purge(ctx: interaction.ApplicationContext):
       ...

They can be written above or below :func:`~discord.ext.interaction.command`, :func:`~discord.ext.interaction.user` and :func:`~discord.ext.interaction.message`, also in a cog.
They only work on top-level commands, and each setting can only be given once.

.. autofunction:: has_permission
.. autofunction:: guild_only
.. autofunction:: context
.. autofunction:: install
.. autofunction:: nsfw

Permissions of a guild
----------------------


.. currentmodule:: discord.ext.interaction

.. autoclass:: CommandPermissionsAPI
   :members:

.. autoclass:: CommandPermission
   :members:

.. autoclass:: GuildCommandPermissions()
