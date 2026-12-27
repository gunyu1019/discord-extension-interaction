Using select menus
==================

.. currentmodule:: discord.ext.interaction

Adds select menus to a message and processes the selected values.
The example adds ``/praise``, which handles the selection in a separate handler, and ``/order``, which waits for the selection inside the command.

Sending a select menu
---------------------

Add the command and the handler of its menu below ``light_off``.

.. code-block:: python

   @interaction.command(description="Praise a member")
   async def praise(ctx: interaction.ApplicationContext):
       menu = interaction.UserSelection("praise_member", placeholder="Choose a member")
       await ctx.send("Who did a good job?", components=[menu], hidden=True)


   @interaction.detect_component(custom_id="praise_member")
   async def praise_member(ctx: interaction.ComponentsContext):
       member = ctx.resolved_values[0]
       await ctx.send(f"Well done, {member.mention}!")

Register both above ``client.run()``.

.. code-block:: python

   client.add_interaction_command(praise)
   client.add_detect_component(praise_member)

A *select menu* is a component in which users select one or more items from a list.
The first argument is the ``custom_id``, which has the same role as for buttons. ``placeholder`` is the text displayed while nothing is selected.

There are five types of select menus. The options of a :class:`Selection` are defined in the code, the lists of the other types are provided by Discord.

.. list-table::
   :header-rows: 1
   :widths: 30 35 35

   * - Class
     - Items
     - Type of ``ctx.resolved_values``
   * - :class:`Selection`
     - Options defined in the code, up to 25
     - ``str``, same as ``ctx.values``
   * - :class:`UserSelection`
     - Users
     - :class:`discord.Member`
   * - :class:`RoleSelection`
     - Roles
     - :class:`discord.Role`
   * - :class:`MentionableSelection`
     - Users and roles
     - :class:`discord.Member` or :class:`discord.Role`
   * - :class:`ChannelSelection`
     - Channels
     - Channel objects such as :class:`discord.TextChannel`

A select menu always takes up a whole row, so an :class:`ActionRow` is not required.

Getting the selected values
```````````````````````````

* ``ctx.values`` - A list of strings. For a menu of members, it contains the IDs of the selected members.
* ``ctx.resolved_values`` - A list of objects. For a menu of members, it contains :class:`discord.Member` objects, so ``member.mention`` can be used directly.

By default, one item can be selected, which is the first element of the list (``[0]``).
To allow multiple selections, specify ``max_values``. For example, ``max_values=3`` allows up to three members.

Running the command
```````````````````

Restart the bot and run ``/praise``. A message with the menu is displayed only to the user of the command.
After a member is selected, the message "Well done" with the mention of the member is sent to the channel.

.. photo:: select-menus-praise

   The menu of ``/praise``

``praise_member`` responds with ``ctx.send()`` to send a new message that is visible to everyone.
``ctx.update()`` would edit the message with the menu, which is displayed only to the user of the command.

Waiting for a selection in the command
--------------------------------------

:meth:`Client.wait_for_component` waits for a selection inside the function of the command.
Add ``/order`` below ``praise_member`` and register it. A handler with ``detect_component`` is not required.

.. code-block:: python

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


   client.add_interaction_command(order)

SelectOption
````````````

.. code-block:: python

   interaction.SelectOption("Green tea", "green tea")

A :class:`SelectOption` consists of the label displayed to the user and the value that is included in ``selected.values``.
The label and the value can be different.

wait_for_component
``````````````````

.. code-block:: python

   selected = await client.wait_for_component("drink", check=check, timeout=30)

The function waits until a component with the ``custom_id`` ``drink`` is used, and then continues with the next line.
The return value ``selected`` is the context of the selection, a :class:`ComponentsContext`.

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * -
     - ``detect_component``
     - ``wait_for_component``
   * - Variables of the command
     - Not accessible
     - Accessible
   * - After a restart
     - Messages sent before remain usable
     - Messages sent before no longer respond
   * - Suitable for
     - Messages that remain in the channel, such as ``/light``
     - One-time questions, such as ``/order``

Checking the user
`````````````````

The menu can be used by everyone in the channel, and each use of ``/order`` sends a menu with the same ``custom_id``.
``check`` specifies the condition for a selection to be accepted. If it returns ``False``, the function keeps waiting.

1. ``selected.message.id == message.id`` - Checks that the selection was made in the menu of this command. ``ctx.send()`` returns the sent message.
2. ``selected.author == ctx.author`` - Checks that the selection was made by the user of the command.

``check`` must be a regular function without ``async``, and is passed without parentheses (``check=check``).
Defining it inside the command gives it access to ``message`` and ``ctx``.

If another user uses the menu, no response is sent and Discord displays that the interaction failed.
To respond in this case, see :doc:`tutorial_errors`.

Setting a timeout
`````````````````

``timeout`` specifies the maximum time to wait in seconds. If it is exceeded, ``asyncio.TimeoutError`` is raised.
Without a ``timeout``, the function waits until the bot is stopped.

In the example, :meth:`ctx.edit() <InteractionContext.edit>` edits the response of the command, and ``components=[]`` removes the menu.
``ctx.edit()`` is only available for 15 minutes, so ``timeout`` must be shorter than that.

Responding to the selection
```````````````````````````

Like a button click, a selection requires a response within 3 seconds.
``ctx`` is the context of the command, which has already been responded to. Respond with the context of the selection instead, such as ``selected.update()``.

Running the command
```````````````````

Restart the bot, run ``/order`` and select **Green tea**. The content changes to "One green tea, please!" and the menu is removed.
If nothing is selected for 30 seconds, the content changes to "You did not order anything."

.. photo:: select-menus-order

   The menu of ``/order``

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
   client.run(os.environ["DISCORD_TOKEN"])

Troubleshooting
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Symptom
     - Solution
   * - The bot responds, but Discord displays that the interaction failed
     - The selection was responded to with ``ctx.send()`` or ``ctx.edit()``. Use ``selected.update()`` or ``selected.send()``.
   * - ``TypeError: check must not be a coroutine function.``
     - Remove ``async`` before ``def check``.
   * - ``AttributeError: 'coroutine' object has no attribute 'update'``
     - ``await`` is missing before ``client.wait_for_component()``.
   * - ``TimeoutError`` is raised and the menu remains
     - Nothing was selected within the ``timeout``. Handle the exception with ``except asyncio.TimeoutError``.
   * - The content changes, but the menu remains
     - ``components=[]`` is missing in ``ctx.edit()`` or ``selected.update()``.
   * - ``selected.values == "coffee"`` is always ``False``
     - ``selected.values`` is a list. Compare its first element, ``selected.values[0]``.
   * - ``ComponentLimitError: ... Selection has 26 options; the limit is 25.``
     - Reduce the options to 25 or fewer, or split them into multiple menus.

Next steps
----------

:doc:`tutorial_modals` describes modals, in which users enter text.
