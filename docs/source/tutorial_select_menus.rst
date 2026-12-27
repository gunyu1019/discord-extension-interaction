Using select menus
==================

.. currentmodule:: discord.ext.interaction

In this chapter you add two commands that let the user choose from a menu.
With ``/praise`` the user chooses a member, and the bot praises that member in the channel.
With ``/order`` the user chooses a drink, and the command itself waits for the choice.

The code
--------

Start with ``/praise``. Put the command and the function for its menu below ``light_off``.

.. code-block:: python

   @interaction.command(description="Praise a member")
   async def praise(ctx: interaction.ApplicationContext):
       menu = interaction.UserSelection("praise_member", placeholder="Choose a member")
       await ctx.send("Who did a good job?", components=[menu], hidden=True)


   @interaction.detect_component(custom_id="praise_member")
   async def praise_member(ctx: interaction.ComponentsContext):
       member = ctx.resolved_values[0]
       await ctx.send(f"Well done, {member.mention}!")

Add both to the client, right above ``client.run()``.

.. code-block:: python

   client.add_interaction_command(praise)
   client.add_detect_component(praise_member)

Run it
------

Restart the bot and use ``/praise``.
The bot asks "Who did a good job?", and below the text is a menu with the words "Choose a member". Only you see this message.

Open the menu and choose a member, for example yourself.
The bot sends "Well done" with the name of the member. This is a new message, and everyone in the channel sees it.

.. photo:: select-menus-praise

   The open menu of ``/praise``

How it works
------------

The menu
````````

A *select menu* is a component that lets users choose from a list.
Like a button, it has a ``custom_id``, which is the first argument here.
The ``placeholder`` is what the menu shows as long as nothing is chosen.

There are five kinds of menus. You write the list of a :class:`Selection`, and Discord fills the others.

.. list-table::
   :header-rows: 1
   :widths: 30 35 35

   * - Menu
     - What users choose from
     - What ``ctx.resolved_values`` has
   * - :class:`Selection`
     - Your own options, at most 25
     - The strings of ``ctx.values``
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
     - The channel, such as a :class:`discord.TextChannel`

A menu always takes a whole line, so it needs no :class:`ActionRow`.

What the user has chosen
````````````````````````

``ctx.values`` is a list of strings. In a menu of members, these are the IDs of the chosen members.
``ctx.resolved_values`` has the members themselves, so ``praise_member`` can use ``member.mention``.

Both are lists, because a menu can allow more than one choice.
The limit is 1 if you do not change it, so there is one item, and ``[0]`` takes it.
With ``max_values=3`` in the menu, users can choose up to three members.

Two messages
````````````

Only the user of ``/praise`` needs the menu, so the command sends it with ``hidden=True``.
The praise is for everyone. That is why ``praise_member`` sends a new message with ``ctx.send()``, without ``hidden``.
``ctx.update()`` would change the hidden message instead, and nobody else would see the praise.

Wait for a choice in the command
--------------------------------

``/order`` asks a question and goes on with the answer in the same function.
Put it below ``praise_member``, and add it to the client. It needs no ``detect_component`` function.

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

Restart the bot, use ``/order`` and choose **Green tea**.
The text of the message changes to "One green tea, please!", and the menu disappears.

.. photo:: select-menus-order

   The menu of ``/order`` with its three drinks

Use the command again, but do not choose anything.
After 30 seconds, the message changes to "You did not order anything."

Your own options
````````````````

.. code-block:: python

   interaction.SelectOption("Green tea", "green tea")

A :class:`SelectOption` has a label, which the user sees, and a value, which the bot receives in ``selected.values``.
They can be the same. Here the value is in small letters, so that it fits into the bot's sentence.

Waiting
```````

.. code-block:: python

   selected = await client.wait_for_component("drink", check=check, timeout=30)

At :meth:`Client.wait_for_component`, the function waits until someone uses a component with the ``custom_id`` ``drink``.
Then it continues, and all of its variables are still there.
``selected`` is a new context, the one of the choice. It is the same kind as the ``ctx`` of a ``detect_component`` function.

You know two ways to receive a component now.

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * -
     - ``detect_component``
     - ``wait_for_component``
   * - Variables of the command
     - Not available
     - Available
   * - After a restart
     - Still answers old messages
     - Nobody waits any more
   * - Good for
     - Messages that stay in the channel, like the one of ``/light``
     - A question to one user, like the one of ``/order``

Whose choice counts
```````````````````

Everyone in the channel sees the menu, and the menu of every ``/order`` has the same ``custom_id``.
Without ``check``, the function would continue with whoever chooses first, even in the menu of another ``/order``.

The client calls ``check`` when someone chooses a drink. With ``True`` the function continues, with ``False`` it keeps waiting.

1. ``selected.message.id == message.id``: the choice comes from the menu of this ``/order``. ``message`` is the message with the menu, because ``ctx.send()`` returns what it has sent.
2. ``selected.author == ctx.author``: the choice comes from the user of the command.

``check`` is an ordinary function without ``async``. It is defined inside of the command, so that it can use ``message`` and ``ctx``.
Write ``check=check`` without parentheses, because the client calls the function, not you.

If someone else chooses a drink, nothing answers, and Discord tells that person that the interaction failed.
In :doc:`tutorial_errors` you add an answer for that.

If nobody chooses
`````````````````

Some users never choose. Without a ``timeout``, the function would wait for them until the bot stops.
After 30 seconds, ``wait_for_component`` raises ``asyncio.TimeoutError`` instead, and ``except`` catches it.

:meth:`ctx.edit() <InteractionContext.edit>` changes the answer of the command.
``components=[]`` removes the menu, because nobody waits for a choice any more.
Keep the ``timeout`` below 15 minutes. ``ctx.edit()`` does not work after that time.

Answering the choice
````````````````````

Discord waits for a response to the choice, as it does for a button.
``ctx`` can not give it, because it belongs to the command, which has its answer already.
``selected`` belongs to the choice, so the last line of the command uses ``selected.update()``.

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

Common mistakes
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What you see
     - What to do
   * - The bot answers, but Discord shows that the interaction failed
     - The code uses ``ctx.send()`` or ``ctx.edit()`` after the choice. Use ``selected.update()`` or ``selected.send()``.
   * - ``TypeError: check must not be a coroutine function.``
     - Remove the ``async`` before ``def check``.
   * - ``AttributeError: 'coroutine' object has no attribute 'update'``
     - The ``await`` before ``client.wait_for_component()`` is missing.
   * - ``TimeoutError``, and the menu is still there
     - Nobody has chosen in time. Catch the error with ``except asyncio.TimeoutError``.
   * - The text changes, but the menu is still there
     - ``components=[]`` is missing in ``ctx.edit()`` or ``selected.update()``.
   * - ``selected.values == "coffee"`` is never ``True``
     - ``selected.values`` is a list. Compare its first item, ``selected.values[0]``.
   * - ``ComponentLimitError: ... Selection has 26 options; the limit is 25.``
     - Remove some options, or split them into two menus.

Next chapter
------------

A menu only offers what is on its list. What if users should write something in their own words?
In :doc:`tutorial_modals` the bot opens a window with text fields for that.
