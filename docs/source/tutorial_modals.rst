Asking with a modal
===================

.. currentmodule:: discord.ext.interaction

In this chapter you open a *modal*, a window with inputs that appears on top of Discord.
The command ``/feedback`` asks for a title and details, thanks the user and shows the text in your terminal.

Options are good for short values, such as a number or a member.
A modal is better for longer texts, and for several questions at once.

The code
--------

Add these two functions to ``bot.py``, above the lines that begin with ``client.add_``.
There is nothing new to import.

.. code-block:: python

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

Then add both to the bot, above ``client.run()``.

.. code-block:: python

   client.add_interaction_command(feedback)
   client.add_detect_modal(feedback_form)

Run it
------

Restart the bot and use ``/feedback``.
A window with the title "Feedback" opens. It has a small input for the title and a larger one for the details.

.. photo:: modals-feedback

   The modal of ``/feedback``

Fill in both and submit the modal.
The bot answers "Thank you for your feedback: ..." with your title, and only you can see it.
The whole text is in the terminal.

.. code-block:: text

   alex: A channel for music / We could share our playlists there.

Now use the command again and leave the details empty. This works as well.
Without a title, however, the modal can not be submitted.

How it works
------------

Opening the modal
`````````````````

:meth:`ctx.modal() <ApplicationContext.modal>` takes three things: a ``custom_id``, the title of the window, and a list with 1 to 5 components.

Opening the modal is the response to the command.
It has to be the first one, so there can be no ``ctx.send()`` or ``ctx.defer()`` before it.

The function does not wait for the user. It is finished as soon as the modal is open.
What the user enters arrives in another function, as with a button.

The inputs
``````````

.. code-block:: python

   interaction.Label(
       interaction.TextInput(
           "content", style=discord.TextStyle.paragraph, required=False
       ),
       label="Details",
       description="You can leave this empty.",
   )

A :class:`TextInput` is only the box to write in.
The :class:`Label` around it has the texts that the user sees: a title, and a description if you want one.
Every input needs a label of its own.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Argument of ``TextInput``
     - What it does
   * - ``"content"``
     - The ``custom_id`` of the input. The user does not see it.
   * - ``style=discord.TextStyle.short``
     - The input has a single line.
   * - ``style=discord.TextStyle.paragraph``
     - The input has several lines.
   * - ``max_length=50``
     - The user can enter at most 50 characters. The highest limit is 4000.
   * - ``required=False``
     - The input can stay empty. Without this argument, the user has to enter something.

A label can also hold other inputs: choices, checkboxes, files, colors and select menus.
The :doc:`guide <guide_modals>` shows how to use them, and the :doc:`reference <api_modals>` lists all of them.

Receiving the answers
`````````````````````

.. code-block:: python

   @interaction.detect_modal(custom_id="feedback_form")
   async def feedback_form(ctx: interaction.ModalSubmitContext):
       title = ctx.get_component("title").value

:func:`@interaction.detect_modal <detect_modal>` works like ``detect_component``, but for modals.
The function runs when a modal with this ``custom_id`` is submitted, and :meth:`Client.add_detect_modal` adds it to the bot.
If the user closes the window without submitting, it does not run.

There are two kinds of ``custom_id`` here.

.. list-table::
   :header-rows: 1
   :widths: 30 30 40

   * - ``custom_id``
     - What it belongs to
     - Where you use it again
   * - ``"feedback_form"``
     - The modal
     - In ``detect_modal``, to receive the modal
   * - ``"title"``, ``"content"``
     - One input
     - In ``ctx.get_component()``, to get this input

:meth:`ctx.get_component() <ModalSubmitContext.get_component>` returns the input, and its ``value`` is the text that the user entered.
For an input that was left empty, this is an empty text. ``if content:`` tells you whether there is something in it.

``print()`` shows the text in your terminal. A real bot would store it, or send it to a channel.

Responding to the modal
```````````````````````

The submission needs a response of its own, or Discord shows an error to the user.
The 3 seconds for it begin when the modal is submitted, so the user can take their time to write.

``ctx.send()`` and ``ctx.defer()`` work as in a command.
There is one exception: you can not respond to a modal with another modal.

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
   client.run(os.environ["DISCORD_TOKEN"])

Common mistakes
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What you see
     - What to do
   * - Discord shows an error after submitting, and nothing appears in the terminal
     - No function received the modal. Add it with ``client.add_detect_modal()``, not with ``client.add_detect_component()``. The ``custom_id`` has to be the same in ``ctx.modal()`` and ``detect_modal``.
   * - ``ComponentPlacementError: ... Put it into a Label.``
     - There is an input without a label. Put ``interaction.Label(..., label="...")`` around it.
   * - ``RuntimeError: This interaction has already been deferred.``
     - Remove the ``ctx.defer()`` before ``ctx.modal()``. If something takes long, do it in the function that receives the modal.
   * - ``AttributeError: 'NoneType' object has no attribute 'value'``
     - The modal has no input with the ``custom_id`` in ``ctx.get_component()``. Compare it with the one in ``TextInput``.
   * - ``ComponentLimitError: ... the limit is 45.``
     - The title of the modal or of a label is too long. Shorten it to 45 characters. For a longer text, a label has a ``description`` with up to 100 characters.
   * - ``ComponentLimitError: ... The modal has 6 components; 1 to 5 are allowed.``
     - Remove an input, or ask the remaining questions with another command.
   * - ``DuplicateComponentError: ... is already used by ...``
     - Two inputs have the same ``custom_id``. Give each one its own.

Next chapter
------------

So far, everyone in the server can use all of your commands. What if a command deletes messages?
In :doc:`tutorial_permissions` you decide who may use it.
