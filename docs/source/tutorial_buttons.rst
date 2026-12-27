Using buttons
=============

.. currentmodule:: discord.ext.interaction

Adds buttons to a message and handles their click events.
The ``/light`` command of this chapter sends a message with the buttons **On** and **Off**. Clicking a button changes the content of the message.

Sending a message with buttons
------------------------------

Add the following command below ``coffee`` in ``bot.py``.

.. code-block:: python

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

Buttons are *components*, the interactive elements of a message. Select menus are components as well.

Button
``````

.. code-block:: python

   interaction.Button(discord.ButtonStyle.success, "On", custom_id="light_on")

A :class:`Button` consists of a style, a label and a ``custom_id``.
The style determines the color of the button and should match its purpose.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Style
     - Purpose
   * - ``discord.ButtonStyle.primary`` (blue)
     - The main action of the message
   * - ``discord.ButtonStyle.secondary`` (gray)
     - Secondary actions
   * - ``discord.ButtonStyle.success`` (green)
     - Confirming or completing an action
   * - ``discord.ButtonStyle.danger`` (red)
     - Irreversible actions such as deleting
   * - ``discord.ButtonStyle.link``
     - Opening a URL

.. photo:: buttons-styles

   The five button styles, in the order of the table

A link button takes a ``url`` instead of a ``custom_id``. Clicking it does not send an event to the bot.

.. code-block:: python

   interaction.Button(discord.ButtonStyle.link, "Website", url="https://discord.com")

ActionRow
`````````

An :class:`ActionRow` arranges up to five buttons in one row.
The argument ``components`` of ``ctx.send()`` takes a list, and each item of the list is displayed on its own line below the content.
Without an ``ActionRow``, the buttons are displayed below each other.

Handling clicks
---------------

Define a handler for each button below the command.

.. code-block:: python

   @interaction.detect_component(custom_id="light_on")
   async def light_on(ctx: interaction.ComponentsContext):
       await ctx.update("The light is on.")


   @interaction.detect_component(custom_id="light_off")
   async def light_off(ctx: interaction.ComponentsContext):
       await ctx.update("The light is off.")

Register the command and both handlers above ``client.run()``.

.. code-block:: python

   client.add_interaction_command(light)
   client.add_detect_component(light_on)
   client.add_detect_component(light_off)

Handlers are defined and registered in the same way as commands.

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * -
     - Command
     - Button handler
   * - Decorator
     - :func:`@interaction.command <command>`
     - :func:`@interaction.detect_component <detect_component>`
   * - Identified by
     - Command name
     - ``custom_id``
   * - Type of ``ctx``
     - :class:`ApplicationContext`
     - :class:`ComponentsContext`
   * - Registered with
     - :meth:`Client.add_interaction_command`
     - :meth:`Client.add_detect_component`

custom_id
`````````

The ``custom_id`` is the identifier of a button. It is not displayed to users.
When a button is clicked, Discord sends its ``custom_id`` to the bot, and the client calls the handler with the same ``custom_id``.

* 1 to 100 characters.
* Must be unique within a message. Buttons of different messages can share a ``custom_id``.

Editing the message
```````````````````

:meth:`ctx.update() <ComponentsContext.update>` edits the message that contains the button.
Only the arguments that are passed are changed. The example passes only the content, so the buttons remain.

To send a new message and keep the original one, use ``ctx.send()``.

Running the bot
---------------

Restart the bot and run ``/light``. A message with the content "The light is off." and two buttons is sent.
Clicking **On** changes the content to "The light is on.", and clicking **Off** changes it back.

.. photo:: buttons-light

   The message sent by ``/light``

Notes
-----

* **Users**: Every user who can see the message can click its buttons. ``ctx.author`` in the handler is the user who clicked the button. To restrict the buttons to the user of the command, send the message with ``hidden=True``.
* **Response time**: The limit of 3 seconds described in :doc:`tutorial_responses` also applies to buttons. If the handler takes longer, call :meth:`ctx.defer_update() <ComponentsContext.defer_update>` first.
* **Restarting the bot**: Buttons of messages sent before a restart keep working, as the client finds the handler by the ``custom_id`` alone. If the ``custom_id`` is changed in the code, the buttons of older messages no longer have a handler.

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


   client.add_interaction_command(hello)
   client.add_interaction_command(whoami)
   client.add_interaction_command(fortune)
   client.add_interaction_command(lunch)
   client.add_interaction_command(roll)
   client.add_interaction_command(coffee)
   client.add_interaction_command(light)
   client.add_detect_component(light_on)
   client.add_detect_component(light_off)
   client.run(os.environ["DISCORD_TOKEN"])

Troubleshooting
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Symptom
     - Solution
   * - Discord displays that the interaction failed, and the terminal shows no error
     - No handler was found for the button. Check that the handler is registered with ``client.add_detect_component()`` and that the ``custom_id`` of the button and the decorator are identical. The ``custom_id`` is case-sensitive.
   * - ``AttributeError: 'DetectComponent' object has no attribute 'scope'``
     - The handler was registered with ``client.add_interaction_command()``. Use ``client.add_detect_component()``.
   * - ``DuplicateComponentError: ... The custom_id 'light_on' is already used by ...``
     - The ``custom_id`` is used twice in the message. Specify a different value for each button.
   * - ``ComponentFieldError: ... Button needs a custom_id unless it has the link or premium style.``
     - Specify a ``custom_id`` for the button.
   * - ``ComponentLimitError: ... ActionRow has 6 components; the limit is 5.``
     - Move the remaining buttons to a second :class:`ActionRow` and add both to the ``components`` list.
   * - ``TypeError: 'ActionRow' object is not iterable``
     - ``components`` must be a list, even for a single row: ``components=[buttons]``.

Next steps
----------

:doc:`tutorial_select_menus` describes menus in which users select from a list, such as the members of the server.
