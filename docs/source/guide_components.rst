Components
==========

.. currentmodule:: discord.ext.interaction

This guide shows which buttons and select menus a message can have, how to receive them, and who gets a component if several functions want it.

Buttons
-------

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

The two buttons are side by side below the text. **Rules** opens a page.
The function for **Ask the team** is at the end of this guide.

.. photo:: components-row

   Two buttons in one row

.. list-table::
   :header-rows: 1
   :widths: 36 20 44

   * - Style
     - What it needs
     - What happens when it is pressed
   * - ``primary``, ``secondary``, ``success``, ``danger``
     - ``custom_id``
     - The bot receives a :class:`ComponentsContext`.
   * - ``link``
     - ``url``
     - Discord opens the page. The bot is not told.
   * - ``premium``
     - ``sku_id``
     - Discord offers something that your application sells. The bot is not told.

* ``emoji`` takes an emoji as text, ``"<:name:id>"`` for one of a server, or an emoji object of discord.py.
* With ``disabled=True``, a button is grayed out and nobody can press it. Select menus have this argument too.
* ``interaction.Button(sku_id=...)`` is enough for a purchase button. Discord adds the name and the price, so a label or an emoji is an error.

Select menus
------------

.. list-table::
   :header-rows: 1
   :widths: 38 26 36

   * - Menu
     - Users choose from
     - What ``ctx.resolved_values`` has
   * - :class:`Selection`
     - Your own options
     - The same strings as ``ctx.values``
   * - :class:`UserSelection`
     - Users
     - :class:`discord.Member`, or :class:`discord.User` for somebody who is not in the server
   * - :class:`RoleSelection`
     - Roles
     - :class:`discord.Role`
   * - :class:`MentionableSelection`
     - Users and roles
     - Members, users and roles
   * - :class:`ChannelSelection`
     - Channels, only certain kinds with ``channel_types=[discord.ChannelType.text]``
     - The channel, such as a :class:`discord.TextChannel`

A menu can open with entries that are already selected, and allow more than one.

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

``roles`` opens with two roles, and users can select none, or up to five. ``rhythm`` opens with **Every week**.

.. photo:: components-menus

   Both menus with the entries that are already selected

* ``default`` takes objects such as roles, or their IDs, alone or in a list. Only a :class:`Selection` uses ``default=True`` in its :class:`SelectOption`.
* An ID does not tell a :class:`MentionableSelection` whether it is a user or a role. Pass a :class:`SelectDefaultValue`, for example ``SelectDefaultValue(role_id, "role")``.
* Without ``min_values`` and ``max_values``, users choose exactly one entry. The number of defaults has to be in this range too, or creating the menu raises a ``ValueError``.
* With ``min_values=0``, users can remove every entry. ``ctx.values`` is empty then, so ``ctx.values[0]`` fails.

Rows and limits
---------------

Buttons that belong side by side go into one :class:`ActionRow`. Every button without one gets a row of its own.
A select menu always fills a row, so it needs no ``ActionRow``.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What
     - Limit
   * - Rows
     - 5 in a message, each with up to 5 buttons or 1 select menu
   * - ``custom_id``
     - 1 to 100 characters, different for every component of the message
   * - Texts
     - 80 characters on a button, 150 in a ``placeholder``
   * - Options of a :class:`Selection`
     - 25, with 100 characters each for the label, the value and the description

``ctx.send()`` checks this first and raises a :exc:`ComponentError` that says which component is wrong.
:doc:`guide_components_v2` lifts the limit of 5 rows and allows texts between the buttons.

Two ways to receive a component
-------------------------------

.. list-table::
   :header-rows: 1
   :widths: 24 38 38

   * -
     - :func:`detect_component`
     - :meth:`Client.wait_for_component`
   * - How it works
     - A function of its own that answers every time, added with :meth:`Client.add_detect_component`
     - A line in a function, which continues after the first answer
   * - After a restart
     - Still answers old messages
     - Nobody waits any more
   * - What it knows
     - The context, and what you have stored
     - All variables of the function
   * - Use it for
     - Messages that stay: panels, role menus, sign-ups
     - A question to one user who answers within a few minutes

Both give you a :class:`ComponentsContext`, here called ``ctx``.

* ``ctx.author``: who used the component, which can be somebody else than the user of the command
* ``ctx.custom_id``: the ``custom_id`` of the component
* ``ctx.values``: a list of strings, either your own values or the IDs of the chosen users, roles and channels. It is empty for a button.
* ``ctx.resolved_values``: the same as objects, in the same order
* ``ctx.message``: the :class:`Message` with the component

