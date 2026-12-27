Modals
======

.. currentmodule:: discord.ext.interaction

This guide shows every kind of input that a modal can have, how to read them, and the ways to receive a submitted modal.

Opening a modal
---------------

:meth:`ctx.modal() <ApplicationContext.modal>` opens a modal, as :doc:`tutorial_modals` explains. It takes a ``custom_id``, a title and a list of components.

* It works in the functions of commands, buttons and select menus.
* It has to be the first response. After ``ctx.defer()`` or ``ctx.send()`` it raises a ``RuntimeError``.
* It does not exist in the function that receives a modal. To ask more questions, send a button that opens the next modal.

Kinds of inputs
---------------

Every input is inside of a :class:`Label`, which has the title and the ``description`` that users see.

.. list-table::
   :header-rows: 1
   :widths: 34 24 28 14

   * - Input
     - What users see
     - What you read
     - Left empty
   * - :class:`TextInput`
     - A field for text with one or several lines
     - ``value``, a string
     - ``""``, an empty string
   * - :class:`Selection`
     - A menu with up to 25 options of yours
     - ``values``, a list of strings
     - ``[]``, an empty list
   * - :class:`UserSelection`, :class:`RoleSelection`, :class:`MentionableSelection`, :class:`ChannelSelection`
     - A menu with the users, roles or channels of the server
     - ``ctx.get_resolved_values()``, a list of members, roles or channels
     - ``[]``
   * - :class:`RadioGroup`
     - 2 to 10 options, of which one can be chosen
     - ``value``, a string
     - ``None``
   * - :class:`CheckboxGroup`
     - 1 to 10 options, of which several can be checked
     - ``values``, a list of strings
     - ``[]``
   * - :class:`Checkbox`
     - One box to check
     - ``value``, ``True`` or ``False``
     - ``False``
   * - :class:`FileUpload`
     - A place to upload up to 10 files
     - ``ctx.file_uploads``, with a list of :class:`discord.Attachment` for each input
     - ``[]``
   * - :class:`ColorPicker`
     - A field to choose a color
     - ``value``, a :class:`discord.Colour`
     - ``None``

``value`` and ``values`` are attributes of the input that :meth:`ctx.get_component() <ModalSubmitContext.get_component>` returns.

A text without an input is a :class:`TextDisplay`. Put it directly into the list, without a ``Label``.

Several inputs in one modal
---------------------------

.. code-block:: python

   @interaction.command(description="Suggest an event for this server")
   async def suggest_event(ctx: interaction.ApplicationContext):
       title = interaction.TextInput(
           "title", style=discord.TextStyle.short, min_length=3, placeholder="Karaoke"
       )
       place = interaction.ChannelSelection(
           "place", channel_types=[discord.ChannelType.voice]
       )
       guests = interaction.RadioGroup(
           "guests",
           [
               interaction.RadioGroupOption("ten people", "Up to 10 people"),
               interaction.RadioGroupOption("everyone", "Everyone", default=True),
           ],
       )
       days = interaction.CheckboxGroup(
           "days",
           [
               interaction.CheckboxGroupOption("Friday", "Friday evening"),
               interaction.CheckboxGroupOption("Saturday", "Saturday evening"),
               interaction.CheckboxGroupOption("Sunday", "Sunday afternoon"),
           ],
       )
       poster = interaction.FileUpload(
           "poster", required=False, min_values=0, file_types=["image"]
       )
       await ctx.modal(
           "event_form",
           "New event",
           [
               interaction.Label(title, label="What do you want to do?"),
               interaction.Label(place, label="Where?"),
               interaction.Label(guests, label="Who can come?"),
               interaction.Label(days, label="When?", description="Check all that fit."),
               interaction.Label(poster, label="Poster", description="Not required."),
           ],
       )


   @interaction.detect_modal(custom_id="event_form")
   async def event_form(ctx: interaction.ModalSubmitContext):
       await ctx.defer()  # Downloading the poster can take a while.
       title = ctx.get_component("title").value
       place = ctx.get_resolved_values("place")[0]
       guests = ctx.get_component("guests").value
       days = ", ".join(ctx.get_component("days").values)
       files = [await poster.to_file() for poster in ctx.file_uploads["poster"]]
       await ctx.send(
           f"**{title}** in {place.mention} for {guests}\nPossible days: {days}",
           files=files,
       )


   client.add_interaction_command(suggest_event)
   client.add_detect_modal(event_form)

