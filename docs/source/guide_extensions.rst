Extensions
==========

.. currentmodule:: discord.ext.interaction

An extension is a Python file with commands, listeners and handlers that is loaded by the client. Extensions can be loaded by folder, receive arguments, and be reloaded while the bot is running.

Creating an extension
---------------------

.. code-block:: python
   :caption: cogs/greetings.py

   from discord.ext import interaction


   class Greetings:
       @interaction.command(description="Wish everyone a good night")
       async def goodnight(self, ctx: interaction.ApplicationContext):
           await ctx.send(f"{ctx.author.display_name} wishes you a good night.")


   def setup(client: interaction.Client):
       client.add_interaction_cog(Greetings())

``client.load_extension("cogs.greetings")`` executes the file and calls its function ``setup``.
The name is specified in the same format as in an import statement, without ``.py``. For a step-by-step example, see :doc:`tutorial_cogs`.

* ``setup`` can register cogs, commands, component and modal handlers, listeners and startup tasks, and load other extensions.
* ``setup`` must be a regular function. If it is defined with ``async def``, nothing is registered, and only the warning ``RuntimeWarning: coroutine 'setup' was never awaited`` is printed.
* If ``setup`` raises an exception, everything registered up to that point is removed.
* :meth:`Client.load_extension` also supports relative names: ``client.load_extension(".greetings", package="cogs")``.

Loading a folder
----------------

:meth:`Client.load_extensions` loads all files of a folder in alphabetical order.

.. code-block:: python

   client.load_extensions("cogs")

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - File
     - Behavior
   * - ``cogs/greetings.py``
     - Loaded as ``cogs.greetings``
   * - ``cogs/__init__.py``
     - Skipped. The file is not required.
   * - ``cogs/admin/roles.py``
     - Not loaded, as subfolders are not included. Call ``client.load_extensions("cogs.admin")`` separately.
   * - ``cogs/helpers.py`` without ``setup``
     - Raises a :exc:`NoEntryPointError` and stops. Place files that are only imported in a different folder.

The folder is searched relative to the executed program. To use a different location, specify it as the second argument: ``client.load_extensions("cogs", "/srv/my-bot")`` loads the files of ``/srv/my-bot/cogs``.

Passing arguments
-----------------

Objects shared by multiple extensions, such as a database connection, can be passed to ``load_extension()`` as keyword arguments, which are passed on to ``setup``.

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

``load_birthdays`` is a startup task, described in the following section. Asynchronous connections, which most database packages require, can be created there.

* ``load_extensions()`` passes the arguments to all files. Extensions that do not use them must also accept them: ``def setup(client, **kwargs)``.
* ``name``, ``package`` and ``directory`` are used by the methods and cannot be used as argument names.

Startup tasks
-------------

Functions registered with :meth:`@client.multiple_setup_hook() <Client.multiple_setup_hook>` are executed once when the bot starts.

.. code-block:: python

   LOG_CHANNEL = 123456789012345678  # The ID of a channel in your server


   @client.multiple_setup_hook()
   async def report_start():
       channel = client.get_partial_messageable(LOG_CHANNEL)
       await channel.send("The bot is starting.")

The message is sent once per start. In contrast, a listener for ``on_ready`` can be called multiple times, for example after a reconnect.

* Multiple functions can be registered. They take no arguments and are executed one after another in the order of registration.
* The functions are executed after the login and before the connection to the gateway. Requests to Discord and ``client.user`` are available, ``client.guilds`` is empty.
* Do not call ``await client.wait_until_ready()``. The connection starts only after the tasks are completed, so the bot would wait indefinitely.
* If a function raises an exception, the bot does not start.
* In a cog or in ``setup``, use :meth:`Client.add_setup_hook`, such as ``client.add_setup_hook(self.prepare)``.

If ``setup_hook`` is overridden in a subclass of the client, call the method of the superclass. Otherwise the startup tasks are not executed.

.. code-block:: python

   class GuardBot(interaction.Client):
       async def setup_hook(self):
           await super().setup_hook()
           print("All startup tasks are done.")


   client = GuardBot(global_sync_command=True, intents=discord.Intents.default())

Defining ``setup_hook`` with ``@client.event`` also replaces the method. Use ``@client.multiple_setup_hook()`` instead.

Reloading an extension
----------------------

:meth:`Client.reload_extension` replaces a loaded extension with the current version of the file, without restarting the bot.
The following command, defined in ``bot.py``, is registered only in a specific server.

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

