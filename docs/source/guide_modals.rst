Modals
======

.. currentmodule:: discord.ext.interaction

Describes the input components of a modal, how to get the submitted values, and how to handle submissions.

Opening a modal
---------------

Open a modal with :meth:`ctx.modal() <ApplicationContext.modal>`, passing a ``custom_id``, a title and a list of components. For a basic example, see :doc:`tutorial_modals`.

* Available in the functions of commands and in component handlers.
* A modal must be opened as the first response. After ``ctx.defer()`` or ``ctx.send()``, a ``RuntimeError`` is raised.
* A modal cannot be opened in a modal handler. To request further input, send a button that opens the next modal.

Input components
----------------

Each input component must be placed in a :class:`Label`, which specifies its title and ``description``.

.. list-table::
   :header-rows: 1
   :widths: 34 24 28 14

   * - Component
     - Description
     - Submitted value
     - Empty value
   * - :class:`TextInput`
     - Single-line or multi-line text
     - ``value`` (``str``)
     - ``""``
   * - :class:`Selection`
     - Select menu with up to 25 options
     - ``values`` (``list[str]``)
     - ``[]``
   * - :class:`UserSelection`, :class:`RoleSelection`, :class:`MentionableSelection`, :class:`ChannelSelection`
     - Select menu of users, roles or channels
     - ``ctx.get_resolved_values()``, a list of objects
     - ``[]``
   * - :class:`RadioGroup`
     - 2 to 10 options, single selection
     - ``value`` (``str``)
     - ``None``
   * - :class:`CheckboxGroup`
     - 1 to 10 options, multiple selection
     - ``values`` (``list[str]``)
     - ``[]``
   * - :class:`Checkbox`
     - Single checkbox
     - ``value`` (``bool``)
     - ``False``
   * - :class:`FileUpload`
     - Upload of up to 10 files
     - ``ctx.file_uploads``, a list of :class:`discord.Attachment` for each input
     - ``[]``
   * - :class:`ColorPicker`
     - Color picker
     - ``value`` (:class:`discord.Colour`)
     - ``None``

``value`` and ``values`` are attributes of the component returned by :meth:`ctx.get_component() <ModalSubmitContext.get_component>`.

To display text without an input, add a :class:`TextDisplay` directly to the list, without a ``Label``.

Using multiple inputs
---------------------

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

The modal contains a text input, a menu of voice channels, a radio group with **Everyone** preselected, a checkbox group and a file upload.
After the submission, the bot responds with the entered values, such as "Karaoke in #Lounge for everyone" and the selected days, and attaches the poster if a file was uploaded.

.. photo:: modals-inputs

   The modal of ``/suggest_event``

* For ``RadioGroupOption`` and ``CheckboxGroupOption``, the first argument is the value and the second is the label. The order is the reverse of ``SelectOption``.
* :meth:`ctx.get_resolved_values() <ModalSubmitContext.get_resolved_values>` and :attr:`ctx.file_uploads <ModalSubmitContext.file_uploads>` always provide lists, even for a single item.
* Uploaded files are deleted from Discord after some time. To keep a file, send it in a message or save it, as its ``url`` expires.
* If the ``custom_id`` does not exist in the modal, ``get_component()`` and ``get_resolved_values()`` return ``None``. All inputs are available as the list ``ctx.components``.

Configuring inputs
------------------

By default, all inputs except ``Checkbox`` are required.

.. list-table::
   :header-rows: 1
   :widths: 26 30 44

   * - Argument
     - Components
     - Function
   * - ``required=False``
     - All except ``Checkbox``
     - Allows the input to be empty
   * - ``min_length``, ``max_length``
     - ``TextInput``
     - The minimum and maximum length of the text, up to 4000 characters
   * - ``min_values``, ``max_values``
     - Select menus, ``CheckboxGroup``, ``FileUpload``
     - The minimum and maximum number of items or files. The default is 1, for ``max_values`` of a ``CheckboxGroup`` the number of options. ``min_values=0`` requires ``required=False``.
   * - ``placeholder``
     - ``TextInput``, select menus
     - The text displayed while the input is empty
   * - ``value``
     - ``TextInput``
     - The initial text
   * - ``default``
     - All except ``TextInput`` and ``FileUpload``
     - The preselected value: ``default=True`` for a ``Checkbox`` or an option, a color for ``ColorPicker``, and objects for the menus of users, roles and channels
   * - ``channel_types``
     - ``ChannelSelection``
     - The types of channels in the menu
   * - ``file_types``
     - ``FileUpload``
     - ``"image"``, ``"video"``, ``"audio"`` or an extension such as ``".pdf"``. Discord checks only the name of the file.

