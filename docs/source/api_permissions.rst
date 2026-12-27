Permissions
===========

.. currentmodule:: discord.ext.interaction

Command permissions can be specified in two ways. The decorators specify the default for all guilds in the code. :class:`CommandPermissionsAPI` changes the settings of a specific guild.

Decorators
----------


.. py:module:: discord.ext.interaction.permission

The decorators are provided by the module ``interaction.permission``. Commands are hidden by Discord from users who do not meet the conditions. The package does not check the permissions when a command is executed.

.. code-block:: python

   @interaction.command(description="Delete messages")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_messages=True)
   async def purge(ctx: interaction.ApplicationContext):
       ...

The decorators can be placed above or below :func:`~discord.ext.interaction.command`, :func:`~discord.ext.interaction.user` and :func:`~discord.ext.interaction.message`, and can be used in cogs. They are only available for top-level commands, and each setting can be specified only once.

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