The modal has a field for the title, a menu of voice channels, two options with **Everyone** already chosen, three checkboxes and a place for the poster.
After submitting, the bot answers with a text such as "Karaoke in #Lounge for everyone" and the days below it. The poster is attached if there is one.

.. photo:: modals-inputs

   The modal of ``/suggest_event``

* The first argument of ``RadioGroupOption`` and ``CheckboxGroupOption`` is the value that you read, the second one is what users see. In a ``SelectOption`` it is the other way round.
* :meth:`ctx.get_resolved_values() <ModalSubmitContext.get_resolved_values>` and :attr:`ctx.file_uploads <ModalSubmitContext.file_uploads>` give you lists, also for a single choice or file.
* Discord deletes uploaded files after some time. Send or save a file that you want to keep, not only its ``url``.
* With a ``custom_id`` that the modal does not have, ``get_component()`` and ``get_resolved_values()`` return ``None``. ``ctx.components`` is a list of all inputs.

Rules for an input
------------------

Users have to fill in every input except for ``Checkbox``, unless you say something else.

.. list-table::
   :header-rows: 1
   :widths: 26 30 44

   * - Argument
     - Inputs
     - What it does
   * - ``required=False``
     - All but ``Checkbox``
     - The input can stay empty.
   * - ``min_length``, ``max_length``
     - ``TextInput``
     - The shortest and the longest text that is possible, up to 4000 characters
   * - ``min_values``, ``max_values``
     - Select menus, ``CheckboxGroup``, ``FileUpload``
     - How many choices or files are possible. Both are 1 if you leave them out, but in a ``CheckboxGroup`` all options can be checked. ``min_values=0`` needs ``required=False``.
   * - ``placeholder``
     - ``TextInput``, select menus
     - A hint that is visible while the input is empty
   * - ``value``
     - ``TextInput``
     - The text that is already there when the modal opens
   * - ``default``
     - All but ``TextInput`` and ``FileUpload``
     - What is already chosen: ``default=True`` for a ``Checkbox`` or an option, a color for a ``ColorPicker``, and members, roles or channels for their menus
   * - ``channel_types``
     - ``ChannelSelection``
     - The kinds of channels in the menu
   * - ``file_types``
     - ``FileUpload``
     - ``"image"``, ``"video"``, ``"audio"`` or endings such as ``".pdf"``. Discord only looks at the name of the file, not at what is in it.

A ``Checkbox`` can not be required. For something like "I have read the rules", use a ``CheckboxGroup`` with one option.

Editing something that exists
-----------------------------

The function that receives a modal does not know which entry the user is editing. Put the ID of the entry into the ``custom_id``, and receive the modal with a pattern.

.. code-block:: python

   import re

   notes = {1: {"text": "Bring snacks", "color": discord.Colour.gold(), "done": False}}


   @interaction.command(description="Change a note")
   async def edit_note(ctx: interaction.ApplicationContext, number: int):
       if number not in notes:
           await ctx.send("There is no note with this number.", hidden=True)
           return
       note = notes[number]
       text = interaction.TextInput(
           "text", style=discord.TextStyle.paragraph, value=note["text"]
       )
       color = interaction.ColorPicker("color", default=note["color"])
       done = interaction.Checkbox("done", default=note["done"])
       await ctx.modal(
           f"edit_note_{number}",
           f"Note {number}",
           [
               interaction.Label(text, label="Text"),
               interaction.Label(color, label="Color"),
               interaction.Label(done, label="Done"),
           ],
       )


   @interaction.detect_modal(custom_id=re.compile(r"edit_note_(\d+)"))
   async def save_note(ctx: interaction.ModalSubmitContext):
       number = int(ctx.custom_id_match[1])
       notes[number] = {
           "text": ctx.get_component("text").value,
           "color": ctx.get_component("color").value,
           "done": ctx.get_component("done").value,
       }
       await ctx.send(f"Note {number} is saved.", hidden=True)


   client.add_interaction_command(edit_note)
   client.add_detect_modal(save_note)

``/edit_note number:1`` opens a modal that already has the text, the color and the state of the note.
The pattern has to match the whole ``custom_id``, and ``ctx.custom_id_match`` has the parts in parentheses.

Waiting for a modal in the same function
----------------------------------------

With :meth:`Client.wait_for_modal`, the function that opens the modal also receives it and keeps its variables, here ``ctx.target``.

