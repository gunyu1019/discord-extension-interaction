Command synchronization
=======================

.. currentmodule:: discord.ext.interaction

*Synchronization* applies the commands defined in the code to the commands registered on Discord.
This guide describes when commands are synchronized, how to preview the changes, and how to restrict them.

Operations
----------

Commands are identified by their name and type. The client compares the code with Discord and performs one of the following operations for each command.

.. list-table::
   :header-rows: 1
   :widths: 24 24 18 34

   * - Code
     - Discord
     - Operation
     - Result
   * - Defined
     - Not registered
     - ``create``
     - The command is registered
   * - Defined
     - Registered, different
     - ``edit``
     - The command is edited
   * - Not defined
     - Registered
     - ``delete``
     - The command and the permissions configured by administrators are deleted
   * - Defined
     - Registered, identical
     - ``unchanged``
     - No request is sent

The description, options, translations and permissions are compared. The body of the function is not compared, so after changing it only a restart is required.

.. note::

   If ``guild_only()``, ``context()`` or ``install()`` is removed from a command, Discord keeps the previous restriction.
   Specify the new setting explicitly. ``@interaction.permission.context()`` allows all places.

Timing
------

* When the bot is ready for the first time. Listeners for ``on_ready`` do not wait for the synchronization. It is not repeated after a reconnect or for each shard of an :class:`AutoShardedClient`.
* When commands are added or removed while the bot is running, such as by loading an :doc:`extension <guide_extensions>`. Only these commands are synchronized.
* When :meth:`Client.apply_sync_commands` is called. This is required for bots that receive interactions only :doc:`over HTTP <guide_http>`, as they do not become ready.

Configuring the synchronization
-------------------------------

.. list-table::
   :header-rows: 1
   :widths: 46 30 24

   * - Setting
     - New and changed commands
     - Commands not defined in the code
   * - None
     - Not sent
     - Kept
   * - ``sync_command=True`` for a command
     - Only this command is sent
     - Kept
   * - ``interaction.Client(global_sync_command=True)``
     - Sent
     - **Deleted**
   * - ``global_sync_command=True`` and ``client.set_sync_command(interaction.SyncCommand(delete=False))``
     - Sent
     - Kept

Without a setting, commands that are already registered are executed, but new commands and changes are not displayed.
The settings apply only to global commands. Guild commands do not require a setting. See :doc:`guide_guild_commands`.

.. warning::

   ``global_sync_command=True`` deletes all global commands that are not defined in the code, including the commands of extensions that are not loaded and of other programs that use the same token.
   Guild commands and the entry point command of an :doc:`Activity <guide_activity>` are not deleted.

Configuring a single command
````````````````````````````

.. code-block:: python

   @interaction.command(description="Try the new search", sync_command=False)
   async def search(ctx: interaction.ApplicationContext, text: str):
       await ctx.send(f"Nothing found for {text}.")


   client.add_interaction_command(search)

With ``global_sync_command=True``, all commands except ``/search`` are registered and edited. If ``/search`` is already registered on Discord, it is not changed.

If multiple settings are specified, the first one in the following order applies.

1. The policy of :meth:`Client.set_sync_command`, for all commands when the bot starts
2. ``client.add_interaction_command(search, sync_command=...)``
3. ``sync_command=...`` in the decorator, including commands in a cog
4. ``global_sync_command``

Preventing deletions
````````````````````

A :class:`SyncCommand` is a *policy* that specifies the allowed operations.

.. code-block:: python

   client.set_sync_command(interaction.SyncCommand(delete=False))

Call the method before ``client.run()`` and keep ``global_sync_command=True``, which is required for commands that are added while the bot is running.
``create``, ``edit`` and ``delete`` default to ``True``. For example, ``SyncCommand(edit=False, delete=False)`` only registers new commands.

* The policy applies when the bot starts, to later changes, and to ``apply_sync_commands()``.
* The policy applies to global commands. To specify a policy for the commands of a server, pass its ID as ``scope=``.
* Commands that are not deleted remain in the command list, but the bot does not respond to them. Delete them when they are no longer required.

Previewing changes
------------------

:meth:`Client.plan_sync_commands` compares the commands without changing them.
Call it in a function registered with :meth:`@client.multiple_setup_hook() <Client.multiple_setup_hook>`, which is executed before the bot connects.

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

``python bot.py --preview`` prints the changes and exits. Without ``--preview``, the bot starts normally.

.. code-block:: text

   delete vote
   edit rules
   create poll
   unchanged quiz

