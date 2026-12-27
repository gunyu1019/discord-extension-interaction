Adding options
==============

.. currentmodule:: discord.ext.interaction

In this chapter your commands ask the user for values.
With ``/roll`` the user rolls a die and chooses how many sides it has, and with ``/coffee`` the user buys another member a coffee.

The code
--------

Start with ``/roll``.
Put the function below ``lunch``, and the last line below the other ``client.add_interaction_command()`` lines.

.. code-block:: python

   @interaction.command(description="Roll a die")
   @interaction.option(
       name="sides", description="Number of sides", min_value=2, max_value=100
   )
   async def roll(ctx: interaction.ApplicationContext, sides: int = 6):
       await ctx.send(f"You rolled {random.randint(1, sides)}.")


   client.add_interaction_command(roll)

Run it
------

Restart the bot, type ``/roll`` in your server and choose the command.
Discord shows that it has an option called ``sides``. Try three things.

1. Enter ``20`` for ``sides``. The bot answers with a number from 1 to 20, for example "You rolled 14."
2. Leave ``sides`` out. Now the number is from 1 to 6.
3. Enter ``1``, or a word. Discord refuses the value and does not send the command.

.. photo:: options-roll

   The option ``sides``, and a value that Discord refuses

How it works
------------

Options are parameters
``````````````````````

An *option* is a value that the user fills in after the name of the command.
In your code, every parameter after ``ctx`` is an option, so ``roll`` has one with the name ``sides``.

When the client calls the function, ``sides`` is what the user entered.
``random.randint(1, sides)`` then picks a whole number from 1 to ``sides``.

Type hints
``````````

Normally, a type hint like ``int`` has no effect when a program runs.
Here it has one: the package reads it and tells Discord the type of the option.

Discord then shows an input that fits the type, and refuses wrong values before your function runs.
That is why ``roll`` does not check or convert anything. ``sides`` is always an ``int``.

.. list-table::
   :header-rows: 1
   :widths: 28 32 40

   * - Type hint
     - What the user enters
     - What the function receives
   * - ``str``
     - A text
     - The text
   * - ``int``
     - A whole number
     - The number
   * - ``float``
     - A number, also with decimals
     - The number as a ``float``, so ``3.0`` for 3
   * - ``bool``
     - True or False
     - ``True`` or ``False``
   * - ``discord.Member``
     - A user from a list
     - A :class:`discord.Member`, or a :class:`discord.User` if the user is not in the server
   * - ``discord.TextChannel``
     - A text channel from a list
     - A :class:`discord.TextChannel`
   * - ``discord.Role``
     - A role from a list
     - A :class:`discord.Role`
   * - ``discord.Attachment``
     - A file to upload
     - A :class:`discord.Attachment`

The guide :doc:`guide_options` shows all types, such as those of the other channels.

Default values
``````````````

A default value makes an option optional.
With ``sides: int = 6``, the user can leave the option out, and ``sides`` is 6 then.
With ``sides: int``, Discord does not send the command until the option is filled in.

Description and limits
``````````````````````

.. code-block:: python

   @interaction.option(
       name="sides", description="Number of sides", min_value=2, max_value=100
   )
   async def roll(ctx: interaction.ApplicationContext, sides: int = 6):
       await ctx.send(f"You rolled {random.randint(1, sides)}.")

The decorator :func:`@interaction.option <option>` adds details to the parameter that has the same ``name``.

``description`` tells the user what the option is for.
``min_value`` and ``max_value`` are the smallest and the largest number that Discord accepts.

Without the decorator, ``sides`` is still an option, but with the description "No description." and without limits.
A user could enter ``0`` then, and ``random.randint(1, 0)`` is an error.

Write ``@interaction.command`` in the first line, and ``@interaction.option`` between it and the function.

Offer choices
-------------

``/coffee`` has two options, so it has two ``@interaction.option`` decorators.
Add it below ``roll`` in the same way.

.. code-block:: python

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


   client.add_interaction_command(coffee)

Restart the bot and use ``/coffee``. Both options are required, because they have no default value.
Choose a member and a size, and the bot answers, for example, "@Alex, here is a large coffee for you."

.. photo:: options-choices

   The choices for ``size``

With ``choices``, the user can not enter a value of their own, only pick one from a list. An option can have up to 25 choices.
Each :class:`CommandOptionChoice` has a name for the user and a value for your code.
If the user picks "Small", ``size`` is ``"small"``.

The values have to fit the type hint. ``size`` is a ``str``, so they are texts. For an ``int``, they are numbers.

Mentions
````````

``member`` is the member that the user has chosen, and has a ``display_name`` like ``ctx.author``.
``member.mention`` is a text such as ``<@1234>``. Discord shows it as "@Alex" in the message and notifies the member.

When you change an option
`````````````````````````

Options belong to the command that Discord has stored. A changed type, description or choice is sent when the bot starts.
Restart the bot after every change, and reload Discord with :kbd:`Ctrl+R` if it still shows the old version.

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


   client.add_interaction_command(hello)
   client.add_interaction_command(whoami)
   client.add_interaction_command(fortune)
   client.add_interaction_command(lunch)
   client.add_interaction_command(roll)
   client.add_interaction_command(coffee)
   client.run(os.environ["DISCORD_TOKEN"])

Common mistakes
---------------

Some of these mistakes stop the program at the start.
The others are found during the synchronization. The bot goes online, but the terminal shows ``Failed to create command`` or ``Failed to edit command``.
That command is then missing in Discord, or still the old version. The other commands work.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - What you see
     - What to do
   * - ``Failed to create command "roll": option type invalid: option 'sides' ... has no type.``
     - The type hint of the parameter is missing. Write ``sides: int``.
   * - ``Failed to create command "roll": ... options['Sides'].name must be in lowercase``
     - The parameter has a capital letter. Write it in lowercase, also in ``@interaction.option``.
   * - ``Failed to create command "coffee": ... options['size'].choices may have 25 entries, not 26.``
     - Remove some choices. For longer lists, the bot can suggest values while the user types. See :doc:`guide_autocomplete`.
   * - ``Failed to create command "coffee": 'str' object has no attribute 'to_dict'``
     - ``choices`` has texts in it, like ``choices=["small", "large"]``. Every choice has to be an ``interaction.CommandOptionChoice``.
   * - ``TypeError: min_value and max_value of option 'sides' ... can only be used with int and float``
     - The type hint is something else, such as ``str``. Limits only exist for numbers.
   * - ``TypeError: There is no parameter for the options 'size' of function 'coffee'``
     - The function has no parameter for this option. Add it. The message also appears if the parameter ``ctx`` is missing.
   * - Discord shows the option as ``side``, but the parameter is ``sides``
     - The ``name`` in ``@interaction.option`` is misspelled. There is no error, because the option goes to the first parameter that is left.

Next chapter
------------

So far, the user can only type commands. In :doc:`tutorial_buttons` your bot sends a message with buttons, and clicking them turns a light on and off.
