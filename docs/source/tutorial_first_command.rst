Your first command
==================

.. currentmodule:: discord.ext.interaction

In this chapter you write a bot with the slash command ``/hello``.
Whoever uses the command gets the answer "Hello!".

The code
--------

Create the file ``bot.py`` in the folder of the previous chapter.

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

   ``global_sync_command=True`` **deletes** the global commands of your application that are not in this code.
   Do not run it with the token of a bot that is already in use.

Run it
------

Run the file in the terminal where the virtual environment is active and ``DISCORD_TOKEN`` is set.

.. code-block:: bash

   python bot.py

The second line below means that the bot is connected.

.. code-block:: text

   2026-12-26 12:00:00 INFO     discord.client logging in using static token
   2026-12-26 12:00:01 INFO     discord.gateway Shard ID None has connected to Gateway (Session ID: ...).

In your server, the bot is online now.
Type ``/hello`` in a channel, choose the command of your bot from the list and press Enter. The bot answers "Hello!".

.. photo:: first-command-list

   ``/hello`` in the list of commands

.. photo:: first-command-answer

   The answer of the bot

If the command is not in the list, reload Discord with :kbd:`Ctrl+R`, or :kbd:`Cmd+R` on a Mac.

The bot answers as long as the program runs. Press :kbd:`Ctrl+C` in the terminal to stop it.

How it works
------------

The client
``````````

.. code-block:: python

   intents = discord.Intents.default()
   client = interaction.Client(global_sync_command=True, intents=intents)

:class:`Client` is your bot. It connects to Discord and calls your functions.

*Intents* are the groups of events that Discord sends to the bot, such as new messages or changes to a server.
Commands are always sent, whatever the intents are, so the default ones are enough for the whole tutorial.

Synchronization
```````````````

Discord keeps a list of your bot's commands, and that list is what users see after typing ``/``.
With ``global_sync_command=True``, the client compares it with your code when the bot starts and changes what is different.

.. list-table::
   :header-rows: 1
   :widths: 30 30 40

   * - In your code
     - At Discord
     - What happens
   * - Yes
     - No
     - The command is registered.
   * - Yes, but changed
     - Yes
     - The command is edited.
   * - No
     - Yes
     - The command is **deleted**.

:doc:`guide_synchronization` explains how to look at the changes first, or to forbid deleting.

The command
```````````

.. code-block:: python

   @interaction.command(description="Say hello to the bot")
   async def hello(ctx: interaction.ApplicationContext):
       await ctx.send("Hello!")

The decorator :func:`@interaction.command <command>` turns a function into a slash command.

.. list-table::
   :header-rows: 1
   :widths: 20 35 45

   * - Part
     - Where it comes from
     - Rules
   * - Name
     - The name of the function, or ``name="..."`` in the decorator
     - 1 to 32 characters: lowercase letters of any language, digits, ``-`` and ``_``
   * - Description
     - ``description="..."`` in the decorator
     - 1 to 100 characters

``async def`` defines a function that can pause.
A bot spends most of its time waiting, for example until Discord has received an answer.
At ``await``, the function pauses until that is done, and the bot takes care of other commands in the meantime.
For now, two rules are enough: a command starts with ``async def``, and ``ctx.send()`` needs an ``await``.

``ctx`` is short for *context*. The client passes it to every command as the first argument.
It knows who used the command and where, and it has the methods for answering. ``ctx.send()`` sends a message as the answer.

Adding and running
``````````````````

.. code-block:: python

   client.add_interaction_command(hello)
   client.run(os.environ["DISCORD_TOKEN"])

The decorator only creates the command. :meth:`Client.add_interaction_command` adds it to your bot.

``client.run()`` logs in with the token and keeps the bot running until you stop it.
Lines below it are not reached before that, so it always comes last.

Add another command
-------------------

A bot can have many commands. This one shows the name of whoever uses it.
``ctx.author`` is the user, and ``display_name`` the name that is shown in the server.

.. code-block:: python

   @interaction.command(description="Show who used the command")
   async def whoami(ctx: interaction.ApplicationContext):
       await ctx.send(f"You are {ctx.author.display_name}.")


   client.add_interaction_command(whoami)

A running bot does not notice that the file has changed. Stop it with :kbd:`Ctrl+C` and start it again.
After that, both ``/hello`` and ``/whoami`` are in the list.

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

Common mistakes
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What you see
     - What to do
   * - ``KeyError: 'DISCORD_TOKEN'``
     - The environment variable is not set in this terminal. Set it as in :doc:`tutorial_setup`.
   * - ``LoginFailure: Improper token has been passed.``
     - The token is wrong or was reset. Copy a new one and set the variable again.
   * - The command is not in the list
     - Check that the code calls ``client.add_interaction_command()`` for it. Then restart the bot and reload Discord.
   * - "The application did not respond" in Discord
     - The bot is not running, or your function failed. In that case the error is in the terminal.
   * - ``RuntimeWarning: coroutine ... was never awaited``
     - The ``await`` before ``ctx.send()`` is missing.
   * - ``SyntaxError: 'await' outside async function``
     - The ``async`` before ``def`` is missing.
   * - ``CommandLimitError: ... name must be in lowercase``
     - The name of the function has a capital letter. Use lowercase letters only.
   * - ``No module named 'discord.ext'; 'discord' is not a package``
     - Your own file is called ``discord.py``, so Python imports that one. Give it another name, like ``bot.py``.

Next chapter
------------

The answer of ``/hello`` is there at once. What if a command needs longer, or only the user should see the answer?
:doc:`tutorial_responses` is about that.
