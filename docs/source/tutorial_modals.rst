Using modals
============

.. currentmodule:: discord.ext.interaction

Opens a modal and processes the submitted values.
The ``/feedback`` command of this chapter takes a title and details, and prints them in the terminal.

A *modal* is a dialog with input components.
It is suitable for long texts and for multiple values at once, whereas options are suitable for short values.

Opening a modal
---------------

Add the command and the handler of the modal to ``bot.py``, above the ``client.add_...`` lines.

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

Register both above ``client.run()``.

.. code-block:: python

   client.add_interaction_command(feedback)
   client.add_detect_modal(feedback_form)

:meth:`ctx.modal() <ApplicationContext.modal>` takes a ``custom_id``, the title of the modal, and a list of 1 to 5 components.

* A modal must be opened as the first response to the command. ``ctx.send()`` or ``ctx.defer()`` cannot be called before it.
* ``ctx.modal()`` does not wait for the submission. The submitted values are passed to the handler of the modal.

Configuring inputs
``````````````````

.. code-block:: python

   interaction.Label(
       interaction.TextInput(
           "content", style=discord.TextStyle.paragraph, required=False
       ),
       label="Details",
       description="You can leave this empty.",
   )

:class:`TextInput` is a text field, and :class:`Label` displays a title and an optional description above it.
Each input component must be placed in its own ``Label``.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Argument of ``TextInput``
     - Description
   * - ``"content"``
     - The ``custom_id`` of the input. Not displayed to the user.
   * - ``style=discord.TextStyle.short``
     - Single-line input
   * - ``style=discord.TextStyle.paragraph``
     - Multi-line input
   * - ``max_length=50``
     - The maximum number of characters, up to 4000
   * - ``required=False``
     - Allows the input to be empty. By default, an input is required.

A ``Label`` can also contain select menus, checkboxes, radio buttons, file uploads and color pickers.
For details, see :doc:`guide_modals` and :doc:`api_modals`.

Handling the submission
-----------------------

.. code-block:: python

   @interaction.detect_modal(custom_id="feedback_form")
   async def feedback_form(ctx: interaction.ModalSubmitContext):
       title = ctx.get_component("title").value

:func:`@interaction.detect_modal <detect_modal>` defines the handler for a modal with the given ``custom_id``, and :meth:`Client.add_detect_modal` registers it.
The handler is not called if the user closes the modal without submitting it.

The ``custom_id`` of the modal and the ``custom_id`` of an input have different purposes.

.. list-table::
   :header-rows: 1
   :widths: 30 30 40

   * - ``custom_id``
     - Target
     - Purpose
   * - ``"feedback_form"``
     - Modal
     - Identifies the modal in ``detect_modal``
   * - ``"title"``, ``"content"``
     - Input
     - Identifies the input in ``ctx.get_component()``

:meth:`ctx.get_component() <ModalSubmitContext.get_component>` returns the submitted input, and its ``value`` is the entered text.
The ``value`` of an empty input is an empty string, which can be checked with ``if content:``.

The example prints the values with ``print()``. In production, store them or send them to a channel.

Responding to a modal
`````````````````````

A submission requires its own response within 3 seconds after the modal is submitted. The time for entering the text is not included.
``ctx.send()`` and ``ctx.defer()`` are used in the same way as in a command. A modal cannot be opened in response to a modal.

Running the bot
---------------

Restart the bot and run ``/feedback``. The modal "Feedback" opens with the inputs for the title and the details.

.. photo:: modals-feedback

   The modal of ``/feedback``

After the modal is submitted, "Thank you for your feedback: ..." is displayed only to the user, and the entered text is printed in the terminal.
The details can be omitted, the title is required.

.. code-block:: text

   alex: A channel for music / We could share our playlists there.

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

Troubleshooting
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Symptom
     - Solution
   * - Discord displays an error after the submission, and the terminal shows no error
     - No handler was found for the modal. Check that the handler is registered with ``client.add_detect_modal()`` and that the ``custom_id`` of ``ctx.modal()`` and ``detect_modal`` are identical.
   * - ``ComponentPlacementError: ... Put it into a Label.``
     - An input component is not placed in a ``Label``. Use ``interaction.Label(..., label="...")``.
   * - ``RuntimeError: This interaction has already been deferred.``
     - Remove ``ctx.defer()`` before ``ctx.modal()``. Perform long operations in the handler of the modal.
   * - ``AttributeError: 'NoneType' object has no attribute 'value'``
     - The modal has no input with the ``custom_id`` passed to ``ctx.get_component()``. Check that it matches the ``custom_id`` of the ``TextInput``.
   * - ``ComponentLimitError: ... the limit is 45.``
     - The title of the modal or of a ``Label`` is limited to 45 characters. For longer texts, use ``description`` of the ``Label`` (up to 100 characters).
   * - ``ComponentLimitError: ... The modal has 6 components; 1 to 5 are allowed.``
     - Reduce the number of inputs, or split them into multiple commands.
   * - ``DuplicateComponentError: ... is already used by ...``
     - Two inputs have the same ``custom_id``. Specify a different value for each input.

Next steps
----------

:doc:`tutorial_permissions` describes how to restrict the users of a command.
