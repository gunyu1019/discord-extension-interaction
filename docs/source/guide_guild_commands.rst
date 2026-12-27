Guild commands
==============

.. currentmodule:: discord.ext.interaction

Registers commands only in specific servers, and adds or removes servers while the bot is running.

* **Global command** - Available in all servers in which the bot is installed
* **Guild command** - Registered in specific servers and displayed only to their members

Registration methods
--------------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Purpose
     - Method
   * - Commands for fixed servers, such as a staff server
     - :meth:`Client.add_interaction_guild_command`
   * - Testing a command before the release
     - :meth:`Client.add_interaction_guild_command` with a test server
   * - Commands that are enabled or disabled for each server
     - :class:`GuildScope`

``global_sync_command=True`` applies only to global commands and is not required for guild commands.

Registering commands in fixed servers
-------------------------------------

.. code-block:: python

   STAFF_SERVER = 123456789012345678


   @interaction.command(description="Show how many servers use the bot")
   async def usage(ctx: interaction.ApplicationContext):
       await ctx.send(f"I am in {len(client.guilds)} servers.", hidden=True)


   client.add_interaction_guild_command(usage, STAFF_SERVER)

``/usage`` is displayed only in the specified server.

The server is specified by its ID or as a :class:`discord.Guild`. To copy the ID, enable **Developer Mode** under **Advanced** in the user settings of Discord, right-click the server and select **Copy Server ID**.

.. photo:: guild-commands-server-id

   **Copy Server ID** in the menu of a server

* The command is registered when the bot is ready, or immediately if the bot is already running.
* To register a command in multiple servers, call the method for each server.
* To remove a command while the bot is running, call :meth:`Client.remove_interaction_guild_command` with the same arguments.
* Do not combine the method with :meth:`Client.add_interaction_command` for the same command. The command would be displayed twice in the server.

Testing new commands
--------------------

Register a command only in a test server to test it before it is released.

.. code-block:: python

   TEST_SERVER = 234567890123456789


   @interaction.command(description="Ask the members a quiz question")
   async def quiz(ctx: interaction.ApplicationContext):
       await ctx.send("Which planet is the largest?")


   client.add_interaction_guild_command(quiz, TEST_SERVER)
   client.set_sync_command(interaction.SyncCommand(), scope=TEST_SERVER)

To release the command, replace ``add_interaction_guild_command(quiz, TEST_SERVER)`` with ``add_interaction_command(quiz)``.

The last line deletes the commands of the test server that are not defined in the code each time the bot starts. Keep it after the release.
``global_sync_command=True`` does not delete guild commands, so without this line the previous ``/quiz`` remains in the test server together with the global command.
For details on ``SyncCommand``, see :doc:`guide_synchronization`.

Enabling commands per server
----------------------------

A :class:`GuildScope` associates a set of servers with a set of commands.
When a server is added, all commands defined with this ``scope`` are registered in it.

.. code-block:: python

   music = interaction.GuildScope()


   @interaction.command(description="Play a song", scope=music)
   async def play(ctx: interaction.ApplicationContext, title: str):
       await ctx.send(f"Now playing: {title}")


   @interaction.command(description="Stop the music", scope=music)
   async def stop(ctx: interaction.ApplicationContext):
       await ctx.send("The music has stopped.")


   client.add_interaction_command(play)
   client.add_interaction_command(stop)

The scope in the example has no servers, so the commands are not registered yet.
With ``interaction.GuildScope([STAFF_SERVER, TEST_SERVER])``, the commands are registered in the two servers when the bot is ready.

The following global command enables or disables the feature for each server.

.. code-block:: python

   @interaction.command(name="music", description="Turn the music commands on or off")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_guild=True)
   async def switch_music(ctx: interaction.ApplicationContext, enabled: bool):
       await ctx.defer(hidden=True)
       if enabled:
           result = await music.add_guild(ctx.guild_id)
       else:
           result = await music.remove_guild(ctx.guild_id)
       for failed in result.failures:
           print(failed.item.key.name, failed.error)
       if result.failures:
           await ctx.send("Something went wrong. Please try it again later.")
       else:
           await ctx.send("Music is on." if enabled else "Music is off.")


   client.add_interaction_command(switch_music)

Both methods send multiple requests to Discord, so the response is deferred first.
The following table shows the results for two servers A and B.

.. list-table::
   :header-rows: 1
   :widths: 46 27 27

   * - Operation
     - Server A
     - Server B
   * - ``await music.add_guild(A)``
     - ``/play`` and ``/stop`` are registered
     - No change
   * - ``await music.add_guild(B)``
     - No change
     - ``/play`` and ``/stop`` are registered
   * - Registering ``/skip`` with ``scope=music`` on the client
     - ``/skip`` is registered
     - ``/skip`` is registered
   * - ``await music.remove_guild(A)``
     - All three commands are deleted
     - No change

* After :meth:`GuildScope.remove_guild`, the commands are not executed in the server, even if deleting them from Discord failed.
* ``music.guilds`` is a tuple of server IDs, and ``music.commands`` is a tuple of commands.

