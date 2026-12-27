Components V2
=============

.. currentmodule:: discord.ext.interaction

This guide shows how to build a message only from components.
Texts, images, files and buttons appear in the order that you choose, and parts of the message can be in a box or fold up.

When you need it
----------------

In a normal message, buttons and menus are always below the text and the embeds.
An embed is enough for a box with a title, a few fields and one image.

Components V2 is the better choice in these cases:

* A button or an image belongs next to a certain text.
* Texts and images take turns.
* Long parts should stay closed until someone opens them.

A first layout
--------------

.. code-block:: python

   @interaction.command(description="Announce the next movie night")
   async def movie_night(ctx: interaction.ApplicationContext):
       layout = interaction.Container(
           [
               interaction.TextDisplay("## Movie night\nFriday, 8 pm"),
               interaction.Separator(),
               interaction.Section(
                   [interaction.TextDisplay("**Snacks**\nWho brings popcorn?")],
                   accessory=interaction.Button(
                       discord.ButtonStyle.primary, "I do", custom_id="popcorn"
                   ),
               ),
           ],
           accent_color=discord.Colour.gold(),
       )
       await ctx.send(components=[layout])


   @interaction.detect_component(custom_id="popcorn")
   async def popcorn(ctx: interaction.ComponentsContext):
       await ctx.send(f"{ctx.author.mention} brings popcorn.")


   client.add_interaction_command(movie_night)
   client.add_detect_component(popcorn)

``/movie_night`` sends a box with a golden bar at its edge.
At the top is the large heading "Movie night" with the time below it, followed by a line.
Below the line is the question about popcorn, with the button **I do** on its right side.

.. photo:: components-v2-layout

   The box of ``/movie_night``

The list in ``components`` is the message from top to bottom, and a :class:`Container` has a list of its own.
The button works as in every other message, see :doc:`guide_components`.

What is different from a normal message
---------------------------------------

There is nothing to switch on. As soon as a message has one of the components in the next section, the package marks it as a Components V2 message.
A message with only rows, buttons and select menus stays a normal one.

* ``content``, ``embed``, ``embeds``, ``poll`` and stickers are not possible. They raise a :exc:`ComponentFieldError`. Write texts into a :class:`TextDisplay`.
* This can not be undone. You can still edit the components, but ``content`` and embeds do not come back. Send a new message if you need them.
* The other direction works: an edit can turn a normal message into a layout. If the message has a text or embeds, pass ``content=None`` and ``embed=None`` together with ``components``, or Discord refuses the edit.
* Mentions in a ``TextDisplay`` notify people, like those in ``content``. ``allowed_mentions=discord.AllowedMentions.none()`` prevents that.

All components
--------------

.. list-table::
   :header-rows: 1
   :widths: 28 72

   * - Component
     - What users see
   * - :class:`TextDisplay`
     - Text with markdown, such as headings, lists and mentions
   * - :class:`Section`
     - One to three texts, with a button, an image or a menu on the right side
   * - :class:`Thumbnail`
     - A small square image, only inside of a ``Section``
   * - :class:`MediaGallery`
     - Up to ten images and videos together. Each one is a :class:`MediaGalleryItem`.
   * - :class:`File`
     - A card for a file that is sent with the message
   * - :class:`Separator`
     - A line with space around it. ``divider=False`` hides the line, and ``spacing=2`` makes the space larger.
   * - :class:`Container`
     - A box around other components. ``accent_color`` gives it a colored bar.
   * - :class:`Collapsible`
     - Entries that users can open and close. Each one is a :class:`CollapsibleItem`.
   * - :class:`OverflowMenu`
     - A button that opens a menu of actions

``ActionRow``, buttons and select menus are the same as in a normal message.
``spoiler=True`` hides a ``Container``, ``Thumbnail``, ``MediaGalleryItem`` or ``File`` behind a blur.

Images
------

.. code-block:: python

   @interaction.command(description="Announce a match between two members")
   async def match(
       ctx: interaction.ApplicationContext, first: discord.Member, second: discord.Member
   ):
       title = interaction.TextDisplay(f"## {first.mention} vs. {second.mention}")
       referee = interaction.Thumbnail(
           ctx.author.display_avatar.url,
           description="Picture of the referee",
           size=interaction.ThumbnailSize.small,
       )
       players = interaction.MediaGallery(
           [
               interaction.MediaGalleryItem(first.display_avatar.url),
               interaction.MediaGalleryItem(second.display_avatar.url),
           ]
       )
       header = interaction.Section([title], accessory=referee)
       await ctx.send(components=[header, players])


   client.add_interaction_command(match)

