Responding to commands
======================

.. currentmodule:: discord.ext.interaction

Describes the ways to respond to a command.
The example adds ``/fortune``, whose response is displayed only to the user, and ``/lunch``, which takes 5 seconds to respond.

Sending a hidden response
-------------------------

Add the following import at the top of ``bot.py``.

.. code-block:: python

   import random

Add the command below ``whoami``, and register it below the existing ``client.add_interaction_command()`` calls.

.. code-block:: python

   @interaction.command(description="Get a fortune that only you can see")
   async def fortune(ctx: interaction.ApplicationContext):
       result = random.choice(["Great luck", "Good luck", "A quiet day"])
       await ctx.send(f"Your fortune: {result}", hidden=True)


   client.add_interaction_command(fortune)

A message sent with :meth:`ctx.send() <InteractionContext.send>` is displayed to everyone in the channel by default.
With ``hidden=True``, it is displayed only to the user of the command. In the Discord API, such a message is called *ephemeral*.

This is suitable for personal information and for messages that are relevant only to the user, such as input errors.

.. code-block:: python

   result = random.choice(["Great luck", "Good luck", "A quiet day"])
   await ctx.send(f"Your fortune: {result}", hidden=True)

``random.choice()`` returns a random element of the list.

Restart the bot and run ``/fortune``. One of the three fortunes is displayed only to the user, for example "Your fortune: Good luck".

.. photo:: responses-hidden

   A response with ``hidden=True``

Deferring the response
----------------------

The first response to a command must be sent within 3 seconds.
After that, Discord displays "The application did not respond" and rejects any later response.

.. photo:: responses-no-response

   The message displayed after 3 seconds without a response

If a command takes longer, for example because of a request to an external API, *defer* the response first.
Add the import and the ``/lunch`` command in the same way as above.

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

:meth:`ctx.defer() <InteractionContext.defer>` counts as the first response, and Discord displays that the bot is thinking.
The next ``ctx.send()`` replaces this state with the actual response. It must be sent within 15 minutes.

* Call ``ctx.defer()`` in the first line of the function, before any long operation. In the example, ``asyncio.sleep(5)`` represents an operation that takes 5 seconds.
* The visibility of the response is determined when it is deferred. For a hidden response, call ``ctx.defer(hidden=True)``. It cannot be hidden afterwards with ``ctx.send(hidden=True)``.

Restart the bot and run ``/lunch``. After 5 seconds, the response is displayed, for example "How about curry?".

.. photo:: responses-thinking

   A deferred response

Asynchronous processing
-----------------------

The bot runs only one function at a time, but switches to other functions while a function is waiting at ``await``.
If ``/hello`` is used 1 second after ``/lunch``, the functions are processed as follows.

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Time
     - Processing
   * - 0 seconds
     - Starts ``/lunch``, defers the response and waits at ``await asyncio.sleep(5)``
   * - 1 second
     - Runs ``/hello`` and responds with "Hello!"
   * - 5 seconds
     - Resumes ``/lunch`` after the ``await`` and sends the response

``await`` is used with functions defined with ``async def``, such as ``ctx.send()``, ``ctx.defer()`` and ``asyncio.sleep()``.
It is not used with regular functions such as ``random.choice()``.

.. warning::

   Regular functions that take a long time, such as ``time.sleep()`` and ``requests.get()``, **block the entire bot** until they finish.
   Use asynchronous alternatives such as ``asyncio.sleep()`` and ``aiohttp``.

Selecting a response method
---------------------------

.. list-table::
   :header-rows: 1
   :widths: 45 30 25

   * - Code
     - Processing time
     - Visible to
   * - ``ctx.send("...")``
     - Less than 3 seconds
     - Everyone in the channel
   * - ``ctx.send("...", hidden=True)``
     - Less than 3 seconds
     - The user
   * - ``ctx.defer()``, then ``ctx.send("...")``
     - 3 seconds or longer
     - Everyone in the channel
   * - ``ctx.defer(hidden=True)``, then ``ctx.send("...")``
     - 3 seconds or longer
     - The user

If the processing time may exceed 3 seconds, deferring the response is recommended.

Calling ``ctx.send()`` again after the first response sends an additional message.
To edit or delete sent messages, see :doc:`guide_responses`.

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

Troubleshooting
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Symptom
     - Solution
   * - ``NotFound: 404 Not Found (error code: 10062): Unknown interaction``
     - The first response was sent after more than 3 seconds. Call ``ctx.defer()`` in the first line of the function.
   * - No other command responds while a command is running
     - A blocking function such as ``time.sleep()`` is used. Use ``await asyncio.sleep()`` instead.
   * - ``RuntimeError: A deferred response can not be hidden afterwards. Use ctx.defer(hidden=True).``
     - The response was deferred without ``hidden=True``. Pass ``hidden=True`` to ``ctx.defer()`` instead of ``ctx.send()``.
   * - The bot keeps thinking and no response is displayed
     - ``ctx.send()`` was not called after ``ctx.defer()``, or an error occurred before it. Check the terminal for errors.
   * - ``RuntimeError: This interaction has already been responded to.``
     - ``ctx.defer()`` was called after ``ctx.send()``. It can only be used as the first response.
   * - ``NameError: name 'asyncio' is not defined``
     - ``import asyncio`` is missing at the top of the file. The same applies to ``random``.

Next steps
----------

:doc:`tutorial_options` describes commands that take values from the user, such as a number or a member of the server.
