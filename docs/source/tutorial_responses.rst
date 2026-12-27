Responding to commands
======================

.. currentmodule:: discord.ext.interaction

In this chapter you add two commands that respond differently from ``/hello``.
``/fortune`` gives an answer that only the user sees, and ``/lunch`` needs five seconds for its answer.

The code
--------

Start with ``/fortune``. Add this line to the imports at the top of ``bot.py``.

.. code-block:: python

   import random

Put the function below ``whoami``, and the last line below the other ``client.add_interaction_command()`` lines.

.. code-block:: python

   @interaction.command(description="Get a fortune that only you can see")
   async def fortune(ctx: interaction.ApplicationContext):
       result = random.choice(["Great luck", "Good luck", "A quiet day"])
       await ctx.send(f"Your fortune: {result}", hidden=True)


   client.add_interaction_command(fortune)

Run it
------

Stop the bot with :kbd:`Ctrl+C`, start it again and use ``/fortune`` in your server.

The bot answers with one of the three fortunes, for example "Your fortune: Good luck".
Only you see this message. The other members of the server do not.

.. photo:: responses-hidden

   A fortune that only you can see

How it works
------------

.. code-block:: python

   result = random.choice(["Great luck", "Good luck", "A quiet day"])
   await ctx.send(f"Your fortune: {result}", hidden=True)

``random.choice()`` picks one element of the list.

Without ``hidden``, everyone in the channel sees what :meth:`ctx.send() <InteractionContext.send>` sends.
With ``hidden=True``, only the user of the command sees it. Discord calls such a message *ephemeral*.
Use it for private answers, and for messages that would only disturb the others, such as a hint about a wrong input.

Commands that need longer
-------------------------

Discord waits 3 seconds for the first response to a command.
After that, the user sees "The application did not respond", and Discord refuses an answer that comes later.

.. photo:: responses-no-response

   What the user sees after 3 seconds

Some commands can not be that fast, for example because they request something from a website.
They tell Discord in time that the answer will follow. This is called *deferring* the response.

``/lunch`` does that. Add one more import at the top, and the command in the same way as before.

.. code-block:: python

   import asyncio

.. code-block:: python

   @interaction.command(description="Let the bot choose your lunch")
   async def lunch(ctx: interaction.ApplicationContext):
       await ctx.defer()
       await asyncio.sleep(5)  # Something that takes a while.
       menu = random.choice(["noodles", "curry", "a sandwich"])
       await ctx.send(f"How about {menu}?")


   client.add_interaction_command(lunch)

Restart the bot and use ``/lunch``. At first, Discord shows that the bot is thinking.
Five seconds later the answer appears in the same place, for example "How about curry?".

.. photo:: responses-thinking

   The bot is thinking

Deferring the response
``````````````````````

:meth:`ctx.defer() <InteractionContext.defer>` is the first response, and it is there within the 3 seconds.
The next ``ctx.send()`` replaces it with the answer. You have 15 minutes for that.

Call ``ctx.defer()`` in the first line of the function, before anything that takes a while.
In this example that is ``asyncio.sleep(5)``, which waits five seconds. It stands for real work, such as a request to a website.

The first response also decides who sees the answer.
If it should be hidden, write ``ctx.defer(hidden=True)``. A later ``ctx.send(hidden=True)`` can not hide it any more.

What happens at ``await``
`````````````````````````

The previous chapter gave you two rules for ``async def`` and ``await``. This is the reason for them.

Your bot runs one function at a time.
It can still serve many users, because it switches to another function while one of them waits at ``await``.

This is what it does when someone uses ``/lunch``, and someone else uses ``/hello`` one second later.

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Time
     - What the bot does
   * - 0 seconds
     - It starts ``/lunch``, defers the response and waits at ``await asyncio.sleep(5)``.
   * - 1 second
     - It runs ``/hello`` from start to end and answers "Hello!".
   * - 5 seconds
     - It continues ``/lunch`` in the line after the ``await`` and sends the answer.

Try it: use ``/lunch``, and then ``/hello`` while the bot is still thinking.

You write ``await`` before functions that are defined with ``async def``, such as ``ctx.send()``, ``ctx.defer()`` and ``asyncio.sleep()``.
Normal functions like ``random.choice()`` are called without it.

``time.sleep(5)`` waits five seconds as well, but it is a normal function, so the bot can not do anything else in the meantime.
The **whole bot** stops. In the example above, ``/hello`` would get its answer after four seconds, which is too late.

The same is true for other slow functions without ``await``, such as ``requests.get()``.
Look for a package that works with ``await`` instead. For requests to websites that is ``aiohttp``, for example.

Which response to use
---------------------

.. list-table::
   :header-rows: 1
   :widths: 45 30 25

   * - Code
     - How long the answer takes
     - Who sees it
   * - ``ctx.send("...")``
     - Less than 3 seconds
     - Everyone in the channel
   * - ``ctx.send("...", hidden=True)``
     - Less than 3 seconds
     - Only the user
   * - ``ctx.defer()``, then ``ctx.send("...")``
     - 3 seconds or longer
     - Everyone in the channel
   * - ``ctx.defer(hidden=True)``, then ``ctx.send("...")``
     - 3 seconds or longer
     - Only the user

If you are not sure that 3 seconds are always enough, defer the response.

A command has only one first response. If you call ``ctx.send()`` again after the answer, it sends one more message.
:doc:`guide_responses` explains how to edit and delete them.

Complete code
-------------

.. code-block:: python
   :caption: bot.py

   import asyncio
   import os
   import random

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


   @interaction.command(description="Get a fortune that only you can see")
   async def fortune(ctx: interaction.ApplicationContext):
       result = random.choice(["Great luck", "Good luck", "A quiet day"])
       await ctx.send(f"Your fortune: {result}", hidden=True)


   @interaction.command(description="Let the bot choose your lunch")
   async def lunch(ctx: interaction.ApplicationContext):
       await ctx.defer()
       await asyncio.sleep(5)  # Something that takes a while.
       menu = random.choice(["noodles", "curry", "a sandwich"])
       await ctx.send(f"How about {menu}?")


   client.add_interaction_command(hello)
   client.add_interaction_command(whoami)
   client.add_interaction_command(fortune)
   client.add_interaction_command(lunch)
   client.run(os.environ["DISCORD_TOKEN"])

Common mistakes
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What you see
     - What to do
   * - ``NotFound: 404 Not Found (error code: 10062): Unknown interaction``
     - The first response came after more than 3 seconds. Call ``ctx.defer()`` in the first line of the function.
   * - No command gets an answer while one of them is working
     - A slow function without ``await`` stops the bot, such as ``time.sleep()``. Use ``await asyncio.sleep()`` instead.
   * - ``RuntimeError: A deferred response can not be hidden afterwards. Use ctx.defer(hidden=True).``
     - The response was deferred for everyone to see. Move ``hidden=True`` from ``ctx.send()`` to ``ctx.defer()``.
   * - The bot is still thinking, but no answer comes
     - After ``ctx.defer()``, the function has to reach a ``ctx.send()``. If there is one, an error happened before it, which is in the terminal.
   * - ``RuntimeError: This interaction has already been responded to.``
     - ``ctx.defer()`` comes after a ``ctx.send()``. It has to be the first response.
   * - ``NameError: name 'asyncio' is not defined``
     - ``import asyncio`` is missing at the top of the file. The same goes for ``random``.

Next chapter
------------

``/lunch`` chooses from three meals, and the user has no say in it.
In :doc:`tutorial_options` your commands ask the user for values, such as a number or a member of the server.