Checking the registration result
--------------------------------

:meth:`GuildScope.add_guild` and :meth:`GuildScope.remove_guild` return a :class:`SyncResult`.
``failures`` is a list of the failed commands. The name is available as ``item.key.name`` and the cause as ``error``. The remaining commands are processed regardless of failures.

Failed commands are not retried automatically. If the method is called again, ``add_guild()`` registers the missing commands and ``remove_guild()`` deletes the remaining ones.
Failures are also logged and dispatched as an event. See :doc:`guide_synchronization`.

In the following cases an exception is raised and the server is not added.

* :exc:`CommandRegistrationError` - The server already has another command of the bot with the same name.
* ``RuntimeError`` - The bot is not logged in. ``add_guild()`` can be called from a function with ``@client.multiple_setup_hook()`` at the earliest. Specify servers that are known in advance in ``GuildScope([...])``.

Using guild commands in a cog
-----------------------------

If the class has the attribute ``scope``, all commands of the cog are registered with this scope.

.. code-block:: python

   class Birthdays:
       scope = interaction.GuildScope()

       @interaction.command(description="Tell the bot your birthday")
       async def birthday(
           self, ctx: interaction.ApplicationContext, month: int, day: int
       ):
           await ctx.send(f"Saved: {month}/{day}", hidden=True)


   client.add_interaction_cog(Birthdays())

The scope is accessible through :attr:`Client.cog`.

.. code-block:: python

   async def turn_on_birthdays(guild: discord.Guild):
       await client.cog["Birthdays"].scope.add_guild(guild)

* ``scope`` specified on a command takes precedence. ``scope=interaction.GlobalScope()`` defines a global command.
* Without the attribute, the commands are global, and ``scope`` is a :class:`GlobalScope`, which has no ``add_guild()``.
* The attribute must be set before ``add_interaction_cog()`` is called. Later assignments have no effect.
* The servers of a scope are kept when the :doc:`extension <guide_extensions>` is reloaded.

Storing the servers
-------------------

A ``GuildScope`` does not store its servers. After a restart, it contains only the servers specified in the code.
If servers are added while the bot is running, store their IDs, for example in a file.

.. code-block:: python

   import json
   import pathlib

   MUSIC_FILE = pathlib.Path("music_servers.json")


   def load_servers() -> list[int]:
       if MUSIC_FILE.exists():
           return json.loads(MUSIC_FILE.read_text())
       return []


   def save_servers():
       MUSIC_FILE.write_text(json.dumps(music.guilds))


   music = interaction.GuildScope(load_servers())

The last line replaces ``music = interaction.GuildScope()``. Call ``save_servers()`` after each ``add_guild()`` and ``remove_guild()``, and in a listener for ``on_guild_remove``.

If the data must be loaded asynchronously, such as from a database, call ``add_guild()`` for each server in a function registered with :meth:`@client.multiple_setup_hook() <Client.multiple_setup_hook>`.

When the bot starts, the client compares the registered commands of each server with the code and sends only new or changed commands.
Commands that were renamed or removed in the code remain in the servers, but are not executed. To delete them at the start, add the following code below the creation of the scope.

.. code-block:: python

   for server in music.guilds:
       client.set_sync_command(interaction.SyncCommand(), scope=server)

Leaving a server
----------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Situation
     - Behavior of the client
   * - The bot is removed from the server, or the server is deleted
     - Removes the server from all scopes, and the commands added with ``add_interaction_guild_command()``. Calling ``remove_guild()`` is not required.
   * - The bot is invited to the server again
     - None. To register the commands again, call ``add_guild()`` in a listener for ``on_guild_join``.
   * - The server is temporarily unavailable due to an outage of Discord
     - None. The server remains in the scope.

The first case requires the intent ``guilds``, which is included in ``discord.Intents.default()``.
If the bot is removed while it is offline, the client is not notified, and the registration fails at the next start. In this case, remove the ID from the stored data.

Using the same name
-------------------

* A global command and a guild command can have the same name. The guild command does not replace the global command: both are displayed in the server, and the selected one is executed.
* If a function is used for both, distinguish them with ``ctx.command_guild_id``. It is the server ID for a guild command and ``None`` for a global command.
* Two scopes can contain commands with the same name if they have no server in common. This allows a different implementation for each server.
* If the name would be duplicated in a server, adding the command or the server raises a :exc:`CommandRegistrationError`.

Limits
------

* Each server can have 100 slash commands, 15 user commands and 15 message commands, not including global commands.
* Up to 200 commands per server can be created per day. Removing and adding a server of a scope with 10 commands creates 10 commands.
* ``guild_only()``, ``has_permission()`` and ``nsfw()`` are used in the same way as for global commands. See :doc:`guide_permissions`.
* ``context()`` with ``dm`` or ``private``, and ``install()``, are only available for global commands. For guild commands, a ``TypeError`` is raised.

See also
--------

* :doc:`guide_synchronization` - Synchronization process and failures
* :doc:`guide_permissions` - Permissions of commands
* :doc:`api_sync` - Reference of ``GuildScope`` and ``SyncResult``
