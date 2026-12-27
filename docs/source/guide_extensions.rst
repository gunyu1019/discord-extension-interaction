Extensions
==========

.. currentmodule:: discord.ext.interaction

An extension is a file with commands that the client loads.
This guide shows how to load a whole folder, how to give your files what they need, and how to replace a file while the bot is running.

A file with setup
-----------------

.. code-block:: python
   :caption: cogs/greetings.py

   from discord.ext import interaction


   class Greetings:
       @interaction.command(description="Wish everyone a good night")
       async def goodnight(self, ctx: interaction.ApplicationContext):
           await ctx.send(f"{ctx.author.display_name} wishes you a good night.")


   def setup(client: interaction.Client):
       client.add_interaction_cog(Greetings())

``client.load_extension("cogs.greetings")`` in ``bot.py`` runs this file and calls its function ``setup``.
You write the name as in an import, with a dot and without ``.py``. The chapter :doc:`tutorial_cogs` explains every step.

* ``setup`` can add everything, not only cogs: single commands, component and modal functions, listeners, startup tasks and even other extensions.
* ``setup`` is a function without ``async``. With ``async def``, nothing is added, and Python only prints ``RuntimeWarning: coroutine 'setup' was never awaited``.
* If ``setup`` raises an exception, everything that it has added until then is removed again.
* :meth:`Client.load_extension` accepts relative names too: ``client.load_extension(".greetings", package="cogs")``.

Loading a folder
----------------

:meth:`Client.load_extensions` loads all files of a folder, sorted by name.

.. code-block:: python

   client.load_extensions("cogs")

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - File
     - What happens
   * - ``cogs/greetings.py``
     - It is loaded as ``cogs.greetings``.
   * - ``cogs/__init__.py``
     - It is skipped. The folder does not need this file.
   * - ``cogs/admin/roles.py``
     - It is not loaded, because it is in another folder. Add ``client.load_extensions("cogs.admin")`` for it.
   * - ``cogs/helpers.py`` without ``setup``
     - Loading stops with a :exc:`NoEntryPointError`. Keep files that you only import somewhere else, for example next to ``bot.py``.

Python looks for ``cogs`` next to the program that you start. If the folder is in another place, add where it is: ``client.load_extensions("cogs", "/srv/my-bot")`` loads the files in ``/srv/my-bot/cogs``.

Passing arguments
-----------------

Files often need something that they share, such as a database.
Give it to ``load_extension()`` as a keyword argument, and ``setup`` receives it under the same name.

.. code-block:: python
   :caption: cogs/birthdays.py

   import sqlite3

   from discord.ext import interaction


   class Birthdays:
       def __init__(self, database: sqlite3.Connection):
           self.database = database
           database.execute("CREATE TABLE IF NOT EXISTS birthdays (user_id, day)")

       @interaction.command(description="Let the bot remember your birthday")
       async def birthday(self, ctx: interaction.ApplicationContext, day: str):
           with self.database:
               self.database.execute(
                   "INSERT INTO birthdays VALUES (?, ?)", (ctx.author.id, day)
               )
           await ctx.send(f"Saved: {day}", hidden=True)


   def setup(client: interaction.Client, database: sqlite3.Connection):
       client.add_interaction_cog(Birthdays(database))

.. code-block:: python
   :caption: bot.py

   import sqlite3


   @client.multiple_setup_hook()
   async def load_birthdays():
       database = sqlite3.connect("bot.db")
       client.load_extension("cogs.birthdays", database=database)

``load_birthdays`` is a startup task, which the next section explains. It can use ``await``, which most packages for databases need to connect.

* ``load_extensions()`` passes its arguments to every file. A ``setup`` that does not need them has to accept them nevertheless: ``def setup(client, **kwargs)``.
* The names ``name``, ``package`` and ``directory`` are not available, because the two methods use them.

Startup tasks
-------------

Functions with :meth:`@client.multiple_setup_hook() <Client.multiple_setup_hook>` run once when the bot starts.

.. code-block:: python

   LOG_CHANNEL = 123456789012345678  # The ID of a channel in your server


   @client.multiple_setup_hook()
   async def report_start():
       channel = client.get_partial_messageable(LOG_CHANNEL)
       await channel.send("The bot is starting.")

The message appears once per start. A listener for ``on_ready`` can run again later, for example after the connection was lost.

* There can be any number of these functions. They have no arguments, and run one after the other in the order in which they were added.
* They run after the login and before the bot connects. Requests to Discord and ``client.user`` work, but ``client.guilds`` is still empty.
* Never write ``await client.wait_until_ready()`` in them. The bot only connects when they have finished, so it would wait forever.
* If one of them raises an exception, the bot does not start.
* In a cog or in ``setup``, use :meth:`Client.add_setup_hook`: ``client.add_setup_hook(self.prepare)``.

If you have a subclass of the client, its ``setup_hook`` has to call the one of the package. Otherwise none of these functions run.

.. code-block:: python

   class GuardBot(interaction.Client):
       async def setup_hook(self):
           await super().setup_hook()
           print("All startup tasks are done.")


   client = GuardBot(global_sync_command=True, intents=discord.Intents.default())

A function ``setup_hook`` with ``@client.event`` replaces the method too, so use ``@client.multiple_setup_hook()`` instead.

Reloading a file while the bot runs
-----------------------------------

:meth:`Client.reload_extension` replaces the loaded version of a file with the current one.
A command for this saves you a restart after every change. It belongs in ``bot.py`` and only appears in your own server.

