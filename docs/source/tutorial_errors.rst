Handling errors
===============

.. currentmodule:: discord.ext.interaction

In this chapter you write a command that can fail, and see what its user notices.
At the end, the bot tells the user when something goes wrong, also with buttons and menus.

The code
--------

``/divide`` divides two numbers.
Put the function above the lines that begin with ``client.add_``, and the last line of this block below them.

.. code-block:: python

   @interaction.command(description="Divide two numbers")
   async def divide(ctx: interaction.ApplicationContext, a: float, b: float):
       await ctx.send(f"{a} / {b} = {a / b}")


   client.add_interaction_command(divide)

The command does not check yet whether ``b`` is 0. That is on purpose.

Run it
------

Restart the bot and use ``/divide`` with 1 for ``a`` and 4 for ``b``. The bot answers "1.0 / 4.0 = 0.25".

Now use it with 0 for ``b``.
There is no answer, and after a few seconds Discord shows "The application did not respond".
The reason is only in the terminal. This is a shortened version:

.. code-block:: text

   2026-12-26 12:00:00 ERROR    discord.client Ignoring exception in on_interaction_command
   Traceback (most recent call last):
     ...
     File ".../my-bot/bot.py", line 167, in divide
     ...
   ZeroDivisionError: division by zero

The last line is the error. The line with ``bot.py`` says where it happened.

How it works
------------

``a / b`` raises a ``ZeroDivisionError``, and the function ends there. ``ctx.send()`` is never called, so Discord gets no answer.

The client catches the error and prints it in the terminal. The bot keeps running, and all commands still work.
But the user does not see your terminal, and can not tell whether the bot is broken, slow or offline.

Tell the user
-------------

Add these two functions below ``divide``.

.. code-block:: python

   async def report_error(ctx: interaction.InteractionContext, error: Exception):
       if isinstance(error, discord.Forbidden):
           text = "I do not have the permission to do that."
       else:
           text = "Something went wrong. Please try again later."
       # A deferred response is already hidden or not, which can not be changed.
       await ctx.send(text, hidden=not ctx.deferred)


   @client.listener()
   async def on_interaction_command_error(
       ctx: interaction.ApplicationContext, error: Exception
   ):
       await report_error(ctx, error)

Restart the bot and divide by 0 again.
Now it answers "Something went wrong. Please try again later.", and only you can see that.

.. photo:: errors-answer

   The bot tells the user that something went wrong

The error is in the terminal as before, and that is still where you look for the reason.
The user gets no details. They would not help, and an error message can contain something that is not meant for others.

Events and listeners
````````````````````

An *event* is something that happened, for example that somebody used a command or that a command failed.
The client reports every event, and a *listener* is a function of yours that it calls then.

The name of the function is the name of the event.
``on_interaction_command_error`` means that the function of a command has raised an error.
The listener receives the context of that command and the error.

The decorator :meth:`@client.listener() <Client.listener>` adds the listener to the bot, so it needs no line with ``client.add_...``.
Do not forget the parentheses, even though there is nothing in them.

The listener passes both on to ``report_error``, an ordinary async function.
You will use it for buttons and menus too, and this way the texts are in one place.

A better text for a known error
```````````````````````````````

discord.py raises ``discord.Forbidden`` when Discord does not allow something, usually because the bot lacks a permission.
Trying again later does not help then, so this error has a text of its own.
``/clean`` checks its permission before it starts, but you may write commands that do not.
If another error needs its own text, add an ``elif`` for it.

Hidden or not
`````````````

A command can fail at any time, also after it has deferred its response or has already answered.
``ctx.send()`` works in all of these cases, but ``hidden=True`` does not: after ``ctx.defer()`` without ``hidden=True`` it is an error itself.
That is why the code looks at ``ctx.deferred``, which is ``True`` as long as a deferred response waits for its answer.

.. list-table::
   :header-rows: 1
   :widths: 40 20 40

   * - When the command fails
     - ``ctx.deferred``
     - What the user gets
   * - Before it has answered, like ``/divide``
     - ``False``
     - A hidden answer
   * - After ``ctx.defer()``, which could happen in ``/lunch``
     - ``True``
     - The deferred answer. It is only hidden if ``ctx.defer(hidden=True)`` was used.
   * - After ``ctx.send()``
     - ``False``
     - Another message, which is hidden

Buttons and menus
-----------------

Buttons and menus have events of their own. Add two more listeners.

