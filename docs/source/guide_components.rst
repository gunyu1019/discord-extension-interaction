Components
==========

.. currentmodule:: discord.ext.interaction

Describes the buttons and select menus of a message, how to handle them, and the order in which handlers are selected.

Creating buttons
----------------

.. code-block:: python

   @interaction.command(description="Get help with this server")
   async def support(ctx: interaction.ApplicationContext):
       ask = interaction.Button(
           discord.ButtonStyle.primary, "Ask the team", emoji="🙋", custom_id="ask_team"
       )
       rules = interaction.Button(
           discord.ButtonStyle.link, "Rules", url="https://discord.com/guidelines"
       )
       row = interaction.ActionRow([ask, rules])
       await ctx.send("How can we help?", components=[row])


   client.add_interaction_command(support)

Two buttons are displayed in one row below the content. **Rules** opens a web page.
The handler for **Ask the team** is defined in the last example of this page.

.. photo:: components-row

   Two buttons in one row

.. list-table::
   :header-rows: 1
   :widths: 36 20 44

   * - Style
     - Required argument
     - On click
   * - ``primary``, ``secondary``, ``success``, ``danger``
     - ``custom_id``
     - The bot receives a :class:`ComponentsContext`.
   * - ``link``
     - ``url``
     - Opens the URL. No event is sent to the bot.
   * - ``premium``
     - ``sku_id``
     - Displays the purchase dialog of a product of the application. No event is sent to the bot.

* ``emoji`` takes a unicode emoji, ``"<:name:id>"`` for a custom emoji, or an emoji object of discord.py.
* ``disabled=True`` disables the button. The argument is also available for select menus.
* A premium button takes only ``sku_id``: ``interaction.Button(sku_id=...)``. Discord displays the name and the price. Specifying a label or an emoji raises an error.

Creating select menus
---------------------

.. list-table::
   :header-rows: 1
   :widths: 38 26 36

   * - Class
     - Items
     - Items of ``ctx.resolved_values``
   * - :class:`Selection`
     - Options defined in the code
     - ``str``, same as ``ctx.values``
   * - :class:`UserSelection`
     - Users
     - :class:`discord.Member`, or :class:`discord.User` for users outside of the server
   * - :class:`RoleSelection`
     - Roles
     - :class:`discord.Role`
   * - :class:`MentionableSelection`
     - Users and roles
     - :class:`discord.Member`, :class:`discord.User` or :class:`discord.Role`
   * - :class:`ChannelSelection`
     - Channels. The types can be restricted, such as ``channel_types=[discord.ChannelType.text]``
     - Channel objects such as :class:`discord.TextChannel`

The following example specifies preselected items and the number of items that can be selected.

.. code-block:: python

   saved_ids = [111111111111111111, 222222222222222222]  # IDs of roles
   roles = interaction.RoleSelection(
       "event_roles", default=saved_ids, min_values=0, max_values=5
   )
   rhythm = interaction.Selection(
       "event_rhythm",
       options=[
           interaction.SelectOption("Every week", "week", default=True),
           interaction.SelectOption("Every month", "month"),
       ],
   )

In the menu ``roles``, two roles are preselected and up to five can be selected. In the menu ``rhythm``, **Every week** is preselected.

.. photo:: components-menus

   Select menus with preselected items

* ``default`` takes an object such as a role, an ID, or a list of them. For a :class:`Selection`, specify ``default=True`` in the :class:`SelectOption`.
* For a :class:`MentionableSelection`, the type cannot be determined from an ID alone. Use :class:`SelectDefaultValue`, such as ``SelectDefaultValue(role_id, "role")``.
* The default of ``min_values`` and ``max_values`` is 1. The number of preselected items must be within this range, otherwise a ``ValueError`` is raised.
* With ``min_values=0``, the user can clear the selection. ``ctx.values`` can then be an empty list, so check its length before accessing ``ctx.values[0]``.

Rows and limits
---------------