.. code-block:: python

   OWN_SERVER = interaction.GuildScope([123456789012345678])  # The ID of your server


   @interaction.command(description="Load a changed file again", scope=OWN_SERVER)
   @interaction.option(name="file", description="Name of the file without .py")
   async def reload(ctx: interaction.ApplicationContext, file: str):
       if not await client.is_owner(ctx.author):
           await ctx.send("Only the owner of the bot can do this.", hidden=True)
           return
       try:
           client.reload_extension(f"cogs.{file}")
       except interaction.ExtensionError as error:
           await ctx.send(f"Not reloaded. {error}", hidden=True)
       else:
           await ctx.send(f"{file} is up to date.", hidden=True)


   client.add_interaction_command(reload)

Change something in ``cogs/greetings.py``, save it and use ``/reload`` with ``greetings``. The next ``/goodnight`` already runs the new code.
With a mistake in the file, the bot answers "Not reloaded. Extension 'cogs.greetings' raised an error: ..." and keeps the old version.

A reload has three steps.

1. The new file is run. If that fails, nothing has changed.
2. The old version is unloaded, and its ``teardown`` is called. The next two sections explain both.
3. The new ``setup`` is called with the same arguments as the first time. If it fails, the ``setup`` of the old version is called again.

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - What
     - After a reload
   * - Commands at Discord
     - Only differences are sent. If only the code in a function has changed, that is nothing. A new name makes a new command, without the permissions that administrators have set for the old one.
   * - Servers of a :class:`GuildScope`
     - They stay, even if they were added while the bot was running.
   * - Buttons and menus that were already sent
     - They run the new code.
   * - Data in the cog, such as ``self.count``
     - It is lost, because ``setup`` creates a new object. Keep it in something that you pass as an argument.
   * - Other files that the extension imports
     - They are not read again. A change in them needs a restart. Only if the extension is a folder with ``setup`` in its ``__init__.py``, the files in this folder are read again too.
   * - Startup tasks of the file
     - They do not run again.

.. note::

   Loading, unloading and reloading are functions without ``await``. While the bot is running, they return before the commands at Discord have changed.
   If that fails later, the event ``on_command_sync_error`` tells you. See :doc:`guide_synchronization`.

Unloading a file
----------------

.. code-block:: python

   client.unload_extension("cogs.greetings")

:meth:`Client.unload_extension` undoes what ``setup`` has done.

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - What
     - After unloading
   * - Cogs, commands, component and modal functions, listeners and startup tasks that ``setup`` has added
     - Removed
   * - Extensions that ``setup`` has loaded
     - Unloaded too
   * - Functions that are running, also those in ``wait_for_component()``
     - Run to their end
   * - What was added after ``setup``, for example by a command
     - Stays
   * - Background tasks, open connections and functions with ``@client.event``
     - Stay

Commands that are synchronized are also deleted at Discord, and with them the permissions that administrators have set.
To keep them there, for example because you load the file again in a moment, use ``client.unload_extension("cogs.greetings", sync_command=False)``.
Users still see the command then, but the bot does not answer it. If the file is not loaded at the next start, ``global_sync_command=True`` deletes the command after all.

Cleaning up with teardown
-------------------------

An extension can have a function ``teardown``. It is called when the file is unloaded or reloaded, and stops what the client can not remove.

.. code-block:: python
   :caption: cogs/status.py

   import asyncio
   import random

   import discord
   from discord.ext import interaction

   GAMES = ["chess", "cards", "hide and seek"]


   async def change_status(client: interaction.Client):
       await client.wait_until_ready()
       while True:
           await client.change_presence(activity=discord.Game(random.choice(GAMES)))
           await asyncio.sleep(3600)


   def setup(client: interaction.Client):
       global task
       task = asyncio.create_task(change_status(client))


   def teardown(client: interaction.Client):
       task.cancel()

The status of the bot changes every hour. Without ``teardown``, the old task would go on after a reload, next to the new one.

* Load this file in a startup task. ``asyncio.create_task()`` in ``setup`` only works while the bot is starting or running.
* ``teardown`` is a function without ``async``, like ``setup``, and always receives only the client.
* The cogs of the file are already removed when it is called.
* It is not called when the bot stops.

When loading fails
------------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Exception
     - Cause
   * - :exc:`ExtensionNotFound`
     - There is no such file, or no such folder in ``load_extensions()``.
   * - :exc:`ModuleNotFoundError`
     - The folder in the name does not exist, or the name ends with ``.py``.
   * - :exc:`ExtensionAlreadyLoaded`
     - ``load_extension()`` was called for a file that is loaded. Use ``reload_extension()``.
   * - :exc:`ExtensionNotLoaded`
     - ``reload_extension()`` or ``unload_extension()`` was called for a file that is not loaded.
   * - :exc:`NoEntryPointError`
     - The file has no function ``setup``.
   * - :exc:`ExtensionFailed`
     - The file or its ``setup`` raised an exception. It is in ``error.original``.

All of them except ``ModuleNotFoundError`` are an :exc:`ExtensionError` with the name of the extension in ``error.name``.

``load_extensions()`` stops at the first file that fails. The files before it stay loaded, and those after it are not tried.

.. warning::

   Do not catch these exceptions when the bot starts. It would run without the commands of the file, and ``global_sync_command=True`` deletes them at Discord.

See also
--------

* :doc:`api_client`: all arguments of the methods
* :doc:`guide_commands`: what a cog is and what belongs in it
* :doc:`guide_synchronization`: when commands are registered and deleted at Discord
* :doc:`guide_guild_commands`: commands for certain servers
