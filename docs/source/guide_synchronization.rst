Command synchronization
=======================

.. currentmodule:: discord.ext.interaction

This guide shows when the client changes your commands at Discord, how to look at the changes first, and how to forbid some of them.

Discord keeps its own list of the commands of your bot, and users see this list. *Synchronization* makes it match your code.

What is changed
---------------

The client recognizes a command by its name and its kind. It compares the two lists and does one of four things with each command.

.. list-table::
   :header-rows: 1
   :widths: 24 24 18 34

   * - In the code
     - At Discord
     - Operation
     - What happens
   * - Yes
     - No
     - ``create``
     - The command is registered.
   * - Yes
     - Yes, but different
     - ``edit``
     - The command is edited.
   * - No
     - Yes
     - ``delete``
     - The command is deleted, with the permissions that administrators have set for it.
   * - Yes
     - Yes, the same
     - ``unchanged``
     - Nothing is sent.

Description, options, translations and permissions are compared. The code inside of the function is not, so changing it only needs a restart.

.. note::

   If you remove ``guild_only()``, ``context()`` or ``install()`` from a command, Discord keeps the old restriction.
   Write what you want instead. ``@interaction.permission.context()`` allows all places again.

When it happens
---------------

* Once, when the bot is ready for the first time. A listener for ``on_ready`` does not wait for it. It is not repeated after a reconnect, nor for each shard of an :class:`AutoShardedClient`.
* When you add or remove commands while the bot is running, for example by loading an :doc:`extension <guide_extensions>`. Only these commands are synchronized then, right away.
* When you call :meth:`Client.apply_sync_commands`. A bot that only receives interactions :doc:`over a web server <guide_http>` has to do that, because it is never ready.

Choosing a setting
------------------

.. list-table::
   :header-rows: 1
   :widths: 46 30 24

   * - Setting
     - New and changed commands
     - Commands that are not in the code
   * - None
     - Not sent
     - Kept
   * - ``sync_command=True`` for a command
     - Only this command is sent
     - Kept
   * - ``interaction.Client(global_sync_command=True)``
     - Sent
     - **Deleted**
   * - The same with ``client.set_sync_command(interaction.SyncCommand(delete=False))``
     - Sent
     - Kept

Without a setting, the bot still runs the commands that Discord already has. New commands do not appear, and users do not see changes of a description or an option.
All of this is about global commands. Guild commands need no setting, see :doc:`guide_guild_commands`.

``global_sync_command=True`` deletes every global command that is not in the code, whoever has registered it.
That includes the commands of an extension that you forgot to load, and those of another program that uses the same token.
It never deletes guild commands and the entry point command of an :doc:`Activity <guide_activity>`.

Setting it for a single command
-------------------------------

.. code-block:: python

   @interaction.command(description="Try the new search", sync_command=False)
   async def search(ctx: interaction.ApplicationContext, text: str):
       await ctx.send(f"Nothing found for {text}.")


   client.add_interaction_command(search)

With ``global_sync_command=True``, all commands except ``/search`` are registered and edited. If Discord already has ``/search``, it stays as it is.

The first of these that is set decides.

1. The policy of :meth:`Client.set_sync_command`, for all commands at the start
2. ``client.add_interaction_command(search, sync_command=...)``
3. ``sync_command=...`` in the decorator, which is also the way for commands in a cog
4. ``global_sync_command``

Forbidding deletion
-------------------

A :class:`SyncCommand` is a policy. It says which operations are allowed.

.. code-block:: python

   client.set_sync_command(interaction.SyncCommand(delete=False))

Put this line above ``client.run()`` and keep ``global_sync_command=True``, which is still needed for commands that are added while the bot is running.
The arguments ``create``, ``edit`` and ``delete`` are ``True`` if you leave them out, so ``SyncCommand(edit=False, delete=False)`` only registers new commands.

* The policy applies at the start, to later changes, and to ``apply_sync_commands()``.
* It is for the global commands. ``scope=`` with the ID of a server sets one for the commands of that server.
* A command that is not deleted stays in the list of the users, but the bot does not answer to it. Delete it when you are sure that you do not need it.

Looking at the changes first
----------------------------

:meth:`Client.plan_sync_commands` compares the lists without changing anything.
A function with :meth:`@client.multiple_setup_hook() <Client.multiple_setup_hook>` runs before the bot goes online, so it is a good place for that.

.. code-block:: python

   import sys


   @client.multiple_setup_hook()
   async def preview():
       if "--preview" not in sys.argv:
           return
       plan = await client.plan_sync_commands()
       for item in plan.items:
           print(item.operation.value, item.key.name, item.error or "")
       await client.close()

``python bot.py --preview`` prints the plan and ends. Without ``--preview``, the bot starts as usual.

.. code-block:: text

   delete vote
   edit rules
   create poll
   unchanged quiz