An :class:`ActionRow` arranges buttons in one row. Buttons without an ``ActionRow`` are placed in separate rows.
A select menu always takes up a whole row, so an ``ActionRow`` is not required.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Item
     - Limit
   * - Rows
     - 5 per message, each with up to 5 buttons or 1 select menu
   * - ``custom_id``
     - 1 to 100 characters, unique within the message
   * - Text
     - 80 characters for the label of a button, 150 for ``placeholder``
   * - Options of a :class:`Selection`
     - Up to 25. Up to 100 characters each for the label, value and description

``ctx.send()`` validates the components before sending and raises a :exc:`ComponentError` if a limit is exceeded.
For more than 5 rows, or for text between components, see :doc:`guide_components_v2`.

Handling components
-------------------

.. list-table::
   :header-rows: 1
   :widths: 24 38 38

   * -
     - :func:`detect_component`
     - :meth:`Client.wait_for_component`
   * - Behavior
     - A handler registered with :meth:`Client.add_detect_component` is called each time
     - The function waits, and continues after the component is used once
   * - After a restart
     - Messages sent before remain usable
     - Messages sent before no longer respond
   * - Accessible data
     - The context and separately stored data
     - All variables of the function
   * - Suitable for
     - Permanent messages such as panels, role menus and sign-ups
     - One-time questions to a user

In both cases, the context is a :class:`ComponentsContext` with the following attributes.

* ``ctx.author`` - The user who used the component. Can differ from the user of the command.
* ``ctx.custom_id`` - The ``custom_id`` of the component
* ``ctx.values`` - A list of strings with the selected values, or the IDs of the selected users, roles or channels. Empty for buttons.
* ``ctx.resolved_values`` - The selected items as objects, in the same order
* ``ctx.message`` - The :class:`Message` that contains the component

Storing values in the custom_id
-------------------------------

A ``custom_id`` can contain a value, such as the ID of an event.
With a regular expression, one handler can process the buttons of all events.

.. code-block:: python

   import re

   events = {1: "Movie night", 2: "Chess tournament"}


   @interaction.command(description="Show the next events")
   async def upcoming(ctx: interaction.ApplicationContext):
       style = discord.ButtonStyle.primary
       buttons = [
           interaction.Button(style, name, custom_id=f"join:{number}")
           for number, name in events.items()
       ]
       await ctx.send("Where do you join?", components=[interaction.ActionRow(buttons)])


   @interaction.detect_component(custom_id=re.compile(r"join:(?P<number>\d+)"))
   async def join(ctx: interaction.ComponentsContext):
       event = events.get(int(ctx.custom_id_match["number"]))
       if event is None:
           await ctx.send("This event is over.", hidden=True)
           return
       await ctx.send(f"{ctx.author.mention} joins: {event}")


   client.add_interaction_command(upcoming)
   client.add_detect_component(join)

The pattern must match the entire ``custom_id``. The match object is available as ``ctx.custom_id_match``, and its groups are strings.
The ``custom_id`` is limited to 100 characters, so store larger data separately and include only its ID.

.. warning::

   The buttons of older messages keep their previous values. Check that the value still exists, as in ``join``.
   The ``custom_id`` is not displayed to users, but can be read by other bots. Do not include confidential information.

Waiting for multiple components
-------------------------------

If a list is passed to :meth:`Client.wait_for_component`, the context of the first used component is returned.

.. code-block:: python

   import asyncio


   @interaction.command(description="Invite the others to a game")
   async def invite(ctx: interaction.ApplicationContext):
       start = interaction.Button(
           discord.ButtonStyle.success, "Start", custom_id="game_start"
       )
       stop = interaction.Button(discord.ButtonStyle.danger, "Stop", custom_id="game_stop")
       row = interaction.ActionRow([start, stop])
       message = await ctx.send("Who wants to play?", components=[row])

       def check(pressed: interaction.ComponentsContext) -> bool:
           return pressed.message.id == message.id and pressed.author == ctx.author

       try:
           pressed = await client.wait_for_component(
               ["game_start", "game_stop"], check=check, timeout=300
           )
       except asyncio.TimeoutError:
           await ctx.edit(content="The game did not start in time.", components=[])
           return
       is_started = pressed.custom_id == "game_start"
       start.disabled = stop.disabled = True
       await pressed.update("Go!" if is_started else "No game today.", components=[row])


   client.add_interaction_command(invite)