At the top are the names of both players and the small picture of the referee. Below are the pictures of the players.

.. photo:: components-v2-images

   The small and the large pictures of ``/match``

* ``description`` is the alternative text, for people who can not see the image. A ``MediaGalleryItem`` can have one too.
* :class:`ThumbnailSize` has ``large``, ``medium`` and ``small``. The default is ``large_responsive``, which gets smaller if the message has little room. ``medium_responsive`` does the same.
* A thumbnail can be an animated image, but not a video. Videos belong in a ``MediaGallery``.

Files
-----

A file that you send along has no web address yet. Refer to it with ``attachment://`` and its name.

.. code-block:: python

   import io


   @interaction.command(description="Show who wrote the most messages")
   async def ranking(ctx: interaction.ApplicationContext):
       table = "name,messages\nalex,120\nkim,87\n"
       await ctx.send(
           file=discord.File(io.BytesIO(table.encode()), "ranking.csv"),
           components=[
               interaction.TextDisplay("## Ranking of this week\n1. alex\n2. kim"),
               interaction.File("attachment://ranking.csv"),
           ],
       )


   client.add_interaction_command(ranking)

Below the ranking is a card with the file ``ranking.csv``.

* ``Thumbnail`` and ``MediaGalleryItem`` take a web address or ``attachment://``, so you can upload images as well. ``File`` only takes ``attachment://``.
* A file that no component refers to is uploaded, but users do not see it.
* The name has to be the same as in :class:`discord.File`. Otherwise a :exc:`MissingAttachmentError` lists the files of the message.
* To hide a file or image, use ``spoiler=True`` of the component. The argument of ``discord.File`` changes the name of the file.

Parts that open and close
-------------------------

.. code-block:: python

   @interaction.command(description="Answer frequent questions")
   async def questions(ctx: interaction.ApplicationContext):
       color = interaction.CollapsibleItem(
           [interaction.TextDisplay("Use `/color` and choose one.")],
           label="How do I change the color of my name?",
           expanded=True,
       )
       bots = interaction.CollapsibleItem(
           [interaction.TextDisplay("Yes. Ask a moderator for the channel.")],
           label="Can I invite my own bot?",
           description="For everyone who writes bots",
       )
       await ctx.send(components=[interaction.Collapsible([color, bots])])


   client.add_interaction_command(questions)

Both questions are visible. The first answer is already open because of ``expanded=True``, and the second one opens with a click.

.. photo:: components-v2-collapsible

   One open and one closed entry

Every user opens and closes the entries for themselves, and the bot is not told about it.
``label`` and ``description`` are plain text without markdown.

A menu of actions
-----------------

An :class:`OverflowMenu` keeps rarely used actions out of the way.

.. code-block:: python

   @interaction.command(description="Open a ticket for the moderators")
   async def ticket(ctx: interaction.ApplicationContext, problem: str):
       close = interaction.MenuActionItem(
           "Close the ticket",
           custom_id="ticket_close",
           style=interaction.MenuActionItemStyle.danger,
       )
       website = interaction.MenuActionItem("Help", url="https://support.discord.com")
       menu = interaction.OverflowMenu(
           [
               interaction.OverflowMenuGroup([close], label="Moderators"),
               interaction.OverflowMenuGroup([website]),
           ]
       )
       text = interaction.TextDisplay(f"## New ticket\n{problem}")
       await ctx.send(components=[interaction.Section([text], accessory=menu)])


   @interaction.detect_component(
       custom_id="ticket_close", component_type=interaction.MenuActionItem
   )
   async def ticket_close(ctx: interaction.ComponentsContext):
       await ctx.update(components=[interaction.TextDisplay("This ticket is closed.")])


   client.add_interaction_command(ticket)
   client.add_detect_component(ticket_close)

Next to the ticket is a button that opens a menu. It has **Close the ticket** below the heading "Moderators", and the link **Help** in a second group.
Closing the ticket replaces the message with "This ticket is closed."

.. photo:: components-v2-menu

   The open menu of the ticket

* An item works like a button and is received with its ``custom_id``. ``component_type`` is optional. With it, the function only receives items of a menu.
* An item with a ``url`` is a link and can not have a ``custom_id``. The bot is not told when someone clicks it.
* The ``label`` of a group is optional. An item can also have a ``description`` and an ``emoji``.

Updating a layout
-----------------

``components`` always replaces the whole layout. It helps to have a function that builds it.

