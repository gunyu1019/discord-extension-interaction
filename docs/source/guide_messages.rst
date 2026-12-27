Channel messages
================

.. currentmodule:: discord.ext.interaction

This guide shows how to send buttons and menus in messages that do not answer a command, and how to read them in messages that others have sent.

When you need it
----------------

A response belongs to a command, a button or a modal, and ends after 15 minutes.
A panel that stays in a channel, a welcome message or a reminder is a normal message instead.

``send()`` of discord.py's channels does not know the components of this package.
``channel.send(components=[...])`` raises ``TypeError: Messageable.send() got an unexpected keyword argument 'components'``.
Use one of these instead.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - What you have
     - How you send
   * - The context of a command, button or modal
     - ``ctx.send()`` for a response, see :doc:`guide_responses`
   * - A channel
     - :class:`MessageTransferable`
   * - A :class:`Message`, such as the one that ``ctx.send()`` returns, ``ctx.message`` or ``ctx.target``
     - :meth:`message.send() <Message.send>` or :meth:`message.reply() <Message.reply>`
   * - A :class:`discord.Message`, for example from ``channel.fetch_message()``
     - The same, after ``message = interaction.Message.from_message(message)``

Sending to a channel
--------------------

This command puts a panel into the channel that the user chooses. A thread works in the same way.

.. code-block:: python

   @interaction.command(description="Put the help panel into a channel")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_guild=True)
   async def help_panel(ctx: interaction.ApplicationContext, channel: discord.TextChannel):
       button = interaction.Button(
           discord.ButtonStyle.primary, "Call the team", custom_id="call_team"
       )
       sender = interaction.MessageTransferable(client._connection, channel)
       panel = await sender.send("Do you need help?", components=[button])
       await ctx.send(f"The panel is here: {panel.jump_url}", hidden=True)


   @interaction.detect_component(custom_id="call_team")
   async def call_team(ctx: interaction.ComponentsContext):
       await ctx.send(f"{ctx.author.mention} needs help.")


   client.add_interaction_command(help_panel)
   client.add_detect_component(call_team)

The chosen channel shows "Do you need help?" with a button. It works like the button of a response, also after a restart of the bot. See :doc:`guide_components`.

.. note::

   ``client._connection`` is the connection to Discord. discord.py has no public name for it, so this is the one place where you need a name that begins with an underscore.
   In a cog, it is ``ctx.client._connection``. With a :class:`Message` you do not need it.

``sender.send()`` has the arguments of ``ctx.send()`` except ``hidden``, because everyone in the channel sees the message. It has these in addition.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Argument
     - What it is for
   * - ``reference``
     - The message that this one replies to
   * - ``mention_author``
     - Whether the author of that message is notified
   * - ``stickers``
     - A list with up to 3 stickers
   * - ``nonce``
     - A text with up to 25 characters. Discord does not create a second message with the same one within a few minutes.

It returns the :class:`Message` that was sent.

.. warning::

   Mentions of roles and ``@everyone`` notify people here, unlike in a response, as far as the bot is allowed to do that.
   Pass ``allowed_mentions=discord.AllowedMentions.none()`` if the text comes from a user.

Replying to a message
---------------------

``message.reply()`` sends to the same channel and shows which message it belongs to.

.. code-block:: python

   import asyncio


   @interaction.command(description="Get a reminder in an hour to take a break")
   async def break_time(ctx: interaction.ApplicationContext):
       message = await ctx.send("I will remind you in an hour.")
       await asyncio.sleep(3600)
       button = interaction.Button(
           discord.ButtonStyle.success, "Thanks", custom_id="break_thanks"
       )
       text = f"{ctx.author.mention}, take a break!"
       await message.reply(text, components=[button])


   @interaction.detect_component(custom_id="break_thanks")
   async def break_thanks(ctx: interaction.ComponentsContext):
       await ctx.update(components=[])


   client.add_interaction_command(break_time)
   client.add_detect_component(break_thanks)

After an hour, ``ctx.send()`` would be too late, but ``message.reply()`` still works.

* ``mention_author=True`` or ``mention_author=False`` decides whether the author of the message that you reply to is notified.
* ``message.send()`` has the same arguments and sends without a reply.
* With ``MessageTransferable``, pass the message as ``reference=message``. An ID alone raises a ``TypeError``.
* If the message may be deleted by then, ``reference=message.to_reference(fail_if_not_exists=False)`` sends a normal message instead of raising an error.

Editing a message
-----------------

If you have the :class:`Message`, call :meth:`message.edit() <Message.edit>`.
For an older message, its ID and the ID of its channel are enough. Save them when you send it, as ``panel.id`` and ``panel.channel.id``.

.. code-block:: python

   CHANNEL_ID = 123456789012345678
   PANEL_ID = 123456789012345678


   @interaction.command(description="Close the help panel")
   @interaction.permission.has_permission(manage_guild=True)
   async def close_panel(ctx: interaction.ApplicationContext):
       channel = ctx.client.get_partial_messageable(CHANNEL_ID)
       panel = interaction.MessageEditable(channel, PANEL_ID)
       await panel.edit("The team is on holiday.", components=[])
       await ctx.send("The panel is closed.", hidden=True)


   client.add_interaction_command(close_panel)

