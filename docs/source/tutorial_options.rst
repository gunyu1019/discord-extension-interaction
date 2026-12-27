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

``choices`` restricts the values of an option to a list. Up to 25 choices can be specified.
A :class:`CommandOptionChoice` consists of the name displayed to the user and the value passed to the function.
If the user selects "Small", ``size`` is ``"small"``.

The type of the values must match the type hint of the parameter: ``str`` values for ``str``, integers for ``int``.

Restart the bot and run ``/coffee``. Both options are required, as they have no default value.
After a member and a size are selected, the bot responds with, for example, "@Alex, here is a large coffee for you."

.. photo:: options-choices

   The choices of the ``size`` option

``member.mention`` is the mention of the member, such as ``<@1234>``.
In a message it is displayed as "@Alex", and the member is notified.

.. note::

   Changes to options are applied to Discord when the bot starts.
   Restart the bot after changing a type, a description or a choice. If the previous options are still displayed, reload Discord with :kbd:`Ctrl+R`.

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

Troubleshooting
---------------

If an error occurs during the synchronization, the bot starts, but ``Failed to create command`` or ``Failed to edit command`` is printed in the terminal.
The command is then not registered or not updated on Discord. Other commands are not affected.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Symptom
     - Solution
   * - ``Failed to create command "roll": option type invalid: option 'sides' ... has no type.``
     - The parameter has no type hint. Specify a type, such as ``sides: int``.
   * - ``Failed to create command "roll": ... options['Sides'].name must be in lowercase``
     - The name of the parameter contains an uppercase letter. Change it to lowercase in the function and in ``@interaction.option``.
   * - ``Failed to create command "coffee": ... options['size'].choices may have 25 entries, not 26.``
     - Reduce the number of choices to 25 or fewer. For longer lists, use autocomplete (:doc:`guide_autocomplete`).
   * - ``Failed to create command "coffee": 'str' object has no attribute 'to_dict'``
     - ``choices`` contains strings, such as ``choices=["small", "large"]``. Use ``interaction.CommandOptionChoice`` for each choice.
   * - ``TypeError: min_value and max_value of option 'sides' ... can only be used with int and float``
     - ``min_value`` and ``max_value`` are only available for options of the types ``int`` and ``float``.
   * - ``TypeError: There is no parameter for the options 'size' of function 'coffee'``
     - The function has no parameter for the option. Add the parameter. The error also occurs if ``ctx`` is missing.
   * - Discord displays the option as ``side`` although the parameter is ``sides``
     - The ``name`` of ``@interaction.option`` does not match the parameter. If no parameter matches, the option is assigned to the first remaining parameter, so no error occurs.

Next steps
----------

:doc:`tutorial_buttons` describes messages with buttons.