.. code-block:: python

   import asyncio


   @interaction.message(name="Report message")
   async def report(ctx: interaction.MessageCommandContext):
       form_id = f"report_{ctx.id}"
       reason = interaction.TextInput("reason", style=discord.TextStyle.paragraph)
       await ctx.modal(
           form_id,
           "Report a message",
           [
               interaction.TextDisplay("Only the moderators read your report."),
               interaction.Label(reason, label="What is wrong with the message?"),
           ],
       )
       try:
           form = await client.wait_for_modal(form_id, timeout=600)
       except asyncio.TimeoutError:
           return
       print(ctx.target.jump_url, form.get_component("reason").value)
       await form.send("Thank you for your report.", hidden=True)


   client.add_interaction_command(report)

``form`` is the context of the submission. Answer with it, not with ``ctx``, which has opened the modal as its response.

* Always set a ``timeout`` in seconds. The bot is not told when a user closes the modal, so the function would wait forever.
* ``ctx.id`` makes the ``custom_id`` different each time. If a user closes the modal and opens it again, two functions are waiting, and each one only takes its own modal.
* If the ``custom_id`` is always the same, you need a ``check``, such as ``check=lambda form: form.author == ctx.author``. A submission for which it returns ``False`` goes to the next one in the list below.
* After a restart, nobody waits any more. ``detect_modal`` still receives a modal that was opened before.

Who receives a submission
-------------------------

The client goes through this list, and the first match receives the submission.

1. The function that waits for it with ``wait_for_modal``. If there are several, the one that has waited longest.
2. All ``detect_modal`` functions with exactly this ``custom_id``.
3. The ``detect_modal`` function with a matching pattern. If there are several, the one that was added first.
4. Listeners of the event ``on_modal``.

``on_modal`` is a good place for an answer to modals that nobody waits for any more.

.. code-block:: python

   @client.listener()
   async def on_modal(ctx: interaction.ModalSubmitContext):
       await ctx.send("This form has expired. Please open it again.", hidden=True)

Without this listener, Discord shows the user an error, and there is nothing in your terminal.
:doc:`guide_events` has the events that follow when a ``detect_modal`` function has finished or failed.

Updating the message with the button
------------------------------------

If a button or a select menu opened the modal, ``ctx.update()`` changes the message that it belongs to.

.. code-block:: python

   @interaction.command(description="Hang up a whiteboard")
   async def whiteboard(ctx: interaction.ApplicationContext):
       edit = interaction.Button(discord.ButtonStyle.primary, "Edit", custom_id="edit")
       await ctx.send("Nothing here yet", components=[edit])


   @interaction.detect_component(custom_id="edit")
   async def edit_board(ctx: interaction.ComponentsContext):
       text = interaction.TextInput(
           "text",
           style=discord.TextStyle.paragraph,
           value=ctx.message.content,
           max_length=2000,
       )
       await ctx.modal("board_form", "Whiteboard", [interaction.Label(text, label="Text")])


   @interaction.detect_modal(custom_id="board_form")
   async def board_form(ctx: interaction.ModalSubmitContext):
       await ctx.update(ctx.get_component("text").value)


   client.add_interaction_command(whiteboard)
   client.add_detect_component(edit_board)
   client.add_detect_modal(board_form)

**Edit** opens a modal with the current text of the message. After submitting, the same message has the new text and still has its button.

If a command opened the modal, there is no such message. ``ctx.message`` is ``None``, and ``ctx.update()`` raises a ``RuntimeError``.

Limits and errors
-----------------

.. list-table::
   :header-rows: 1
   :widths: 56 44

   * - What
     - Limit
   * - Components of a modal, including ``TextDisplay``
     - 1 to 5
   * - Title of the modal, ``label`` of a ``Label``
     - 45 characters each
   * - ``description`` of a ``Label``
     - 100 characters
   * - ``custom_id`` of the modal and of an input
     - 1 to 100 characters, different for every input
   * - Text and ``value`` of a ``TextInput``
     - 4000 characters
   * - ``placeholder``
     - 100 characters in a ``TextInput``, 150 in a menu
   * - Value, label and description of an option
     - 100 characters each

``ctx.modal()`` checks this before it sends anything, and raises a :exc:`ComponentError` that says what is wrong.

* :exc:`ComponentPlacementError`: an input is not in a ``Label``, or a component is only for messages, such as a button.
* :exc:`ComponentLimitError`: one of the limits is exceeded.
* :exc:`ComponentFieldError`: arguments do not fit together, such as ``min_values=0`` without ``required=False``.
* :exc:`DuplicateComponentError`: two inputs have the same ``custom_id``.

See also
--------

* :doc:`api_modals`: all inputs with their arguments
* :doc:`guide_components`: patterns and waiting for buttons and select menus
* :doc:`guide_responses`: answering a submission, which works as in a command
