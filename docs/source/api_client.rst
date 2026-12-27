Client
======

.. currentmodule:: discord.ext.interaction

:class:`Client` represents the bot. It connects to Discord and passes the received commands, components and modals to the registered functions. This page describes the methods that this package adds to :class:`discord.Client`.

.. autoclass:: Client

Commands
--------

Registers the commands defined with :func:`command`, :func:`user` or :func:`message` on the client. For usage, see :doc:`guide_commands`.

.. automethod:: Client.add_interaction_command(command, sync_command=None)
.. automethod:: Client.delete_interaction
.. automethod:: Client.get_interaction
.. automethod:: Client.add_interaction_guild_command
.. automethod:: Client.remove_interaction_guild_command
.. automethod:: Client.add_activity_command

Running commands
----------------

The client executes the commands automatically. Override these methods in a subclass to apply a condition to all commands or to change the execution.

.. automethod:: Client.can_run
.. automethod:: Client.is_owner
.. automethod:: Client.on_interaction_command
.. automethod:: Client.process_interaction

Components
----------

Components are received either with a registered handler or by waiting for them inside a function.

.. automethod:: Client.add_detect_component(detect_component)
.. automethod:: Client.remove_detect_component
.. automethod:: Client.get_detect_component
.. automethod:: Client.wait_for_component
.. automethod:: Client.wait_for_global_component
.. automethod:: Client.process_components

Modals
------

Modals are received in the same ways as components.

.. automethod:: Client.add_detect_modal(detect_modal)
.. automethod:: Client.remove_detect_modal
.. automethod:: Client.get_detect_modal
.. automethod:: Client.wait_for_modal

Cogs
----

A cog is a class that groups related commands, handlers and listeners.

.. automethod:: Client.add_interaction_cog
.. automethod:: Client.remove_interaction_cog
.. autoproperty:: Client.cog

Extensions
----------

An extension is a file that registers its commands and cogs on the client. It can be reloaded while the bot is running.

.. automethod:: Client.load_extension
.. automethod:: Client.load_extensions
.. automethod:: Client.unload_extension
.. automethod:: Client.reload_extension

Events and startup
------------------

.. automethod:: Client.listener
.. automethod:: Client.add_listener
.. automethod:: Client.remove_listener
.. automethod:: Client.multiple_setup_hook
.. automethod:: Client.add_setup_hook
.. automethod:: Client.remove_setup_hook
.. automethod:: Client.setup_hook

Synchronization
---------------

The synchronization applies the commands of the client to the commands registered on Discord. For details, see :doc:`guide_synchronization`.

.. automethod:: Client.set_sync_command
.. automethod:: Client.get_sync_command
.. automethod:: Client.remove_sync_command
.. automethod:: Client.plan_sync_commands
.. automethod:: Client.apply_sync_commands

Commands registered on Discord
------------------------------

The following methods directly read and change the commands registered on Discord. They are not required if the commands are synchronized.

.. automethod:: Client.fetch_commands
.. automethod:: Client.fetch_guild_commands
.. automethod:: Client.fetch_command
.. automethod:: Client.register_command
.. automethod:: Client.edit_command
.. automethod:: Client.delete_command
.. automethod:: Client.overwrite_commands

AutoShardedClient
-----------------

.. autoclass:: AutoShardedClient

Version
-------

.. py:data:: version_info
   :type: VersionInfo

   The version of the installed package. The same value is available as a string as ``interaction.__version__``.

.. autoclass:: VersionInfo()
   :members: to_string
