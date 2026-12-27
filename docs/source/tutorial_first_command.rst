Creating a command
==================

.. currentmodule:: discord.ext.interaction

Creates a bot with the slash command ``/hello``, which responds with "Hello!".

Writing the code
----------------

Create the file ``bot.py`` in the project folder with the following content.

.. code-block:: python
   :caption: bot.py

   import os

   import discord
   from discord.ext import interaction

   intents = discord.Intents.default()
   client = interaction.Client(global_sync_command=True, intents=intents)


   @interaction.command(description="Say hello to the bot")
   async def hello(ctx: interaction.ApplicationContext):
       await ctx.send("Hello!")


   client.add_interaction_command(hello)
   client.run(os.environ["DISCORD_TOKEN"])

.. warning::

   ``global_sync_command=True`` **deletes** all global commands of the application that are not defined in the code.
   Do not run the code with the token of a bot in production.

Running the bot
---------------

Run the file in the terminal in which the virtual environment is active and ``DISCORD_TOKEN`` is set.

.. code-block:: bash

   python bot.py

When the second line of the following log is printed, the bot is connected to Discord.

.. code-block:: text

   2026-12-26 12:00:00 INFO     discord.client logging in using static token
   2026-12-26 12:00:01 INFO     discord.gateway Shard ID None has connected to Gateway (Session ID: ...).

Type ``/hello`` in a channel of the server and select the command from the list. The bot responds with "Hello!".

.. photo:: first-command-list

   ``/hello`` in the command list

.. photo:: first-command-answer

   The response of the bot

If the command is not displayed in the list, reload Discord with :kbd:`Ctrl+R` (:kbd:`Cmd+R` on macOS).

The bot is online only while the program is running. To stop it, press :kbd:`Ctrl+C` in the terminal.

Code description
----------------

Creating the client
```````````````````

.. code-block:: python

   intents = discord.Intents.default()
   client = interaction.Client(global_sync_command=True, intents=intents)

:class:`Client` represents the bot. It connects to Discord and calls the function that is registered for each command.

*Intents* specify which groups of events the bot receives, such as messages or changes to a server.
Commands are received regardless of the intents, so the tutorial uses the default intents.

Synchronizing commands
``````````````````````

Discord stores the commands of each bot and displays them when a user types ``/``.
With ``global_sync_command=True``, the client compares the stored commands with the code when the bot starts, and applies the differences.

.. list-table::
   :header-rows: 1
   :widths: 30 30 40

   * - Code
     - Discord
     - Action
   * - Defined
     - Not registered
     - The command is registered
   * - Defined, with changes
     - Registered
     - The command is edited
   * - Not defined
     - Registered
     - The command is **deleted**

To preview the changes or to prevent deletions, see :doc:`guide_synchronization`.

Defining the command
````````````````````

.. code-block:: python

   @interaction.command(description="Say hello to the bot")
   async def hello(ctx: interaction.ApplicationContext):
       await ctx.send("Hello!")

The decorator :func:`@interaction.command <command>` creates a slash command from a function.

.. list-table::
   :header-rows: 1
   :widths: 20 35 45

   * - Property
     - Specified by
     - Constraints
   * - Name
     - The name of the function, or ``name="..."`` in the decorator
     - 1 to 32 characters. Lowercase letters of any language, digits, ``-`` and ``_``
   * - Description
     - ``description="..."`` in the decorator
     - 1 to 100 characters

* ``async def``: Defines an asynchronous function (coroutine). The function of a command must be defined with ``async def``.
* ``await``: Waits for an asynchronous operation such as ``ctx.send()``. The bot can process other commands during that time.
* ``ctx``: The *context*, which is passed as the first argument to every command. It provides information such as the user and the channel, and the methods for responding.
* ``ctx.send()``: Responds to the command with a message.

Registering the command and running the bot
```````````````````````````````````````````

.. code-block:: python

   client.add_interaction_command(hello)
   client.run(os.environ["DISCORD_TOKEN"])

The decorator only defines the command. To use it, register it with :meth:`Client.add_interaction_command`.

``client.run()`` logs in with the token and runs until the bot is stopped.
The code below it is not executed while the bot is running, so it must be the last line of the file.

Adding a command
----------------

A bot can have multiple commands. The following command displays the name of the user.
``ctx.author`` is the user of the command, and ``display_name`` is the name displayed in the server.

.. code-block:: python

   @interaction.command(description="Show who used the command")
   async def whoami(ctx: interaction.ApplicationContext):
       await ctx.send(f"You are {ctx.author.display_name}.")


   client.add_interaction_command(whoami)

Changes to the file are applied after a restart. Stop the bot with :kbd:`Ctrl+C` and run it again.

Complete code
-------------

.. code-block:: python
   :caption: bot.py

   import os

   import discord
   from discord.ext import interaction

   intents = discord.Intents.default()
   client = interaction.Client(global_sync_command=True, intents=intents)


   @interaction.command(description="Say hello to the bot")
   async def hello(ctx: interaction.ApplicationContext):
       await ctx.send("Hello!")


   @interaction.command(description="Show who used the command")
   async def whoami(ctx: interaction.ApplicationContext):
       await ctx.send(f"You are {ctx.author.display_name}.")


   client.add_interaction_command(hello)
   client.add_interaction_command(whoami)
   client.run(os.environ["DISCORD_TOKEN"])

Troubleshooting
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Symptom
     - Solution
   * - ``KeyError: 'DISCORD_TOKEN'``
     - The environment variable is not set in the current terminal. Set it as described in :doc:`tutorial_setup`.
   * - ``LoginFailure: Improper token has been passed.``
     - The token is invalid or has been reset. Issue a new token and set the environment variable again.
   * - The command is not displayed in the list
     - Check that the command is registered with ``client.add_interaction_command()``, then restart the bot and reload Discord.
   * - Discord displays "The application did not respond"
     - The bot is not running, or an error occurred in the function. Errors of the function are printed in the terminal.
   * - ``RuntimeWarning: coroutine ... was never awaited``
     - ``await`` is missing before ``ctx.send()``.
   * - ``SyntaxError: 'await' outside async function``
     - ``async`` is missing before ``def``.
   * - ``CommandLimitError: ... name must be in lowercase``
     - The name of the function contains an uppercase letter. Use lowercase letters only.
   * - ``No module named 'discord.ext'; 'discord' is not a package``
     - A file of the project is named ``discord.py`` and is imported instead of the package. Rename the file, for example to ``bot.py``.

Next steps
----------

:doc:`tutorial_responses` describes responses that are displayed only to the user, and commands that take longer to respond.