.. code-block:: python

   @client.listener()
   async def on_component_error(ctx: interaction.ComponentsContext, error: Exception):
       await report_error(ctx, error)


   @client.listener()
   async def on_components_cancelled(ctx: interaction.ComponentsContext):
       await ctx.send("You can not use this, or not any more.", hidden=True)

``on_component_error`` means that a function with ``@interaction.detect_component`` has raised an error.
To try it, write ``raise RuntimeError("test")`` as the first line in ``light_on``, restart the bot, use ``/light`` and click **On**. Remove the line afterwards.
For the functions of modals there is ``on_modal_error``, see :doc:`api_events`.

``on_components_cancelled`` means that somebody has used a button or menu, but nothing in your code handles it.
Without this listener, Discord shows that the interaction failed.
It is not an error, so the listener only receives ``ctx``. Nobody has answered yet, so ``hidden=True`` always works here.

In this bot, it happens with the menu of ``/order``, which only waits for the user of the command, for 30 seconds, and while the bot runs.
To try it, use ``/order``, restart the bot and choose a drink in the old menu. The bot answers "You can not use this, or not any more."

Check what you expect
---------------------

"Please try again later" does not help somebody who divides by 0. It will not work later either.
You know that this can happen, so check it in the command and say what is wrong. This is the final version of ``/divide``.

.. code-block:: python

   @interaction.command(description="Divide two numbers")
   async def divide(ctx: interaction.ApplicationContext, a: float, b: float):
       if b == 0:
           await ctx.send("I can not divide by 0.", hidden=True)
           return
       await ctx.send(f"{a} / {b} = {a / b}")