After ``cogs/greetings.py`` is changed, run ``/reload`` with ``greetings`` for ``file``. The new code is used from the next ``/goodnight``.
If the file contains an error, the bot responds with "Not reloaded. Extension 'cogs.greetings' raised an error: ..." and the previous version remains active.

An extension is reloaded in the following steps.

1. The new file is executed. If an error occurs, nothing is changed.
2. The previous version is unloaded and its ``teardown`` is called.
3. The new ``setup`` is called with the original arguments. If an error occurs, the previous version is restored by calling its ``setup``.

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - Item
     - After reloading
   * - Commands registered on Discord
     - Only differences are sent. If only the body of a function was changed, no request is sent. A renamed command is registered as a new command, without the permissions configured by administrators.
   * - Servers of a :class:`GuildScope`
     - Kept, including servers added while the bot was running
   * - Components of sent messages
     - Handled by the new code
   * - Data of a cog, such as ``self.count``
     - Lost, as ``setup`` creates a new instance. Store persistent data in an object passed as an argument.
   * - Modules imported by the extension
     - Not reloaded. Changes require a restart. If the extension is a package with ``setup`` in ``__init__.py``, the modules of the package are reloaded.
   * - Startup tasks of the extension
     - Not executed again

.. note::

   The methods for loading, unloading and reloading are synchronous. While the bot is running, they return before the commands on Discord are updated.
   If the update fails, the event ``on_command_sync_error`` occurs. See :doc:`guide_synchronization`.

Unloading an extension
----------------------

.. code-block:: python

   client.unload_extension("cogs.greetings")

:meth:`Client.unload_extension` removes everything that was registered in ``setup``.

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - Item
     - After unloading
   * - Cogs, commands, handlers, listeners and startup tasks registered in ``setup``
     - Removed
   * - Extensions loaded in ``setup``
     - Unloaded
   * - Running functions, including those waiting with ``wait_for_component()``
     - Run until completion
   * - Items registered after ``setup``, such as by a command
     - Kept
   * - Background tasks, open connections and functions registered with ``@client.event``
     - Kept

Synchronized commands are also deleted from Discord, including the permissions configured by administrators.
To keep them, for example if the extension will be loaded again, call ``client.unload_extension("cogs.greetings", sync_command=False)``.
The commands are then still displayed, but the bot does not respond to them. If the extension is not loaded at the next start, ``global_sync_command=True`` deletes them.

Releasing resources
-------------------

An extension can define the function ``teardown``, which is called when it is unloaded or reloaded. Use it to release resources that the client does not remove, such as background tasks.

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

The example changes the status of the bot every hour. Without ``teardown``, the previous task continues after a reload, and two tasks run at the same time.

* Load the extension in a startup task. ``asyncio.create_task()`` requires a running event loop.
* ``teardown`` must be a regular function and receives only the client.
* The cogs of the extension are already removed when ``teardown`` is called.
* ``teardown`` is not called when the bot is stopped.

Exceptions
----------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Exception
     - Cause
   * - :exc:`ExtensionNotFound`
     - The file does not exist, or for ``load_extensions()`` the folder does not exist.
   * - :exc:`ModuleNotFoundError`
     - The folder in the name does not exist, or the name includes ``.py``.
   * - :exc:`ExtensionAlreadyLoaded`
     - ``load_extension()`` was called for a loaded extension. Use ``reload_extension()``.
   * - :exc:`ExtensionNotLoaded`
     - ``reload_extension()`` or ``unload_extension()`` was called for an extension that is not loaded.
   * - :exc:`NoEntryPointError`
     - The file does not define ``setup``.
   * - :exc:`ExtensionFailed`
     - The file or its ``setup`` raised an exception, which is available as ``error.original``.

All exceptions except ``ModuleNotFoundError`` are subclasses of :exc:`ExtensionError` and provide the name of the extension as ``error.name``.

``load_extensions()`` stops at the first error. Extensions that were loaded before remain loaded.

.. warning::

   Do not suppress these exceptions when the bot starts. The bot would run without the commands of the extension, and ``global_sync_command=True`` would delete them from Discord.

See also
--------

* :doc:`api_client` - Arguments of the methods
* :doc:`guide_commands` - Defining cogs
* :doc:`guide_synchronization` - Registering and deleting commands on Discord
* :doc:`guide_guild_commands` - Commands for specific servers
