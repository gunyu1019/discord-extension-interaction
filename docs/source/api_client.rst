Client
======

.. currentmodule:: discord.ext.interaction

A client is the bot itself.
It connects to Discord, receives commands, components and modals, and passes them to your functions.
The methods below are those that this package adds to :class:`discord.Client`, grouped by what they are for.

.. autoclass:: Client

Commands
--------

Adds the commands that you defined with :func:`command`, :func:`user` or :func:`message` to the client.
:doc:`guide_commands` shows how they are used.

.. automethod:: Client.add_interaction_command(command, sync_command=None)
.. automethod:: Client.delete_interaction
.. automethod:: Client.get_interaction
.. automethod:: Client.add_interaction_guild_command
.. automethod:: Client.remove_interaction_guild_command
.. automethod:: Client.add_activity_command

Running commands
----------------

The client runs commands on its own.
Override these methods in a subclass to set a condition for every command, or to change how commands are run.

.. automethod:: Client.can_run
.. automethod:: Client.is_owner
.. automethod:: Client.on_interaction_command
.. automethod:: Client.process_interaction

Components
----------

There are two ways to receive a button or select menu: a function that is registered once and always answers,
or waiting for it in the middle of another function.

.. automethod:: Client.add_detect_component(detect_component)
.. automethod:: Client.remove_detect_component
.. automethod:: Client.get_detect_component
.. automethod:: Client.wait_for_component
.. automethod:: Client.wait_for_global_component
.. automethod:: Client.process_components

Modals
------

Modals are received in the same two ways as components.

.. automethod:: Client.add_detect_modal(detect_modal)
.. automethod:: Client.remove_detect_modal
.. automethod:: Client.get_detect_modal
.. automethod:: Client.wait_for_modal

Cogs
----

A cog is a class that keeps related commands, components and listeners together.

.. automethod:: Client.add_interaction_cog
.. automethod:: Client.remove_interaction_cog
.. autoproperty:: Client.cog

Extensions
----------

An extension is a file that adds its commands and cogs to the client.
It can be loaded again while the bot is running.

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

Synchronization makes the commands at Discord match those of the client.
:doc:`guide_synchronization` explains when it happens and how to limit it.

.. automethod:: Client.set_sync_command
.. automethod:: Client.get_sync_command
.. automethod:: Client.remove_sync_command
.. automethod:: Client.plan_sync_commands
.. automethod:: Client.apply_sync_commands

Commands at Discord
-------------------

These methods read and change the commands registered at Discord directly.
You do not need them if the commands are synchronized.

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

   The version of the package that is installed. ``interaction.__version__`` is the same as text.

.. autoclass:: VersionInfo()
   :members: to_string
