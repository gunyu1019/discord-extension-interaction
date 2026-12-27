Commands
========

.. currentmodule:: discord.ext.interaction

Commands are defined by decorating a function, and added to the bot with :meth:`Client.add_interaction_command`.
The classes on this page are what the decorators make of the function.

Decorators
----------


.. autofunction:: command
.. autofunction:: user
.. autofunction:: message
.. autofunction:: option

Command classes
---------------

You do not create objects of these classes yourself. Their methods are decorators that add something to a command.

.. autoclass:: Command()
   :members:
   :inherited-members: SlashCommand, ApplicationCommand
   :exclude-members: set_signature_option

.. autoclass:: SubCommand()
   :members:
   :inherited-members: ApplicationSubcommand
   :exclude-members: set_signature_option

.. autoclass:: SubCommandGroup()
   :members:
   :inherited-members: ApplicationSubcommandGroup
   :exclude-members: set_signature_option

.. autoclass:: MemberCommand()
   :members:
   :inherited-members: UserCommand, ApplicationCommand

.. autoclass:: ContextMenuCommand()
   :members:
   :inherited-members: ContextMenu, ApplicationCommand


Options
-------

.. autoclass:: CommandOption
   :members:

.. autoclass:: CommandOptionChoice
   :members:

.. autoclass:: Mentionable()


Commands as Discord stores them
-------------------------------

These classes hold what is registered at Discord. :meth:`Client.fetch_commands` returns them.

.. autoclass:: ApplicationCommand
   :members:
   :exclude-members: to_guild_register_dict

.. autoclass:: SlashCommand

.. autoclass:: UserCommand

.. autoclass:: ContextMenu

.. autoclass:: ActivityCommand

.. autoclass:: ApplicationSubcommand

.. autoclass:: ApplicationSubcommandGroup