Restart the bot and divide by 0 one last time. The bot answers "I can not divide by 0.", and there is no error in the terminal.

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * -
     - Check in the command
     - Listener
   * - Good for
     - Mistakes that you expect from users
     - Errors that you did not expect
   * - The user reads
     - What is wrong
     - Only that something went wrong
   * - In the terminal
     - Nothing
     - The error, so that you can fix it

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


   @interaction.command(description="Roll a die")
   @interaction.option(
       name="sides", description="Number of sides", min_value=2, max_value=100
   )
   async def roll(ctx: interaction.ApplicationContext, sides: int = 6):
       await ctx.send(f"You rolled {random.randint(1, sides)}.")


   @interaction.command(description="Buy a member a coffee")
   @interaction.option(name="member", description="Who gets the coffee")
   @interaction.option(
       name="size",
       description="Size of the cup",
       choices=[
           interaction.CommandOptionChoice("Small", "small"),
           interaction.CommandOptionChoice("Large", "large"),
       ],
   )
   async def coffee(
       ctx: interaction.ApplicationContext, member: discord.Member, size: str
   ):
       await ctx.send(f"{member.mention}, here is a {size} coffee for you.")


   @interaction.command(description="Control the light")
   async def light(ctx: interaction.ApplicationContext):
       buttons = interaction.ActionRow(
           [
               interaction.Button(discord.ButtonStyle.success, "On", custom_id="light_on"),
               interaction.Button(
                   discord.ButtonStyle.danger, "Off", custom_id="light_off"
               ),
           ]
       )
       await ctx.send("The light is off.", components=[buttons])


   @interaction.detect_component(custom_id="light_on")
   async def light_on(ctx: interaction.ComponentsContext):
       await ctx.update("The light is on.")


   @interaction.detect_component(custom_id="light_off")
   async def light_off(ctx: interaction.ComponentsContext):
       await ctx.update("The light is off.")


   @interaction.command(description="Praise a member")
   async def praise(ctx: interaction.ApplicationContext):
       menu = interaction.UserSelection("praise_member", placeholder="Choose a member")
       await ctx.send("Who did a good job?", components=[menu], hidden=True)


   @interaction.detect_component(custom_id="praise_member")
   async def praise_member(ctx: interaction.ComponentsContext):
       member = ctx.resolved_values[0]
       await ctx.send(f"Well done, {member.mention}!")


   @interaction.command(description="Order a drink")
   async def order(ctx: interaction.ApplicationContext):
       menu = interaction.Selection(
           "drink",
           options=[
               interaction.SelectOption("Coffee", "coffee"),
               interaction.SelectOption("Green tea", "green tea"),
               interaction.SelectOption("Orange juice", "orange juice"),
           ],
           placeholder="Choose a drink",
       )
       message = await ctx.send("What would you like to drink?", components=[menu])

       def check(selected: interaction.ComponentsContext) -> bool:
           return selected.message.id == message.id and selected.author == ctx.author

       try:
           selected = await client.wait_for_component("drink", check=check, timeout=30)
       except asyncio.TimeoutError:
           await ctx.edit(content="You did not order anything.", components=[])
           return
       await selected.update(f"One {selected.values[0]}, please!", components=[])


   @interaction.command(description="Send feedback about the server")
   async def feedback(ctx: interaction.ApplicationContext):
       await ctx.modal(
           "feedback_form",
           "Feedback",
           [
               interaction.Label(
                   interaction.TextInput(
                       "title", style=discord.TextStyle.short, max_length=50
                   ),
                   label="Title",
               ),
               interaction.Label(
                   interaction.TextInput(
                       "content", style=discord.TextStyle.paragraph, required=False
                   ),
                   label="Details",
                   description="You can leave this empty.",
               ),
           ],
       )


   @interaction.detect_modal(custom_id="feedback_form")
   async def feedback_form(ctx: interaction.ModalSubmitContext):
       title = ctx.get_component("title").value
       content = ctx.get_component("content").value
       print(f"{ctx.author}: {title} / {content}")
       await ctx.send(f"Thank you for your feedback: {title}", hidden=True)


   @interaction.command(description="Delete the latest messages")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_messages=True)
   @interaction.option(
       name="count", description="How many messages", min_value=1, max_value=50
   )
   async def clean(ctx: interaction.ApplicationContext, count: int):
       if not ctx.app_permissions.manage_messages:
           await ctx.send("I need the permission Manage Messages.", hidden=True)
           return
       await ctx.defer(hidden=True)
       deleted = await ctx.channel.purge(limit=count)
       await ctx.send(f"Deleted {len(deleted)} messages.")


   @interaction.command(description="Divide two numbers")
   async def divide(ctx: interaction.ApplicationContext, a: float, b: float):
       if b == 0:
           await ctx.send("I can not divide by 0.", hidden=True)
           return
       await ctx.send(f"{a} / {b} = {a / b}")


   async def report_error(ctx: interaction.InteractionContext, error: Exception):
       if isinstance(error, discord.Forbidden):
           text = "I do not have the permission to do that."
       else:
           text = "Something went wrong. Please try again later."
       # A deferred response is already hidden or not, which can not be changed.
       await ctx.send(text, hidden=not ctx.deferred)


   @client.listener()
   async def on_interaction_command_error(
       ctx: interaction.ApplicationContext, error: Exception
   ):
       await report_error(ctx, error)


   @client.listener()
   async def on_component_error(ctx: interaction.ComponentsContext, error: Exception):
       await report_error(ctx, error)


   @client.listener()
   async def on_components_cancelled(ctx: interaction.ComponentsContext):
       await ctx.send("You can not use this, or not any more.", hidden=True)


   client.add_interaction_command(hello)
   client.add_interaction_command(whoami)
   client.add_interaction_command(fortune)
   client.add_interaction_command(lunch)
   client.add_interaction_command(roll)
   client.add_interaction_command(coffee)
   client.add_interaction_command(light)
   client.add_detect_component(light_on)
   client.add_detect_component(light_off)
   client.add_interaction_command(praise)
   client.add_detect_component(praise_member)
   client.add_interaction_command(order)
   client.add_interaction_command(feedback)
   client.add_detect_modal(feedback_form)
   client.add_interaction_command(clean)
   client.add_interaction_command(divide)
   client.run(os.environ["DISCORD_TOKEN"])

Common mistakes
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What you see
     - What to do
   * - Discord still shows "The application did not respond", and the terminal only shows the error of the command
     - The listener is not called. Check that ``@client.listener()`` has its parentheses and that the name of the function is exactly ``on_interaction_command_error``. A wrong name is not reported.
   * - ``TypeError: on_interaction_command_error() takes 1 positional argument but 2 were given``
     - The listener needs both ``ctx`` and ``error``, even if you use only one of them.
   * - ``Ignoring exception in on_interaction_command_error``
     - The listener itself failed. The lines below that show where. The user gets no answer then, so try every listener once.
   * - ``RuntimeError: A deferred response can not be hidden afterwards. Use ctx.defer(hidden=True).``
     - ``hidden=True`` was used after a visible ``ctx.defer()``. In ``report_error``, write ``hidden=not ctx.deferred``.
   * - ``AttributeError: 'function' object has no attribute 'type'``
     - The listener was passed to ``client.add_interaction_command()``. Remove that line. ``@client.listener()`` has already added it.

Next chapter
------------

``bot.py`` has more than 200 lines now, and every new command makes it longer.
In :doc:`tutorial_cogs` you split it into several files.
