Handling errors
===============

.. currentmodule:: discord.ext.interaction

Handles errors of commands, buttons and select menus, and informs the user about them.
The example uses the ``/divide`` command, which raises an error when dividing by 0.

Default behavior
----------------

Add the command above the ``client.add_...`` lines, and register it below them. It does not yet check whether ``b`` is 0.

.. code-block:: python

   @interaction.command(description="Divide two numbers")
   async def divide(ctx: interaction.ApplicationContext, a: float, b: float):
       await ctx.send(f"{a} / {b} = {a / b}")


   client.add_interaction_command(divide)

Restart the bot and run ``/divide``. With 1 for ``a`` and 4 for ``b``, it responds with "1.0 / 4.0 = 0.25".
With 0 for ``b``, Discord displays "The application did not respond", and the following error is printed in the terminal (abbreviated).

.. code-block:: text

   2026-12-26 12:00:00 ERROR    discord.client Ignoring exception in on_interaction_command
   Traceback (most recent call last):
     ...
     File ".../my-bot/bot.py", line 167, in divide
     ...
   ZeroDivisionError: division by zero

``a / b`` raises a ``ZeroDivisionError``, and the function ends before ``ctx.send()`` is called, so no response is sent.
The client logs the error in the terminal, and the bot keeps running. The user, however, cannot see the cause.

Handling command errors
-----------------------

Add the following two functions below ``divide``.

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

Restart the bot and divide by 0 again. The message "Something went wrong. Please try again later." is displayed only to the user.
The error is still printed in the terminal.

.. photo:: errors-answer

   The error message displayed to the user

.. note::

   Do not send the content of the exception to the user. It can contain internal information of the bot.

Registering a listener
``````````````````````

An *event* represents an occurrence such as the use of a command or an error in a command, and a *listener* is a function that is called when the event occurs.

* The name of the function is the name of the event. ``on_interaction_command_error`` occurs when the function of a command raises an exception, and passes the context and the exception.
* :meth:`@client.listener() <Client.listener>` defines and registers the listener, so a separate ``client.add_...`` call is not required. The parentheses cannot be omitted.

``report_error`` is a regular asynchronous function. It is separated from the listener because the listeners for components use it as well.

Handling specific exceptions
````````````````````````````

``discord.Forbidden`` is raised when Discord rejects a request, usually because the bot does not have the required permission.
Retrying does not resolve it, so the example displays a separate message. To handle other exceptions, add ``elif`` branches.

Visibility of the response
``````````````````````````

An error can occur before or after the response. ``ctx.send()`` is available in all cases, but ``hidden=True`` cannot be used after a response was deferred without ``hidden=True``.
The example therefore checks ``ctx.deferred``, which is ``True`` while a deferred response has not been sent.

.. list-table::
   :header-rows: 1
   :widths: 40 20 40

   * - Error occurred
     - ``ctx.deferred``
     - Message
   * - Before the response, as in ``/divide``
     - ``False``
     - A hidden response
   * - After ``ctx.defer()``, as in ``/lunch``
     - ``True``
     - The deferred response. Hidden only if ``ctx.defer(hidden=True)`` was used
   * - After ``ctx.send()``
     - ``False``
     - An additional hidden message

Handling component errors
-------------------------

Buttons and select menus have separate events. Add the following two listeners.

.. code-block:: python

   @client.listener()
   async def on_component_error(ctx: interaction.ComponentsContext, error: Exception):
       await report_error(ctx, error)


   @client.listener()
   async def on_components_cancelled(ctx: interaction.ComponentsContext):
       await ctx.send("You can not use this, or not any more.", hidden=True)

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Event
     - Description
   * - ``on_component_error``
     - Occurs when a ``detect_component`` handler raises an exception.
   * - ``on_components_cancelled``
     - Occurs when a component is used that has no handler. No exception is raised, so only ``ctx`` is passed.
   * - ``on_modal_error``
     - Occurs when a ``detect_modal`` handler raises an exception. See :doc:`api_events`.

In the example bot, ``on_components_cancelled`` occurs if the menu of ``/order`` is used by another user, after 30 seconds, or after a restart of the bot.
To test it, run ``/order``, restart the bot and select a drink in the previous menu. The bot responds with "You can not use this, or not any more."

To test ``on_component_error``, temporarily add ``raise RuntimeError("test")`` to the first line of ``light_on`` and click **On** in the message of ``/light``.

Validating input
----------------

Check predictable errors, such as dividing by 0, in the command and respond with the cause.
Change ``/divide`` as follows.

.. code-block:: python

   @interaction.command(description="Divide two numbers")
   async def divide(ctx: interaction.ApplicationContext, a: float, b: float):
       if b == 0:
           await ctx.send("I can not divide by 0.", hidden=True)
           return
       await ctx.send(f"{a} / {b} = {a / b}")

Restart the bot and divide by 0. The bot responds with "I can not divide by 0.", and no error is printed in the terminal.

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * -
     - Validation in the command
     - Listener
   * - Target
     - Predictable input errors
     - Unexpected errors
   * - Displayed to the user
     - The cause of the error
     - A general error message
   * - Printed in the terminal
     - None
     - The exception and its traceback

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

Troubleshooting
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Symptom
     - Solution
   * - Discord still displays "The application did not respond", and the terminal shows only the error of the command
     - The listener is not called. Check that ``@client.listener()`` has parentheses and that the name of the function is ``on_interaction_command_error``. An incorrect name does not raise an error.
   * - ``TypeError: on_interaction_command_error() takes 1 positional argument but 2 were given``
     - The listener must accept both ``ctx`` and ``error``.
   * - ``Ignoring exception in on_interaction_command_error``
     - An error occurred in the listener. Check the traceback below the message. The user receives no response in this case.
   * - ``RuntimeError: A deferred response can not be hidden afterwards. Use ctx.defer(hidden=True).``
     - ``hidden=True`` was used after ``ctx.defer()`` without ``hidden=True``. Specify ``hidden=not ctx.deferred`` in ``report_error``.
   * - ``AttributeError: 'function' object has no attribute 'type'``
     - The listener was passed to ``client.add_interaction_command()``. Remove this line, as ``@client.listener()`` already registers the listener.

Next steps
----------

:doc:`tutorial_cogs` describes how to split the code, which now exceeds 200 lines, into multiple files.