The panel has a new text, and its button is gone.

* Only what you pass is changed. ``content=None``, ``embed=None``, ``attachments=[]`` and ``components=[]`` remove something.
* ``attachments`` is the list of all files that the message has afterwards, and ``attachment`` is the only one.
* ``edit()`` returns the changed :class:`Message`. The object that you had before stays as it was.
* A bot can only edit its own messages.

Direct messages
---------------

A direct message is sent to a channel as well. ``create_dm()`` gets the one between the bot and the user.

.. code-block:: python

   @interaction.command(description="Invite a member to the team")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_guild=True)
   async def invite(ctx: interaction.ApplicationContext, member: discord.Member):
       await ctx.defer(hidden=True)
       button = interaction.Button(
           discord.ButtonStyle.success, "Accept", custom_id="team_accept"
       )
       text = f"You are invited to the team of {ctx.guild.name}."
       try:
           channel = await member.create_dm()
           sender = interaction.MessageTransferable(client._connection, channel)
           await sender.send(text, components=[button])
       except discord.Forbidden:
           await ctx.send("This member does not accept messages from me.")
       else:
           await ctx.send("The invitation was sent.")


   @interaction.detect_component(custom_id="team_accept")
   async def accept(ctx: interaction.ComponentsContext):
       await ctx.update("Welcome to the team!", components=[])


   client.add_interaction_command(invite)
   client.add_detect_component(accept)

* Users can refuse direct messages, so always expect :exc:`discord.Forbidden`.
* Pass the channel to ``MessageTransferable``, not the member. The ID of a member is not the ID of a channel, and Discord would not find it.
* ``ctx.guild`` is ``None`` when the button is pressed, because the message is not in a server.

Reading the components of a message
-----------------------------------

The event ``on_interaction_message`` is the same as ``on_message`` of discord.py, but ``message.components`` has the classes of this package.
This bot prints the link buttons in the messages of others.

.. code-block:: python

   intents = discord.Intents.default()
   intents.message_content = True
   client = interaction.Client(global_sync_command=True, intents=intents)


   @client.listener()
   async def on_interaction_message(message: interaction.Message):
       if message.author == client.user:
           return
       for row in message.components:
           for item in getattr(row, "components", []):
               if isinstance(item, interaction.Button) and item.url:
                   print(f"{message.author}: {item.label} {item.url}")

If another bot sends a button **Tickets**, the terminal shows, for example, ``Event Bot#1234: Tickets https://example.com/tickets``.

This needs the *message content intent*. Turn it on in the Developer Portal, on the **Bot** page under **Privileged Gateway Intents**, and in the code as above.
Without the first one, the bot does not start and raises :exc:`discord.PrivilegedIntentsRequired`.
Without the second one, ``content``, ``components``, ``embeds``, ``attachments`` and ``poll`` are empty, except in these messages:

* Messages of the bot itself, and messages that mention it
* Direct messages to the bot
* The message that a message command was used on, ``ctx.target``

The event happens for new messages. For an older one, use ``interaction.Message.from_message(await channel.fetch_message(message_id))``.
Components that discord.py does not know are missing there.

Sending a received message again
--------------------------------

The components that you have read can be sent as they are. This command moves an old panel to the bottom of the channel.

.. code-block:: python

   @interaction.message(name="Move to the bottom")
   @interaction.permission.has_permission(manage_messages=True)
   async def move_down(ctx: interaction.MessageCommandContext):
       await ctx.defer(hidden=True)
       old = ctx.target
       if old.author != ctx.client.user:
           await ctx.send("I can only move my own messages.")
           return
       await old.send(old.content, embeds=old.embeds, components=old.components)
       await old.delete()
       await ctx.send("Moved.")


   client.add_interaction_command(move_down)

The buttons keep their ``custom_id``, so the same functions answer them.

* The copy belongs to your bot, also if another bot has sent the original. Your bot then needs functions for its buttons.
* Files are not copied. Add ``files=[await x.to_file() for x in old.attachments]`` for them.
* A type of component that this package does not know becomes an :class:`UnknownComponent`. It is sent again without a change, and its ``data`` is the JSON from Discord.

Permissions of the bot
----------------------

For these messages, the bot needs permissions in the channel. The names are those of :class:`discord.Permissions`.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - What the bot does
     - Permission
   * - Sending
     - ``view_channel``, ``send_messages``
   * - Sending in a thread
     - ``view_channel``, ``send_messages_in_threads``
   * - Replying, and reading older messages
     - ``read_message_history``
   * - Files, embeds, polls
     - ``attach_files``, ``embed_links``, ``send_polls``
   * - Notifying roles and ``@everyone``
     - ``mention_everyone``
   * - Deleting messages of others
     - ``manage_messages``

Without them, Discord refuses the message with a :exc:`discord.Forbidden`, such as ``403 Forbidden (error code: 50013): Missing Permissions``.
To check it before, use ``channel.permissions_for(channel.guild.me).send_messages``.

See also
--------

* :doc:`api_messages`: all arguments of the classes
* :doc:`guide_components`: buttons and menus, and how to react to them
* :doc:`guide_responses`: messages that answer a command, a button or a modal
