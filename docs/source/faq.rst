Frequently asked questions
==========================

.. currentmodule:: discord.ext.interaction

Lists common problems by the message or symptom, with their causes and solutions.

``'Client' object has no attribute 'add_interaction_command'``
--------------------------------------------------------------

A version of the package below 1.0 is installed. This documentation applies to version 1.0 and higher.

Install the latest version with ``python -m pip install -U discord-extension-interaction``.
For bots that were written for an older version, see the `migration guide <https://github.com/gunyu1019/discord-extension-interaction/blob/main/MIGRATION.md>`__.

A command is not displayed in the list
--------------------------------------

In the following cases, the command is not displayed although the bot is running, and no error is printed in the terminal.

* ``global_sync_command=True`` is not set, so new global commands are not sent to Discord. See :doc:`guide_synchronization`.
* The ``GuildScope()`` of the command has no servers. See :doc:`guide_guild_commands`.
* The command is restricted by permission, place or age. See :doc:`guide_permissions`.

.. _faq-old-command:

A command is displayed twice or remains after its deletion
----------------------------------------------------------

Commands remain registered on Discord until they are deleted, even if the bot is offline.
``global_sync_command=True`` deletes only global commands, so guild commands that were registered earlier are kept.

* If a command is registered both as a global command and as a guild command, it is displayed twice.
* If a command that is not defined in the code is used, Discord displays "The application did not respond", and no error is printed in the terminal.

Add the following line before ``client.run()`` with the :doc:`ID of the server <guide_guild_commands>`. When the bot starts, guild commands of this server that are not defined in the code are deleted.

.. code-block:: python

   client.set_sync_command(interaction.SyncCommand(), scope=123456789012345678)

Commands of another program are deleted, ``Interaction has already been acknowledged``
--------------------------------------------------------------------------------------

Multiple programs use the same token, or the same bot is running more than once, for example in a different terminal window.

* With ``global_sync_command=True``, each program deletes the global commands that are not defined in its own code.
* Commands are sent to all programs. If more than one responds, ``Interaction has already been acknowledged`` is raised. A program that still runs previous code responds as well, so changes appear not to be applied.

Run each bot only once, and create a separate application for each program.
If the programs must share a token, add the following line to all of them to prevent deletions. See :doc:`guide_synchronization`.

.. code-block:: python

   client.set_sync_command(interaction.SyncCommand(delete=False))

Commands are not executed after ``on_interaction_command`` is defined
---------------------------------------------------------------------

If ``on_interaction_command`` is defined with ``@client.event``, it replaces the execution of commands. Discord displays "The application did not respond", and no error is printed in the terminal.
Use ``@client.listener()`` instead. See :doc:`guide_events`.

``Unknown interaction`` although ``ctx.defer()`` is called
----------------------------------------------------------

``NotFound: 404 Not Found (error code: 10062): Unknown interaction`` is raised if the first response is sent after more than 3 seconds.
If ``ctx.defer()`` is called in the first line of the function, another function blocks the entire bot, such as ``time.sleep()`` in another command. See :doc:`tutorial_responses`.

Changing the visibility of a response
-------------------------------------

The visibility of a message cannot be changed by editing it.
To display the content of a hidden response to everyone, send a new message with ``ctx.send()`` without ``hidden=True``.

Reporting an issue
------------------

Search the `issues on GitHub <https://github.com/gunyu1019/discord-extension-interaction/issues>`__ and create a new issue if the problem has not been reported. Include the following information.

* The steps to reproduce the problem, the expected result and the actual result
* The complete error in the terminal, from ``Traceback`` to the last line
* A minimal code example that reproduces the problem, **without the token**
* The version of the package and the output of ``python -m discord -v``
