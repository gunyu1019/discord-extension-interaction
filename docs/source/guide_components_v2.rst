Components V2
=============

.. currentmodule:: discord.ext.interaction

Creates a message from layout components, in which texts, images, files and buttons can be arranged in any order.

In a regular message, components are always displayed below the content and the embeds. Components V2 is suitable for the following cases.

* Placing a button or an image next to a text
* Alternating texts and images
* Displaying long content in collapsible items

For a title, a few fields and one image, an embed is sufficient. See :doc:`guide_responses`.

Creating a layout
-----------------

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

``/movie_night`` sends a :class:`Container` with a golden accent bar. It contains a heading with the time, a separator, and a section with a text and the button **I do**.

.. photo:: components-v2-layout

   The layout sent by ``/movie_night``

The items of the ``components`` list are displayed from top to bottom. The components of a ``Container`` are also specified as a list.
Buttons are handled in the same way as in regular messages. See :doc:`guide_components`.

Differences from regular messages
---------------------------------

If a message contains at least one component of the following section, the package automatically sends it as a Components V2 message.
A message that contains only ``ActionRow``, buttons and select menus is sent as a regular message.

* ``content``, ``embed``, ``embeds``, ``poll`` and stickers cannot be used and raise a :exc:`ComponentFieldError`. Use :class:`TextDisplay` for text.
* A Components V2 message cannot be changed back to a regular message. The components can be edited, but ``content`` and embeds cannot be added.
* A regular message can be changed to a Components V2 message by editing it. If the message has a content or embeds, pass ``content=None`` and ``embed=None`` together with ``components``. Otherwise Discord rejects the request.
* Mentions in a ``TextDisplay`` trigger notifications in the same way as in ``content``. To disable them, specify ``allowed_mentions=discord.AllowedMentions.none()``.

Types of components
-------------------

.. list-table::
   :header-rows: 1
   :widths: 28 72

   * - Component
     - Description
   * - :class:`TextDisplay`
     - Text with Markdown support, such as headings, lists and mentions
   * - :class:`Section`
     - One to three texts with a button, thumbnail or menu on the right side
   * - :class:`Thumbnail`
     - A small square image. Only available in a ``Section``.
   * - :class:`MediaGallery`
     - A gallery of up to 10 images and videos, each specified as a :class:`MediaGalleryItem`
   * - :class:`File`
     - A file attached to the message
   * - :class:`Separator`
     - A horizontal line with spacing. ``divider=False`` hides the line, and ``spacing=2`` increases the spacing.
   * - :class:`Container`
     - A box that groups components. ``accent_color`` specifies the color of the accent bar.
   * - :class:`Collapsible`
     - Items that can be expanded and collapsed, each specified as a :class:`CollapsibleItem`
   * - :class:`OverflowMenu`
     - A button that opens a menu of actions

``ActionRow``, buttons and select menus are used in the same way as in regular messages.
``spoiler=True`` is available for ``Container``, ``Thumbnail``, ``MediaGalleryItem`` and ``File``, and blurs the content.

Adding images
-------------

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

The example displays the avatar of the referee as a thumbnail and the avatars of both players in a gallery.

.. photo:: components-v2-images

   The thumbnail and the gallery of ``/match``

* ``description`` specifies the alternative text of the image. It is also available for ``MediaGalleryItem``.
* The size is specified with :class:`ThumbnailSize`: ``large``, ``medium``, ``small``, ``large_responsive`` (default) and ``medium_responsive``. The responsive sizes are reduced if the available space is limited.
* A thumbnail supports animated images, but not videos. Use ``MediaGallery`` for videos.

Adding files
------------

Files uploaded with the message are referenced as ``attachment://`` followed by the name of the file.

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

The file ``ranking.csv`` is displayed below the ranking.

* ``Thumbnail`` and ``MediaGalleryItem`` support URLs and ``attachment://``. ``File`` supports only ``attachment://``.
* A file that is not referenced by a component is uploaded, but not displayed.
* The name must match the name of the :class:`discord.File`. Otherwise a :exc:`MissingAttachmentError` with the names of the attached files is raised.
* To hide a file or image, use ``spoiler=True`` of the component. The ``spoiler`` argument of ``discord.File`` changes the name of the file.

Adding collapsible items
------------------------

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

The first item is expanded by default (``expanded=True``). The second item is expanded when it is clicked.

.. photo:: components-v2-collapsible

   An expanded and a collapsed item