Values in the ``custom_id``
---------------------------

A ``custom_id`` can carry a value, such as the number of an event.
One function with a regular expression then handles the buttons of all events.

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

The pattern has to match the whole ``custom_id``. ``ctx.custom_id_match`` is the match object, and its groups are always text.
Only 100 characters fit, so store longer data yourself and put its number into the ``custom_id``.

.. warning::

   The buttons of old messages keep their old values. Check that the value still exists, as ``join`` does.
   Users do not see the ``custom_id``, but other bots can read it in the message. Do not put secrets into it.

Waiting for one of several components
-------------------------------------

:meth:`Client.wait_for_component` accepts a list and returns the context of the first component that is used.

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

* The ``custom_id`` can also be a pattern, alone or in the list. The result has ``custom_id_match`` then.
* Without ``check``, the function takes the press of anybody, also in other messages with the same ``custom_id``.
* Without ``timeout``, it waits until the bot stops.

:meth:`Client.wait_for_global_component` waits for every ``custom_id``, in all servers of the bot.
Give it a ``check`` such as ``lambda pressed: pressed.message.id == message.id``.

Who gets a component
--------------------

Every press is handled in one place. The client asks from top to bottom, and stops where somebody takes it.

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - Who is asked
     - Goes on to the next if
   * - ``wait_for_component()``
     - the ``custom_id`` differs or ``check`` returns ``False``
   * - ``wait_for_global_component()``
     - ``check`` returns ``False``
   * - All ``detect_component`` functions with exactly this ``custom_id``
     - there is none
   * - The first added ``detect_component`` function with a pattern that matches
     - there is none
   * - The event ``on_components_cancelled``
     -

``/invite`` only takes the buttons from its host. This function answers everybody else.

.. code-block:: python

   import re


   @interaction.detect_component(custom_id=re.compile("game_(start|stop)"))
   async def not_the_host(ctx: interaction.ComponentsContext):
       await ctx.send("Only the host can decide that.", hidden=True)


   client.add_detect_component(not_the_host)

If Mina uses ``/invite`` and presses **Start**, ``invite`` takes it, and ``not_the_host`` is not asked.
If Jun presses **Start**, ``check`` returns ``False``, so ``not_the_host`` answers.

* If several functions wait for the same component, the one that has waited longest is asked first.
* If ``check`` raises an exception, the waiting function receives it, and the next one is asked.
* If several functions have exactly the same ``custom_id``, they all run, in the order they were added. The first ``ctx.send()`` is the response, and every other one sends another message.

Expired components
------------------

If nobody takes a component, Discord tells the user that the interaction failed. A listener can answer instead.

.. code-block:: python

   @client.listener()
   async def on_components_cancelled(ctx: interaction.ComponentsContext):
       await ctx.send("This does not work any more. Use the command again.", hidden=True)

This is how you avoid it:

* Use ``detect_component`` for messages that stay. A waiting function is gone after a restart.
* Remove or disable the components after a ``TimeoutError``, as ``/invite`` does.
* If ``check`` refuses some users, add a function that answers them, such as ``not_the_host``.
* If you change a ``custom_id`` in your code, keep a function for the old one.

The event does not happen for buttons of a :class:`discord.ui.View`, which the client recognizes.
If you answer other components in your own way, add them to the list ``client.ignore_component_custom_id``, as text or as a pattern.
An error in your function causes another event, see :doc:`guide_events`.

Disabling buttons after use
---------------------------

``components=[]`` removes all components. To keep them visible, disable them and send them again.
``/invite`` still has its buttons in variables. A ``detect_component`` function finds them in ``ctx.message``.

.. code-block:: python

   @interaction.detect_component()
   async def ask_team(ctx: interaction.ComponentsContext):
       components = ctx.message.components
       for path, component in interaction.walk_components(components):
           if getattr(component, "custom_id", None) == ctx.custom_id:
               component.disabled = True
       await ctx.update("The team will write to you soon.", components=components)


   client.add_detect_component(ask_team)

Two people can still press at almost the same time, before the message has changed. If only one may win, remember in your code who was first.

``client.remove_detect_component("ask_team")`` removes the function. It takes the ``custom_id`` or pattern that the function was made with.

See also
--------

* :doc:`api_components`: all arguments of the buttons and menus
* :doc:`guide_components_v2`: texts, images and layouts around the buttons
* :doc:`guide_permissions`: who may use a component
* :doc:`guide_responses`: changing the message or sending a new one
