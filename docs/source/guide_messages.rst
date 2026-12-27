Channel messages
================

.. currentmodule:: discord.ext.interaction

Sends messages with components to a channel, independent of an interaction, and reads the components of received messages.

Methods for sending
-------------------

Responses to an interaction are only available for 15 minutes. For permanent panels, welcome messages and reminders, send a message to the channel.

``send()`` of the channels of discord.py does not support the components of this package, and ``channel.send(components=[...])`` raises ``TypeError: Messageable.send() got an unexpected keyword argument 'components'``.
Use one of the following methods.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Available object
     - Method
   * - Context of a command, component or modal
     - ``ctx.send()``. See :doc:`guide_responses`
   * - Channel
     - :class:`MessageTransferable`
   * - :class:`Message`, such as the return value of ``ctx.send()``, ``ctx.message`` or ``ctx.target``
     - :meth:`message.send() <Message.send>` or :meth:`message.reply() <Message.reply>`
   * - :class:`discord.Message`, such as the return value of ``channel.fetch_message()``
     - Convert it with ``message = interaction.Message.from_message(message)`` and use the methods above

Sending to a channel
--------------------

The following command sends a panel to the selected channel. Threads are supported as well.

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

A message with the content "Do you need help?" and a button is sent to the channel. The button is handled in the same way as the button of a response, including after a restart. See :doc:`guide_components`.

.. note::

   ``client._connection`` is the connection state of discord.py. As discord.py provides no public attribute for it, using this private attribute is required.
   In a cog, use ``ctx.client._connection``. It is not required if a :class:`Message` is available.

``sender.send()`` returns the sent :class:`Message`. It takes the same arguments as ``ctx.send()`` except ``hidden``, and the following additional arguments.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Argument
     - Description
   * - ``reference``
     - The message to reply to
   * - ``mention_author``
     - Whether to notify the author of the message that is replied to
   * - ``stickers``
     - A list of up to 3 stickers
   * - ``nonce``
     - A string of up to 25 characters that prevents duplicates. If the same value is used again within a few minutes, Discord does not create a new message.

.. warning::

   Unlike in a response, mentions of roles and ``@everyone`` trigger notifications if the bot has the permission.
   For text entered by users, specify ``allowed_mentions=discord.AllowedMentions.none()``.

Replying to a message
---------------------

``message.reply()`` sends a reply to the message in the same channel.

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

The example sends a reply after one hour, when ``ctx.send()`` is no longer available.

* ``mention_author`` specifies whether the author of the original message is notified.
* ``message.send()`` takes the same arguments and sends a message that is not a reply.
* To reply with ``MessageTransferable``, specify ``reference=message``. Passing only an ID raises a ``TypeError``.
* If the original message may have been deleted, specify ``reference=message.to_reference(fail_if_not_exists=False)``. The message is then sent as a regular message instead of raising an error.

Editing a message
-----------------

Edit a :class:`Message` with :meth:`message.edit() <Message.edit>`.
For messages sent earlier, only the ID of the message and the channel are required. Store ``panel.id`` and ``panel.channel.id`` after sending.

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

The example changes the content of the panel and removes its button.

* Only the specified arguments are changed. To remove an element, specify ``content=None``, ``embed=None``, ``attachments=[]`` or ``components=[]``.
* ``attachments`` specifies all files of the edited message, ``attachment`` a single file.
* ``edit()`` returns the edited :class:`Message`. The original object is not updated.
* A bot can only edit its own messages.

Sending a direct message
------------------------

Direct messages are also sent to a channel. ``create_dm()`` returns the DM channel of the user.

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

* If the user does not accept direct messages, :exc:`discord.Forbidden` is raised and must be handled.
* Pass the DM channel to ``MessageTransferable``, not the member. The ID of a member is not a channel ID.
* For components of a direct message, ``ctx.guild`` is ``None``.

Reading the components of a message
-----------------------------------

The event ``on_interaction_message`` corresponds to ``on_message`` of discord.py. ``message.components`` contains the component classes of this package.
The following example prints the link buttons of messages sent by others.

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

If another bot sends a message with the button **Tickets**, the output is, for example, ``Event Bot#1234: Tickets https://example.com/tickets``.

The *message content intent* is required. Enable it under **Privileged Gateway Intents** on the **Bot** page of the Developer Portal, and in the code.

* If it is not enabled in the Developer Portal, the bot does not start and :exc:`discord.PrivilegedIntentsRequired` is raised.
* If it is not enabled in the code, ``content``, ``components``, ``embeds``, ``attachments`` and ``poll`` are empty.

The content of the following messages is available without the intent.

* Messages sent by the bot, and messages that mention the bot
* Direct messages to the bot
* The target of a message command (``ctx.target``)

The event occurs only for new messages. For older messages, use ``interaction.Message.from_message(await channel.fetch_message(message_id))``.
In this case, components that are not supported by discord.py are not included.

Resending components
--------------------

The components of a received message can be sent again without conversion. The following command moves a panel to the end of the channel.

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

The ``custom_id`` of the buttons is unchanged, so the same handlers are called.

* If the original message was sent by another bot, the handlers for the buttons must be defined in the bot that sends the copy.
* Files are not included. To copy them, add ``files=[await x.to_file() for x in old.attachments]``.
* Unsupported components are represented as :class:`UnknownComponent` and sent unchanged. The JSON is available as ``data``.

Required permissions
--------------------

The bot requires the following permissions in the channel. For the names, see :class:`discord.Permissions`.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Operation
     - Permission
   * - Sending messages
     - ``view_channel``, ``send_messages``
   * - Sending messages in threads
     - ``view_channel``, ``send_messages_in_threads``
   * - Replying and fetching older messages
     - ``read_message_history``
   * - Files, embeds, polls
     - ``attach_files``, ``embed_links``, ``send_polls``
   * - Notifying roles and ``@everyone``
     - ``mention_everyone``
   * - Deleting messages of others
     - ``manage_messages``

If a permission is missing, :exc:`discord.Forbidden` is raised, such as ``403 Forbidden (error code: 50013): Missing Permissions``.
To check the permissions in advance, use ``channel.permissions_for(channel.guild.me).send_messages``.

See also
--------

* :doc:`api_messages` - Reference of the message classes
* :doc:`guide_components` - Creating and handling buttons and select menus
* :doc:`guide_responses` - Responses to interactions