.. code-block:: python

   players = []


   def game_layout() -> interaction.Container:
       names = "\n".join(f"- {name}" for name in players) or "Nobody yet"
       join = interaction.Button(discord.ButtonStyle.primary, "Join", custom_id="join")
       return interaction.Container(
           [
               interaction.TextDisplay(f"## Card game tonight\n{names}"),
               interaction.ActionRow([join]),
           ]
       )


   @interaction.command(description="Look for players for a card game")
   async def card_game(ctx: interaction.ApplicationContext):
       players.clear()
       await ctx.send(components=[game_layout()])


   @interaction.detect_component(custom_id="join")
   async def join(ctx: interaction.ComponentsContext):
       if ctx.author.display_name not in players:
           players.append(ctx.author.display_name)
       await ctx.update(components=[game_layout()])


   client.add_interaction_command(card_game)
   client.add_detect_component(join)

The box first says "Nobody yet". When someone presses **Join**, :meth:`ctx.update() <ComponentsContext.update>` replaces it with a box that has the new name.

What can be where
-----------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Place
     - What it can have
   * - The message
     - ``ActionRow``, ``TextDisplay``, ``Section``, ``MediaGallery``, ``File``, ``Separator``, ``Container`` and ``Collapsible``. Buttons, menus and ``OverflowMenu`` get a row of their own.
   * - ``Container``
     - The same, but no ``Container``. Buttons and menus need an ``ActionRow`` here.
   * - ``CollapsibleItem``
     - At least one component. The same as in a ``Container``, but no ``Collapsible``.
   * - ``Section``
     - 1 to 3 ``TextDisplay``. The ``accessory`` is required and is a button, a ``Thumbnail`` or an ``OverflowMenu``.
   * - ``ActionRow``
     - Up to 5 buttons and ``OverflowMenu`` together, or 1 select menu
   * - ``MediaGallery``
     - 1 to 10 ``MediaGalleryItem``
   * - ``Collapsible``
     - 1 to 10 ``CollapsibleItem``
   * - ``OverflowMenu``
     - 1 to 8 ``OverflowMenuGroup``, with at most 8 ``MenuActionItem`` in all of them together

Two limits apply to the whole message:

* **40 components.** Those inside of other components count as well. ``/movie_night`` has six: the container, the heading, the line, the section, its text and its button.
* **4000 characters** in all ``TextDisplay`` together.

A button that gets a row of its own counts as two components, because the row is one.
``MediaGalleryItem``, ``CollapsibleItem`` and ``OverflowMenuGroup`` are only parts of a component and do not count.

Errors before sending
---------------------

The package checks the components before it sends anything, and raises an exception that says what is wrong and where.

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Exception
     - Example
   * - :exc:`ComponentPlacementError`
     - A ``Container`` in a ``Container``, or a button in it without an ``ActionRow``
   * - :exc:`ComponentLimitError`
     - 41 components, or a ``Section`` with four texts
   * - :exc:`ComponentFieldError`
     - ``content`` together with a ``TextDisplay``, or an item with ``url`` and ``custom_id``
   * - :exc:`DuplicateComponentError`
     - Two buttons with the same ``custom_id``
   * - :exc:`MissingAttachmentError`
     - ``attachment://map.png`` without a file of that name

All of them are a :exc:`ComponentError`. Catch it if a layout contains what users have written.

.. code-block:: python

   @interaction.command(description="Publish a story")
   async def story(ctx: interaction.ApplicationContext, text: str):
       box = interaction.Container([interaction.TextDisplay(text)])
       try:
           await ctx.send(components=[box])
       except interaction.ComponentError as error:
           print(error)
           await ctx.send("Your story is too long.", hidden=True)


   client.add_interaction_command(story)

For a text with 5000 characters, the user reads "Your story is too long." Nothing was sent before the error, so ``ctx.send()`` can still answer.
The terminal shows ``components[0].components[0]: All TextDisplays have 5000 characters together; the limit is 4000.``

``components[0].components[0]`` is the first component inside of the first component. ``error.path`` is this place alone, ``error.component`` is the object there, and ``error.message`` is the text without the place.

Components that the package does not know
-----------------------------------------

Discord adds new kinds of components from time to time. In a received message, such a component is an :class:`UnknownComponent` with its JSON in ``data``.
It is sent back unchanged, so that it does not get lost when you update the message.
You can also create one from the JSON in Discord's documentation. The package does not check what is in it.

See also
--------

* :doc:`api_components`: all components with their arguments
* :doc:`guide_components`: receiving buttons and select menus
* :doc:`guide_responses`: sending and editing messages in general
* :doc:`guide_messages`: layouts in normal channel messages
