Guild commands
==============

.. currentmodule:: discord.ext.interaction

This guide shows how to register commands only in certain servers, and how to add and remove servers while the bot is running.

A *global command* is available in every server that the bot is in. A *guild command* only exists in the servers that you choose, and only their members see it.

Choosing a way
--------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What you need
     - What to use
   * - Commands for one or a few fixed servers, such as the server of your staff
     - :meth:`Client.add_interaction_guild_command`
   * - A new command that you try out before everyone gets it
     - :meth:`Client.add_interaction_guild_command` with your test server
   * - Commands that each server can switch on and off
     - :class:`GuildScope`

Guild commands do not need ``global_sync_command=True``, which is about global commands only.

Commands for fixed servers
--------------------------

.. code-block:: python

   STAFF_SERVER = 123456789012345678


   @interaction.command(description="Show how many servers use the bot")
   async def usage(ctx: interaction.ApplicationContext):
       await ctx.send(f"I am in {len(client.guilds)} servers.", hidden=True)


   client.add_interaction_guild_command(usage, STAFF_SERVER)

``/usage`` is now in the command list of this server and nowhere else.

The number is the ID of the server. Turn on **Developer Mode** under **Advanced** in your Discord settings, then right-click the server and choose **Copy Server ID**.
Every method on this page takes an ID or a :class:`discord.Guild`.

.. photo:: guild-commands-server-id

   **Copy Server ID** in the menu of a server

* The command is registered when the bot is ready, or right away if it is running.
* For several servers, call the method once for each of them.
* :meth:`Client.remove_interaction_guild_command` with the same arguments takes the command away while the bot is running.
* Use either this method or :meth:`Client.add_interaction_command`. With both, the members of the server see the command twice.

Trying out new commands
-----------------------

Only the members of your test server see a command that you add there, so you can try it before everyone gets it.

.. code-block:: python

   TEST_SERVER = 234567890123456789


   @interaction.command(description="Ask the members a quiz question")
   async def quiz(ctx: interaction.ApplicationContext):
       await ctx.send("Which planet is the largest?")


   client.add_interaction_guild_command(quiz, TEST_SERVER)
   client.set_sync_command(interaction.SyncCommand(), scope=TEST_SERVER)

Once it is finished, replace ``add_interaction_guild_command(quiz, TEST_SERVER)`` with ``add_interaction_command(quiz)``, and it is a global command.

Keep the last line. At every start, it deletes the commands of the test server that are not in the code any more.
Without it, the test server would still show the old ``/quiz`` next to the global one, because ``global_sync_command=True`` never deletes guild commands.
:doc:`guide_synchronization` explains ``SyncCommand``.

Commands that servers switch on
-------------------------------

A :class:`GuildScope` connects a set of servers with a set of commands.
You declare the commands with ``scope=``. When you add a server later, it gets all of them.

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

No server has these commands yet, because the scope is empty.
With ``interaction.GuildScope([STAFF_SERVER, TEST_SERVER])`` it begins with two servers, which get the commands when the bot is ready.

This global command lets each server decide for itself.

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

Both methods send several requests to Discord, so the command defers its response first.
The table shows what happens in two servers A and B.

.. list-table::
   :header-rows: 1
   :widths: 46 27 27

   * - What you do
     - Server A
     - Server B
   * - ``await music.add_guild(A)``
     - ``/play`` and ``/stop`` appear
     - Nothing
   * - ``await music.add_guild(B)``
     - Nothing
     - ``/play`` and ``/stop`` appear
   * - Adding ``/skip`` with ``scope=music`` to the client
     - ``/skip`` appears
     - ``/skip`` appears
   * - ``await music.remove_guild(A)``
     - All three disappear
     - Nothing

* After :meth:`GuildScope.remove_guild`, the bot does not run the commands there any more, even if Discord could not delete them.
* ``music.guilds`` is a tuple with the IDs of the servers, and ``music.commands`` a tuple with the commands.

When a command could not be registered
--------------------------------------

:meth:`GuildScope.add_guild` and :meth:`GuildScope.remove_guild` return a :class:`SyncResult`.
Its list ``failures`` has an entry for each command that failed, with the name in ``item.key.name`` and the reason in ``error``. The other commands are registered or deleted nevertheless.

