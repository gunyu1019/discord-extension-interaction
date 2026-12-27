Commands
========

.. currentmodule:: discord.ext.interaction

Commands are defined with decorators and registered with :meth:`Client.add_interaction_command`. The decorators return objects of the classes on this page.

Decorators
----------


.. autofunction:: command
.. autofunction:: user
.. autofunction:: message
.. autofunction:: option

Command classes
---------------

Objects of these classes are created by the decorators. The methods are decorators that add further elements to a command.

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


Registered commands
-------------------

These classes represent the commands registered on Discord, which are returned by :meth:`Client.fetch_commands`.

.. autoclass:: ApplicationCommand
   :members:
   :exclude-members: to_guild_register_dict

.. autoclass:: SlashCommand

.. autoclass:: UserCommand

.. autoclass:: ContextMenu

.. autoclass:: ActivityCommand

.. autoclass:: ApplicationSubcommand

.. autoclass:: ApplicationSubcommandGroup