* Add all commands and load all extensions before this function runs. Those that are missing at this point are shown as ``delete``.
* The plan contains everything that is different, also what your policy forbids.
* ``scope=`` with the ID of a server compares the commands of that server instead of the global ones.
* ``item.error`` is the reason if a command can not be registered, for example because its name is too long.

Applying the changes yourself
-----------------------------

:meth:`Client.apply_sync_commands` synchronizes all commands now and returns a :class:`SyncResult`.

.. code-block:: python

   import sys


   @client.multiple_setup_hook()
   async def synchronize():
       if "--sync" not in sys.argv:
           return
       result = await client.apply_sync_commands()
       for entry in result.items:
           print(entry.status.value, entry.item.operation.value, entry.item.key.name)
       await client.close()

.. list-table::
   :header-rows: 1
   :widths: 24 76

   * - ``entry.status``
     - Meaning
   * - ``applied``
     - The operation was carried out.
   * - ``unchanged``
     - There was nothing to do.
   * - ``skipped``
     - The policy forbids the operation.
   * - ``failed``
     - It did not work. ``entry.error`` is the reason, and ``result.failures`` is a list of these entries.

``sync_command`` has no effect here. ``apply_sync_commands(policy=interaction.SyncCommand(delete=False))`` sets a policy for this call only.

For a bot that people already use, both functions together make a safe routine.

1. Leave out ``global_sync_command=True``, so that starting the bot does not change the global commands.
2. Run ``python bot.py --preview`` and read the lines with ``delete`` and ``edit``.
3. Run ``python bot.py --sync``.
4. Restart the bot right after that, because the old version does not know the new commands.

Renaming a command
------------------

For Discord, a command with another name is another command. The plan shows a ``delete`` for the old name and a ``create`` for the new one.

The permissions that administrators have set for the old command under **Integrations** in the server settings are lost, and they have to set them again.
They stay if you only change the description or the options.

When something fails
--------------------

A command that can not be sent is skipped, and the client goes on with the others. The reason is logged, and there is an event for it.

.. code-block:: python

   @client.listener()
   async def on_command_sync_error(command, error: Exception):
       print(f"/{command.name} was not synchronized: {error}")

* A :exc:`CommandLimitError` means that the client found the problem before sending. Examples are a missing description, a capital letter in the name of a slash command, and too many commands.
* A :exc:`discord.HTTPException` means that Discord refused the request. If the list of commands could not be read, nothing is changed, and the event comes once for each command of the code.
* The client does not try again until the next start. ``apply_sync_commands()`` tries it at once.
* If an ``edit`` fails, Discord keeps the old version of the command.

Trying out changes safely
-------------------------

* Create a second application in the Developer Portal for development, and use its token on your computer. Synchronization only changes the commands of the application that the token belongs to.
* Or register new commands only in a test server, as :doc:`guide_guild_commands` shows.

Managing commands by hand
-------------------------

These methods of the client change the list at Discord directly. You do not need them if your commands are synchronized.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Method
     - Returns
   * - :meth:`fetch_commands() <Client.fetch_commands>`
     - All global commands: a list of four dictionaries for slash commands, user commands, message commands and the entry point. The keys are the names.
   * - :meth:`fetch_guild_commands(guild) <Client.fetch_guild_commands>`
     - The same for the commands of a server
   * - :meth:`fetch_command(command_id) <Client.fetch_command>`
     - One command
   * - :meth:`register_command(command) <Client.register_command>`
     - The data of the new command, a dictionary
   * - :meth:`edit_command(command) <Client.edit_command>`
     - The data of the edited command, a dictionary
   * - :meth:`delete_command(command) <Client.delete_command>`
     - Nothing
   * - :meth:`overwrite_commands(commands) <Client.overwrite_commands>`
     - All commands after the change, as ``fetch_commands()``. Commands that are not in the argument are deleted.

This example lists the slash commands at the start and deletes an old one.

.. code-block:: python

   @client.multiple_setup_hook()
   async def delete_old_command():
       slash, user, message, entry_point = await client.fetch_commands()
       for name, command in slash.items():
           print(name, command.id)
       if "vote" in slash:
           await client.delete_command(slash["vote"])

* ``scope=`` with the ID of a server is for the commands of that server. All methods have it except ``fetch_commands()`` and ``fetch_guild_commands()``.
* They ignore policies, and they raise an exception if something fails.
* The client only runs commands that you add with ``add_interaction_command()``. Registering one by hand is not enough.
* ``global_sync_command=True`` deletes commands that you registered by hand, if they are not in the code.

Limits
------

* An application can have 100 slash commands, 15 user commands, 15 message commands and 1 entry point command that are global. Each server can have the same numbers of its own, except for the entry point.
* Discord allows 200 new commands per server and day. Restarting the bot often does not use them up, because unchanged commands are not registered again.

See also
--------

* :doc:`guide_guild_commands`: commands that only exist in certain servers
* :doc:`guide_extensions`: loading commands while the bot is running, and startup tasks
* :doc:`api_sync`: all attributes of plans and results