The state applies only to the user who clicked the item, and no event is sent to the bot.
``label`` and ``description`` do not support Markdown.

Adding an overflow menu
-----------------------

An :class:`OverflowMenu` groups less frequently used actions in a menu.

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

The menu contains **Close the ticket** in the group "Moderators", and the link **Help** in a second group.
When **Close the ticket** is selected, the message is replaced with "This ticket is closed."

.. photo:: components-v2-menu

   The overflow menu of the ticket

* Items are handled by their ``custom_id``, in the same way as buttons. If ``component_type`` is specified, the handler receives only menu items.
* An item with a ``url`` is a link and cannot have a ``custom_id``. No event is sent to the bot.
* The ``label`` of a group is optional. Items also support ``description`` and ``emoji``.

Updating a layout
-----------------

``components`` replaces the entire layout. Defining a function that creates the layout is recommended.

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

When **Join** is clicked, :meth:`ctx.update() <ComponentsContext.update>` replaces the layout with a new one that contains the name of the user.

Placement rules
---------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Parent
     - Allowed components
   * - Message
     - ``ActionRow``, ``TextDisplay``, ``Section``, ``MediaGallery``, ``File``, ``Separator``, ``Container`` and ``Collapsible``. Buttons, select menus and ``OverflowMenu`` are placed in an ``ActionRow`` automatically.
   * - ``Container``
     - Same as a message, except ``Container``. Buttons and select menus must be placed in an ``ActionRow``.
   * - ``CollapsibleItem``
     - At least one component. Same as a ``Container``, except ``Collapsible``.
   * - ``Section``
     - 1 to 3 ``TextDisplay``. ``accessory`` is required: a button, ``Thumbnail`` or ``OverflowMenu``.
   * - ``ActionRow``
     - Up to 5 buttons and ``OverflowMenu`` in total, or 1 select menu
   * - ``MediaGallery``
     - 1 to 10 ``MediaGalleryItem``
   * - ``Collapsible``
     - 1 to 10 ``CollapsibleItem``
   * - ``OverflowMenu``
     - 1 to 8 ``OverflowMenuGroup`` with up to 8 ``MenuActionItem`` in total

The following limits apply to the entire message.

* **Components**: Up to 40, including nested components. The layout of ``/movie_night`` has 6: the container, the heading, the separator, the section, its text and its button.
* **Text**: Up to 4000 characters in all ``TextDisplay``.

An ``ActionRow`` that is added automatically is counted as well, so a button outside of an ``ActionRow`` counts as 2.
``MediaGalleryItem``, ``CollapsibleItem`` and ``OverflowMenuGroup`` are not counted.

Handling validation errors
--------------------------

The package validates the components before sending, and raises an exception with the position and the cause.

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Exception
     - Example
   * - :exc:`ComponentPlacementError`
     - A ``Container`` in a ``Container``, or a button in a ``Container`` without an ``ActionRow``
   * - :exc:`ComponentLimitError`
     - 41 components, or a ``Section`` with 4 texts
   * - :exc:`ComponentFieldError`
     - ``content`` together with a ``TextDisplay``, or a menu item with both ``url`` and ``custom_id``
   * - :exc:`DuplicateComponentError`
     - Two buttons with the same ``custom_id``
   * - :exc:`MissingAttachmentError`
     - ``attachment://map.png`` without an attached file of this name

All of them are subclasses of :exc:`ComponentError`. Handle this exception if the layout contains text entered by users.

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

For a text of 5000 characters, the bot responds with "Your story is too long." No message was sent before the exception, so ``ctx.send()`` is still available.
The following message is logged: ``components[0].components[0]: All TextDisplays have 5000 characters together; the limit is 4000.``

* ``error.path`` - The position of the component. ``components[0].components[0]`` is the first component in the first component.
* ``error.component`` - The component object
* ``error.message`` - The message without the position

Unsupported components
----------------------

Components of a received message that are not supported by the package are represented as :class:`UnknownComponent`, with the JSON in ``data``.
They are sent back unchanged, so they are kept when the message is edited.
An ``UnknownComponent`` can also be created from the JSON of the Discord documentation. Its content is not validated.

See also
--------

* :doc:`api_components` - Arguments of all components
* :doc:`guide_components` - Handling buttons and select menus
* :doc:`guide_responses` - Sending and editing messages
* :doc:`guide_messages` - Sending layouts to a channel