* The ``custom_id`` can also be a regular expression, including in a list. The result is available as ``custom_id_match``.
* Without ``check``, components used by any user are accepted, including those in other messages with the same ``custom_id``.
* Without ``timeout``, the function waits until the bot is stopped.

:meth:`Client.wait_for_global_component` waits for components with any ``custom_id`` in all servers.
Always specify a ``check``, such as ``lambda pressed: pressed.message.id == message.id``.

Handler selection order
-----------------------

Each use of a component is handled in one place. The client checks the following handlers from top to bottom and stops at the first match.

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - Handler
     - Skipped if
   * - ``wait_for_component()``
     - The ``custom_id`` does not match, or ``check`` returns ``False``
   * - ``wait_for_global_component()``
     - ``check`` returns ``False``
   * - All ``detect_component`` handlers with an identical ``custom_id``
     - No handler exists
   * - The first registered ``detect_component`` handler with a matching pattern
     - No handler exists
   * - The event ``on_components_cancelled``
     -

In the previous example, ``/invite`` accepts only the buttons clicked by the user of the command. The following handler responds to other users.

.. code-block:: python

   import re


   @interaction.detect_component(custom_id=re.compile("game_(start|stop)"))
   async def not_the_host(ctx: interaction.ComponentsContext):
       await ctx.send("Only the host can decide that.", hidden=True)


   client.add_detect_component(not_the_host)

If the user of ``/invite`` clicks **Start**, it is handled by ``invite``, and ``not_the_host`` is not called.
If another user clicks **Start**, ``check`` returns ``False`` and ``not_the_host`` is called.

* If multiple functions wait for the same component, they are checked in the order in which they started waiting.
* If ``check`` raises an exception, it is raised in the waiting function, and the next handler is checked.
* If multiple handlers have an identical ``custom_id``, all of them are called in the order of registration. The first ``ctx.send()`` is the response, the others are sent as follow-ups.

Handling expired components
---------------------------

If no handler matches, Discord displays that the interaction failed. Respond to such components with a listener.

.. code-block:: python

   @client.listener()
   async def on_components_cancelled(ctx: interaction.ComponentsContext):
       await ctx.send("This does not work any more. Use the command again.", hidden=True)

The following measures reduce the number of expired components.

* Use ``detect_component`` for permanent messages. Waiting functions end when the bot is restarted.
* Remove or disable the components after a ``TimeoutError``, as in ``/invite``.
* If ``check`` rejects users, register a handler that responds to them, such as ``not_the_host``.
* If the ``custom_id`` is changed in the code, keep a handler for the previous value.

The event does not occur for the components of a :class:`discord.ui.View`.
If other components are handled outside of this package, add their ``custom_id`` or a pattern to the list ``client.ignore_component_custom_id``.
For exceptions raised in a handler, see :doc:`guide_events`.

Disabling components
--------------------

``components=[]`` removes all components. To keep them visible, disable them and update the message.
In a ``detect_component`` handler, get the components from ``ctx.message``.

.. code-block:: python

   @interaction.detect_component()
   async def ask_team(ctx: interaction.ComponentsContext):
       components = ctx.message.components
       for path, component in interaction.walk_components(components):
           if getattr(component, "custom_id", None) == ctx.custom_id:
               component.disabled = True
       await ctx.update("The team will write to you soon.", components=components)


   client.add_detect_component(ask_team)

Multiple users can click a button before the message is updated. If only one user is allowed, store the state in the code.

To remove a handler, call ``client.remove_detect_component("ask_team")`` with the ``custom_id`` or pattern of the handler.

See also
--------

* :doc:`api_components` - Arguments of buttons and select menus
* :doc:`guide_components_v2` - Layouts with text, images and components
* :doc:`guide_permissions` - Restricting the use of components
* :doc:`guide_responses` - Editing messages and sending new ones