A ``Checkbox`` cannot be required. For a mandatory confirmation, such as "I have read the rules", use a ``CheckboxGroup`` with one option.

Editing existing data
---------------------

To identify the entry being edited, include its ID in the ``custom_id`` and handle the modal with a regular expression.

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

``/edit_note number:1`` opens a modal in which the text, color and state of the note are filled in.
The pattern must match the entire ``custom_id``, and the groups are available through ``ctx.custom_id_match``.

Waiting for a submission
------------------------

:meth:`Client.wait_for_modal` waits for the submission in the function that opened the modal, so its variables, such as ``ctx.target``, remain accessible.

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

``form`` is the context of the submission. Respond with ``form``, as ``ctx`` has already been responded to by opening the modal.

* Always specify ``timeout`` in seconds. No event is sent when the user closes the modal, so the function would wait until the bot is stopped.
* ``ctx.id`` makes the ``custom_id`` unique. If the user closes the modal and opens it again, each function receives only its own modal.
* If the ``custom_id`` is fixed, specify a ``check``, such as ``check=lambda form: form.author == ctx.author``. If it returns ``False``, the next handler of the following section is checked.
* A waiting function ends when the bot is restarted. ``detect_modal`` also handles modals that were opened before a restart.

Handler selection order
-----------------------

A submission is passed to the first matching handler in the following order.

1. The function waiting with ``wait_for_modal``. If there are multiple, the one that started waiting first.
2. All ``detect_modal`` handlers with an identical ``custom_id``.
3. The ``detect_modal`` handler with a matching pattern. If there are multiple, the one registered first.
4. Listeners for the event ``on_modal``.

Use ``on_modal`` to respond to modals that no longer have a handler.

.. code-block:: python

   @client.listener()
   async def on_modal(ctx: interaction.ModalSubmitContext):
       await ctx.send("This form has expired. Please open it again.", hidden=True)

Without this listener, Discord displays an error to the user, and nothing is logged.
For the events that occur after a ``detect_modal`` handler, see :doc:`guide_events`.

Editing the message of a component
----------------------------------

If the modal was opened by a component, ``ctx.update()`` edits the message that contains the component.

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

**Edit** opens a modal with the current content of the message. After the submission, the content is changed and the button remains.

If the modal was opened by a command, ``ctx.message`` is ``None``, and ``ctx.update()`` raises a ``RuntimeError``.

Limits and errors
-----------------

.. list-table::
   :header-rows: 1
   :widths: 56 44

   * - Item
     - Limit
   * - Components per modal, including ``TextDisplay``
     - 1 to 5
   * - Title of the modal, ``label`` of a ``Label``
     - Up to 45 characters each
   * - ``description`` of a ``Label``
     - Up to 100 characters
   * - ``custom_id`` of the modal and of an input
     - 1 to 100 characters. Unique among the inputs
   * - Input and ``value`` of a ``TextInput``
     - Up to 4000 characters
   * - ``placeholder``
     - Up to 100 characters for ``TextInput``, 150 for select menus
   * - Value, label and description of an option
     - Up to 100 characters each

``ctx.modal()`` validates the modal before opening it, and raises one of the following subclasses of :exc:`ComponentError`.

* :exc:`ComponentPlacementError` - An input is not placed in a ``Label``, or the component is not available in modals, such as a button.
* :exc:`ComponentLimitError` - A limit is exceeded.
* :exc:`ComponentFieldError` - The arguments are incompatible, such as ``min_values=0`` without ``required=False``.
* :exc:`DuplicateComponentError` - Two inputs have the same ``custom_id``.

See also
--------

* :doc:`api_modals` - Arguments of the input components
* :doc:`guide_components` - Regular expressions and waiting for components
* :doc:`guide_responses` - Response methods, which also apply to modals
