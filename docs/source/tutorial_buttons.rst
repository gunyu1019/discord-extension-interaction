Using buttons
=============

.. currentmodule:: discord.ext.interaction

In this chapter you send a message with buttons, and the bot reacts when someone presses one.
The command ``/light`` shows a light with the buttons **On** and **Off**. Pressing them changes the text of the message.

The code
--------

Put the new command below ``coffee``.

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

Each button gets its own function. Put both of them below the command.

.. code-block:: python

   @interaction.detect_component(custom_id="light_on")
   async def light_on(ctx: interaction.ComponentsContext):
       await ctx.update("The light is on.")


   @interaction.detect_component(custom_id="light_off")
   async def light_off(ctx: interaction.ComponentsContext):
       await ctx.update("The light is off.")

Add all three to the client, right above ``client.run()``.

.. code-block:: python

   client.add_interaction_command(light)
   client.add_detect_component(light_on)
   client.add_detect_component(light_off)

Run it
------

Restart the bot and use ``/light``.
The bot sends "The light is off." with a green button **On** and a red button **Off** below the text.

.. photo:: buttons-light

   The light with its two buttons

Press **On**. The text of the same message changes to "The light is on.", and the buttons stay.
Press **Off** to change it back.

How it works
------------

The buttons
```````````

.. code-block:: python

   interaction.Button(discord.ButtonStyle.success, "On", custom_id="light_on")

Buttons are *components*. These are the parts of a message that users can press or choose from.
The menus of the next chapter are components as well.

A :class:`Button` has a style, a text and a ``custom_id``. The style sets the color and tells users what to expect.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Style
     - What it is for
   * - ``discord.ButtonStyle.primary`` (blue)
     - The most important action of the message
   * - ``discord.ButtonStyle.secondary`` (gray)
     - Other actions
   * - ``discord.ButtonStyle.success`` (green)
     - Confirming or completing something
   * - ``discord.ButtonStyle.danger`` (red)
     - Actions that can not be undone, such as deleting
   * - ``discord.ButtonStyle.link``
     - Opening a website

.. photo:: buttons-styles

   The five styles in the order of the table

A link button has a ``url`` instead of a ``custom_id``. The bot is not told when someone presses it.

.. code-block:: python

   interaction.Button(discord.ButtonStyle.link, "Website", url="https://discord.com")

The ``custom_id``
`````````````````

The ``custom_id`` is the name that you give to a button, so that the bot can tell your buttons apart.
Users do not see it. They see the text "On", and the bot sees ``light_on``.

1. ``/light`` sends the message. Each button in it has its ``custom_id``.
2. Someone presses **On**.
3. Discord tells the bot that the button with the ``custom_id`` ``light_on`` was pressed.
4. The client calls the function that you made for ``light_on``.

You can choose any text with 1 to 100 characters.
Two buttons of the same message can not have the same ``custom_id``, but buttons of different messages can.
That is why two functions are enough, however often someone uses ``/light``.

Rows
````

The argument ``components`` of ``ctx.send()`` is a list, and each entry gets its own line below the text.
An :class:`ActionRow` is one entry that holds up to five buttons, so they are side by side.
Without it, **On** and **Off** would be below each other.

The functions for the buttons
`````````````````````````````

They work like commands: a decorator says what the function is for, and a line at the end of the file adds it to the bot.

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * -
     - Command
     - Button
   * - Decorator
     - :func:`@interaction.command <command>`
     - :func:`@interaction.detect_component <detect_component>`
   * - Found by
     - The name of the command
     - The ``custom_id``
   * - ``ctx``
     - :class:`ApplicationContext`
     - :class:`ComponentsContext`
   * - Added with
     - :meth:`Client.add_interaction_command`
     - :meth:`Client.add_detect_component`

Changing the message
````````````````````

:meth:`ctx.update() <ComponentsContext.update>` changes the message that has the button.
``ctx.send()`` works here as well, but it sends a new message and leaves the old one as it is.

Only what you pass changes. The example passes a new text and no ``components``, so the buttons stay.

The 3 seconds from :doc:`tutorial_responses` count here too.
If you need longer, call :meth:`ctx.defer_update() <ComponentsContext.defer_update>` first.

Who can press the buttons
-------------------------

Everyone who sees the message can press its buttons, not only the person who used ``/light``.
In the function of a button, ``ctx.author`` is whoever pressed it.

If the buttons are only for the user of the command, send the message with ``hidden=True``. Nobody else sees it then.

Buttons after a restart
-----------------------

Restart the bot and press a button of a message that was sent before. It still works.

The bot does not remember its messages. Discord sends the ``custom_id`` every time, and that is all the client needs to find the function.
If you change a ``custom_id`` in your code, the buttons of older messages still have the old one, and nothing answers them any more.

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

Common mistakes
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What you see
     - What to do
   * - Discord shows that the interaction failed, and there is no error in the terminal
     - No function was found for the button. Check that the code calls ``client.add_detect_component()`` for it, and that the ``custom_id`` is written the same way in the button and in the decorator, including capital letters.
   * - ``AttributeError: 'DetectComponent' object has no attribute 'scope'``
     - The function of a button was added with ``client.add_interaction_command()``. Use ``client.add_detect_component()``.
   * - ``DuplicateComponentError: ... The custom_id 'light_on' is already used by ...``
     - Two buttons of the message have the same ``custom_id``. Change one of them.
   * - ``ComponentFieldError: ... Button needs a custom_id unless it has the link or premium style.``
     - Give the button a ``custom_id``.
   * - ``ComponentLimitError: ... ActionRow has 6 components; the limit is 5.``
     - Put the other buttons into a second :class:`ActionRow`, and both rows into the list of ``components``.
   * - ``TypeError: 'ActionRow' object is not iterable``
     - The square brackets are missing. Write ``components=[buttons]``, even for a single row.

Next chapter
------------

Two buttons are enough for a light. But what if users should choose one of all the members of your server?
In :doc:`tutorial_select_menus` they choose from a menu.