* Register all commands and load all extensions before the function is executed. Commands that are not registered at this point are displayed as ``delete``.
* The result contains all differences, including operations that are not allowed by the policy.
* To compare the commands of a server instead of the global commands, pass its ID as ``scope=``.
* If a command cannot be registered, for example because its name is too long, the cause is available as ``item.error``.

Synchronizing manually
----------------------

:meth:`Client.apply_sync_commands` synchronizes all commands immediately and returns a :class:`SyncResult`.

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
     - Description
   * - ``applied``
     - The operation was completed
   * - ``unchanged``
     - No change was required
   * - ``skipped``
     - The operation is not allowed by the policy
   * - ``failed``
     - The operation failed. The cause is available as ``entry.error``, and all failed entries as ``result.failures``

The ``sync_command`` settings are not applied. To specify a policy for a single call, use ``apply_sync_commands(policy=interaction.SyncCommand(delete=False))``.

For bots in production, the following procedure is recommended.

1. Remove ``global_sync_command=True``, so that global commands are not changed when the bot starts.
2. Run ``python bot.py --preview`` and check the lines with ``delete`` and ``edit``.
3. Run ``python bot.py --sync``.
4. Restart the bot immediately, as the running version does not support the new commands.

Renaming commands
-----------------

Discord treats a renamed command as a different command. The preview displays ``delete`` for the previous name and ``create`` for the new name.

The permissions configured under **Integrations** in the server settings are deleted with the previous command and must be configured again.
They are kept if only the description or the options are changed.

Handling failures
-----------------

Commands that cannot be synchronized are skipped, and the remaining commands are processed. The cause is logged and dispatched as an event.

.. code-block:: python

   @client.listener()
   async def on_command_sync_error(command, error: Exception):
       print(f"/{command.name} was not synchronized: {error}")

* :exc:`CommandLimitError` - The command was rejected by the client before sending, for example because of a missing description, an uppercase letter in the name of a slash command, or too many commands.
* :exc:`discord.HTTPException` - The request was rejected by Discord. If the registered commands could not be fetched, nothing is changed, and the event occurs for each command in the code.

Failed operations are not retried until the next start. To retry immediately, call ``apply_sync_commands()``.
If an ``edit`` fails, the previous version of the command remains on Discord.

Testing changes
---------------

* Create a separate application for development in the Developer Portal and use its token. Only the commands of the application to which the token belongs are synchronized.
* Alternatively, register new commands only in a test server. See :doc:`guide_guild_commands`.

Managing commands directly
--------------------------

The following methods read and change the commands on Discord directly. They are not required if the commands are synchronized.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Method
     - Return value
   * - :meth:`fetch_commands() <Client.fetch_commands>`
     - All global commands. A list of four dictionaries for slash commands, user commands, message commands and the entry point command, with the names as keys
   * - :meth:`fetch_guild_commands(guild) <Client.fetch_guild_commands>`
     - All commands of the server, in the same format
   * - :meth:`fetch_command(command_id) <Client.fetch_command>`
     - The command
   * - :meth:`register_command(command) <Client.register_command>`
     - The data of the registered command (dictionary)
   * - :meth:`edit_command(command) <Client.edit_command>`
     - The data of the edited command (dictionary)
   * - :meth:`delete_command(command) <Client.delete_command>`
     - None
   * - :meth:`overwrite_commands(commands) <Client.overwrite_commands>`
     - All commands after the change, in the format of ``fetch_commands()``. Commands that are not passed are deleted

The following example prints all slash commands when the bot starts, and deletes a specific command.

.. code-block:: python

   @client.multiple_setup_hook()
   async def delete_old_command():
       slash, user, message, entry_point = await client.fetch_commands()
       for name, command in slash.items():
           print(name, command.id)
       if "vote" in slash:
           await client.delete_command(slash["vote"])

* For the commands of a server, pass its ID as ``scope=``. This is supported by all methods except ``fetch_commands()`` and ``fetch_guild_commands()``.
* Policies are not applied, and failures raise an exception.
* Commands are executed only if they are also registered on the client with ``add_interaction_command()``.
* Commands that were registered directly are deleted by ``global_sync_command=True`` if they are not defined in the code.

Limits
------

* **Global commands**: 100 slash commands, 15 user commands, 15 message commands and 1 entry point command per application
* **Guild commands**: The same numbers per server, except for the entry point command, which is not available
* **Creation**: Up to 200 commands per server and day. Unchanged commands are not registered again when the bot restarts and are not counted.

See also
--------

* :doc:`guide_guild_commands` - Commands for specific servers
* :doc:`guide_extensions` - Extensions and startup tasks
* :doc:`api_sync` - Attributes of plans and results
