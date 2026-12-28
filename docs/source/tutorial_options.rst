Adding options
==============

.. currentmodule:: discord.ext.interaction

Adds options to commands to take values from the user.
The example adds ``/roll``, which rolls a die with a given number of sides, and ``/coffee``, which takes a member and a size.

Defining an option
------------------

Add the command below ``lunch``, and register it below the existing ``client.add_interaction_command()`` calls.

.. code-block:: python

   @interaction.command(description="Roll a die")
   @interaction.option(
       name="sides", description="Number of sides", min_value=2, max_value=100
   )
   async def roll(ctx: interaction.ApplicationContext, sides: int = 6):
       await ctx.send(f"You rolled {random.randint(1, sides)}.")


   client.add_interaction_command(roll)

An *option* is a value that the user enters after the name of the command.
Each parameter of the function after ``ctx`` is an option, and receives the entered value when the function is called.
In the example, the command ``roll`` has the option ``sides``.

Type of an option
`````````````````

The type of an option is determined by the type hint of the parameter.
Discord displays an input field for the type and validates the value before the function is called, so the function does not need to check or convert it.

.. list-table::
   :header-rows: 1
   :widths: 28 32 40

   * - Type hint
     - Input
     - Value passed to the function
   * - ``str``
     - Text
     - ``str``
   * - ``int``
     - Integer
     - ``int``
   * - ``float``
     - Number, including decimals
     - ``float``. ``3.0`` for the input 3
   * - ``bool``
     - True or False
     - ``bool``
   * - ``discord.Member``
     - User
     - :class:`discord.Member`, or :class:`discord.User` if the user is not in the server
   * - ``discord.TextChannel``
     - Text channel
     - :class:`discord.TextChannel`
   * - ``discord.Role``
     - Role
     - :class:`discord.Role`
   * - ``discord.Attachment``
     - File upload
     - :class:`discord.Attachment`

For all supported types, see :doc:`guide_options`.

Default value
`````````````

A parameter with a default value defines an optional option.
With ``sides: int = 6``, ``sides`` is 6 if the user omits the option. With ``sides: int``, the command cannot be used without the option.

Description and range
`````````````````````

.. code-block:: python

   @interaction.option(
       name="sides", description="Number of sides", min_value=2, max_value=100
   )
   async def roll(ctx: interaction.ApplicationContext, sides: int = 6):
       await ctx.send(f"You rolled {random.randint(1, sides)}.")

The decorator :func:`@interaction.option <option>` specifies the details of the option with the same ``name`` as the parameter.
It must be placed between ``@interaction.command`` and the function.
If no parameter has this name, the option is assigned to the first remaining parameter without an error, and Discord displays the name specified in the decorator.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Property
     - Description
   * - ``description``
     - The description displayed to the user. If omitted, "No description." is displayed.
   * - ``min_value``, ``max_value``
     - The minimum and maximum of a number. If omitted, the range is not limited.

Without a minimum, a user could enter ``0``, and ``random.randint(1, 0)`` raises an error.

Running the command
```````````````````

Restart the bot and run ``/roll``.

* ``20`` for ``sides``: Responds with a number from 1 to 20, for example "You rolled 14."
* ``sides`` omitted: Responds with a number from 1 to 6
* ``1`` or text for ``sides``: Discord rejects the value, and the command is not sent

.. photo:: options-roll

   The ``sides`` option with a rejected value

Setting choices
---------------

Add ``/coffee`` below ``roll`` in the same way. It has two options, so ``@interaction.option`` is used twice.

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

``choices`` restricts the values of an option to a list. Up to 25 choices can be specified. For longer lists, use autocomplete (:doc:`guide_autocomplete`).
A :class:`CommandOptionChoice` consists of the name displayed to the user and the value passed to the function.
If the user selects "Small", ``size`` is ``"small"``.

The type of the values must match the type hint of the parameter: ``str`` values for ``str``, integers for ``int``.

.. warning::

   The choices cannot be specified as strings, such as ``choices=["small", "large"]``.
   In this case, the command is not registered, and ``'str' object has no attribute 'to_dict'`` is printed in the terminal.

Restart the bot and run ``/coffee``. Both options are required, as they have no default value.
After a member and a size are selected, the bot responds with, for example, "@Alex, here is a large coffee for you."

.. photo:: options-choices

   The choices of the ``size`` option

``member.mention`` is the mention of the member, such as ``<@1234>``.
In a message it is displayed as "@Alex", and the member is notified.

.. note::

   Changes to options are applied to Discord when the bot starts. If the previous options are still displayed, reload Discord with :kbd:`Ctrl+R`.

   If the synchronization of a command fails, the bot still starts, and ``Failed to create command`` or ``Failed to edit command`` is printed in the terminal with the cause.
   The command is then not registered or not updated on Discord. Other commands are not affected.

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