Nothing is tried again on its own. Call the same method again: ``add_guild()`` registers what is missing, and ``remove_guild()`` deletes what is left.
The failures are also logged, and they dispatch an event that :doc:`guide_synchronization` describes.

Two mistakes raise an exception instead, and the server is not added.

* :exc:`CommandRegistrationError`: the server already has another command of your bot with the same name.
* ``RuntimeError``: the bot is not logged in yet. The earliest place for ``add_guild()`` is a function with ``@client.multiple_setup_hook()``. Servers that you know before go into ``GuildScope([...])``.

Guild commands in a cog
-----------------------

With an attribute ``scope`` in the class, all commands of a cog belong to that scope.

.. code-block:: python

   class Birthdays:
       scope = interaction.GuildScope()

       @interaction.command(description="Tell the bot your birthday")
       async def birthday(
           self, ctx: interaction.ApplicationContext, month: int, day: int
       ):
           await ctx.send(f"Saved: {month}/{day}", hidden=True)


   client.add_interaction_cog(Birthdays())

Other parts of the bot reach the scope through :attr:`Client.cog`.

.. code-block:: python

   async def turn_on_birthdays(guild: discord.Guild):
       await client.cog["Birthdays"].scope.add_guild(guild)

* A command of the cog with its own ``scope=`` uses that one. ``scope=interaction.GlobalScope()`` makes it a global command.
* Without the attribute, the commands are global. ``scope`` is a :class:`GlobalScope` then, which has no ``add_guild()``.
* The attribute has to be there before ``add_interaction_cog()``. Assigning another scope later has no effect.
* Reloading an :doc:`extension <guide_extensions>` keeps the servers of its scopes.

Keeping the servers after a restart
-----------------------------------

A ``GuildScope`` does not save its servers. After a restart, it only has those that you give to it.
If servers can be added while the bot is running, save their IDs yourself, for example in a file.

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

If your data can only be read with ``await``, as from many databases, call ``add_guild()`` for each server in a function with :meth:`@client.multiple_setup_hook() <Client.multiple_setup_hook>` instead.

At every start, the client compares the commands of the scope with each of its servers, one server after the other. Only what is new or different is sent.
A command that you have renamed or removed in the code stays in the servers, but the bot does not answer to it. Put these lines below the one that creates the scope to delete such commands at the start.

.. code-block:: python

   for server in music.guilds:
       client.set_sync_command(interaction.SyncCommand(), scope=server)

When the bot leaves a server
----------------------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What happens
     - What the client does
   * - The bot is removed from a server, or the server is deleted
     - It removes the server from every scope, and the commands of ``add_interaction_guild_command()`` too. You do not call ``remove_guild()``.
   * - The bot is invited to the server again
     - Nothing. Call ``add_guild()`` in a listener for ``on_guild_join`` if the server should get the commands back.
   * - A server is not available for a while, because Discord has an outage
     - Nothing. The server stays in the scope.

The first row needs the intent ``guilds``, which is part of ``discord.Intents.default()``.
If the bot is removed while it is offline, it does not notice. The registration in that server fails at the next start, so remove its ID from your data.

Commands with the same name
---------------------------

* A global command and a guild command may have the same name. The guild command does not replace the global one. The members of the server see both, and the bot runs the one that they choose.
* If one function is used for both, ``ctx.command_guild_id`` tells them apart. It is the ID of the server for the guild command, and ``None`` for the global one.
* Two scopes may have a command of the same name as long as no server is in both. Each server then has its own version of the command.
* Otherwise the server would have the name twice. The line that would cause it raises a :exc:`CommandRegistrationError`, whether it adds a command or a server.

Limits and rules
----------------

* Each server can have 100 slash commands, 15 user commands and 15 message commands of its own. Global commands do not count.
* Discord allows 200 new commands per server and day. Switching a scope with 10 commands off and on creates 10 of them.
* ``guild_only()``, ``has_permission()`` and ``nsfw()`` work as for global commands, see :doc:`guide_permissions`.
* ``context()`` with ``dm`` or ``private``, and ``install()``, are for global commands only. Adding such a command raises a ``TypeError``.

See also
--------

* :doc:`guide_synchronization`: how the client changes commands at Discord, and what happens after a failure
* :doc:`guide_permissions`: who can see a command in a server
* :doc:`api_sync`: all methods of ``GuildScope`` and the attributes of ``SyncResult``
