Responses
=========

.. currentmodule:: discord.ext.interaction

Describes how to respond to commands, components and modals, how to edit and delete responses, and the attributes of the context.

Response methods
----------------

.. list-table::
   :header-rows: 1
   :widths: 38 36 26

   * - Method
     - Description
     - Available in
   * - :meth:`ctx.send() <InteractionContext.send>`
     - Sends a message
     - Commands, components, modals
   * - :meth:`ctx.defer() <InteractionContext.defer>`
     - Defers the response and displays that the bot is thinking
     - Commands, components, modals
   * - :meth:`ctx.edit() <InteractionContext.edit>`, :meth:`ctx.delete() <InteractionContext.delete>`, :meth:`ctx.fetch() <InteractionContext.fetch>`
     - Edits, deletes or fetches a sent message
     - Commands, components, modals
   * - :meth:`ctx.update() <ComponentsContext.update>`
     - Edits the message that contains the component
     - Components, and modals opened by a component
   * - :meth:`ctx.defer_update() <ComponentsContext.defer_update>`
     - Defers ``update()``
     - Same as ``update()``
   * - :meth:`ctx.modal() <ApplicationContext.modal>`
     - Opens a modal. See :doc:`guide_modals`
     - Commands, components
   * - :meth:`ctx.launch_activity() <InteractionContext.launch_activity>`
     - Launches the Activity of the bot. See :doc:`guide_activity`
     - Commands, components, modals

Autocomplete can only be responded to with suggestions. See :doc:`guide_autocomplete`.

First response and follow-ups
-----------------------------

Discord accepts one first response for each interaction. Every message sent after it is a *follow-up*.
Both are sent with ``ctx.send()``, and the package determines the type automatically.

.. code-block:: python

   import asyncio


   @interaction.command(description="Start a race")
   async def race(ctx: interaction.ApplicationContext):
       await ctx.send("Ready?")
       await asyncio.sleep(3)
       await ctx.send("Go!")


   client.add_interaction_command(race)

"Ready?" is the first response, and "Go!" is sent as a follow-up after 3 seconds.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Previously called method
     - Behavior of ``ctx.send()``
   * - None
     - Sends the first response
   * - ``ctx.defer()``
     - Replaces the thinking state with the message. ``ctx.edit()`` behaves in the same way.
   * - ``ctx.defer_update()``
     - Sends a new message. The message with the component remains unchanged.
   * - Other responses
     - Sends a follow-up

The following time limits apply from the moment the user uses the command or component.

.. list-table::
   :header-rows: 1
   :widths: 75 25

   * - Operation
     - Time limit
   * - First response, including ``ctx.defer()``, ``ctx.defer_update()`` and ``ctx.modal()``
     - 3 seconds
   * - Response after deferring, follow-ups, editing and deleting
     - 15 minutes

To send a message after 15 minutes, use a channel message. See :doc:`guide_messages`.

Content of a message
--------------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Argument of ``ctx.send()``
     - Description
   * - ``content``
     - The text of the message, up to 2000 characters. First positional argument.
   * - ``embed`` or ``embeds``
     - A :class:`discord.Embed`, or a list of up to 10. Up to 6000 characters in total.
   * - ``file`` or ``files``
     - A :class:`discord.File`, or a list of up to 10
   * - ``components``
     - A list of :doc:`buttons and select menus <guide_components>` or :doc:`layout components <guide_components_v2>`
   * - ``poll``
     - A :class:`discord.Poll`
   * - ``hidden``
     - If ``True``, the message is visible only to the user.
   * - ``silent``
     - If ``True``, the message is sent without push and desktop notifications.
   * - ``allowed_mentions``
     - The mentions that trigger a notification (:class:`discord.AllowedMentions`)
   * - ``suppress_embeds``
     - If ``True``, all embeds including link previews are hidden.
   * - ``delete_after``
     - The number of seconds after which the message is deleted, within the limit of 15 minutes.
   * - ``tts``
     - If ``True``, the message is read out with text-to-speech.

``embed`` and ``embeds``, and ``file`` and ``files``, cannot be used together. A message with layout components cannot contain ``content``, embeds or a poll.

Embeds
``````

.. code-block:: python

   @interaction.command(description="Show facts about this server")
   @interaction.permission.guild_only()
   async def server_info(ctx: interaction.ApplicationContext):
       created = discord.utils.format_dt(ctx.guild.created_at, "D")
       embed = discord.Embed(title=ctx.guild.name, colour=discord.Colour.blurple())
       embed.add_field(name="Members", value=ctx.guild.member_count)
       embed.add_field(name="Created", value=created)
       await ctx.send(embed=embed)


   client.add_interaction_command(server_info)

The example sends an embed with the name of the server as its title and two fields.

.. photo:: responses-embed

   The embed sent by ``/server_info``

Files
`````

``discord.File`` takes a file path, such as ``discord.File("rules.pdf")``, or data in memory.

.. code-block:: python

   import io


   @interaction.command(description="Get the roles of this server as a file")
   @interaction.permission.guild_only()
   async def role_list(ctx: interaction.ApplicationContext):
       names = "\n".join(role.name for role in ctx.guild.roles)
       file = discord.File(io.BytesIO(names.encode()), filename="roles.txt")
       await ctx.send("These are all roles.", file=file)


   client.add_interaction_command(role_list)

* A ``discord.File`` is closed after it is sent, so create a new object for each message.
* The maximum size of a file is ``ctx.attachment_size_limit`` bytes, which depends on the user and the server.
* To display an uploaded image in an embed, send both in the same message and specify the name of the file: ``embed.set_image(url="attachment://chart.png")``.

Polls
`````

.. code-block:: python

   import datetime


   @interaction.command(description="Ask when the next event should be")
   async def event_day(ctx: interaction.ApplicationContext):
       two_days = datetime.timedelta(days=2)
       poll = discord.Poll("When do you have time?", duration=two_days, multiple=True)
       poll.add_answer(text="Friday evening")
       poll.add_answer(text="Saturday afternoon", emoji="☀️")
       await ctx.send(poll=poll, silent=True)


   client.add_interaction_command(event_day)

``multiple=True`` allows multiple answers. A poll cannot be edited after it is sent.

* Question: up to 300 characters
* Answers: up to 10, with up to 55 characters each
* Duration: up to 32 days

.. photo:: responses-poll

   The poll sent by ``/event_day``

Mentions
````````

In a response, mentions of users trigger a notification. Mentions of roles and ``@everyone`` are displayed, but do not trigger a notification.

* ``allowed_mentions=discord.AllowedMentions(roles=True)`` - Also notifies the mentioned roles.
* ``allowed_mentions=discord.AllowedMentions.none()`` - Disables all notifications. Recommended for text entered by users.
* ``interaction.Client(allowed_mentions=...)`` - Specifies the default for all messages.

Hidden responses
----------------

``hidden`` is specified when a message is sent and cannot be changed afterwards. It can be different for each follow-up.

.. code-block:: python

   @interaction.command(description="Suggest an idea for the server")
   async def suggest(ctx: interaction.ApplicationContext, idea: str):
       nobody = discord.AllowedMentions.none()
       await ctx.send(f"New idea: {idea}", allowed_mentions=nobody)
       await ctx.send("Thank you! The team reads all ideas.", hidden=True)


   client.add_interaction_command(suggest)

In the example, the idea is visible to everyone, and the confirmation only to the user.

For a deferred response, the visibility is determined by ``ctx.defer()``.

* After ``ctx.defer(hidden=True)``, the response is hidden. ``hidden=True`` is not required in ``ctx.send()``.
* After ``ctx.defer()``, the response is visible to everyone. ``ctx.send("...", hidden=True)`` raises a ``RuntimeError`` and no message is sent.

Editing and deleting responses
------------------------------

Without an ID, ``ctx.edit()`` and ``ctx.delete()`` apply to the first response.
For a follow-up, pass the ID of the message returned by ``ctx.send()``.

.. code-block:: python

   import asyncio


   @interaction.command(description="Open the registration for a tournament")
   async def tournament(ctx: interaction.ApplicationContext):
       form = interaction.Button(
           discord.ButtonStyle.link, "Sign up", url="https://example.com/tournament"
       )
       await ctx.send("The registration is open.", components=[form])
       note = await ctx.send("It closes in 10 minutes.", hidden=True)

       await asyncio.sleep(300)
       await ctx.edit(note.id, content="It closes in 5 minutes.")
       await asyncio.sleep(300)
       await ctx.edit(content="The registration is closed.", components=[])
       await ctx.delete(note.id)


   client.add_interaction_command(tournament)

After 10 minutes, the content of the first message is changed, its button is removed, and the hidden follow-up is deleted.

Only the specified arguments are changed. This also applies to ``ctx.update()``. To remove an element, pass an empty value.

* ``content=None`` removes the content, ``embed=None`` all embeds, and ``components=[]`` all components.
* ``attachments`` of ``ctx.edit()`` specifies all files of the edited message. ``[]`` removes all files, and ``[*message.attachments, discord.File("photo.png")]`` adds a file to the existing ones.
* ``ctx.update()`` uses ``file`` and ``files`` instead, which replace the existing files. ``files=[]`` removes all files.

``ctx.send()``, ``ctx.edit()`` and ``ctx.fetch()`` return a :class:`Message`.
The methods of this object, such as ``message.edit()``, are not subject to the limit of 15 minutes. They require access to the channel and are not available for hidden messages. See :doc:`guide_messages`.

Editing the message of a component
----------------------------------

``ctx.update()`` always edits the message that contains the component, regardless of previous responses.

.. code-block:: python

   @interaction.command(description="Ask the team for help")
   async def ticket(ctx: interaction.ApplicationContext, question: str):
       button = interaction.Button(
           discord.ButtonStyle.primary, "I take care of it", custom_id="ticket_take"
       )
       await ctx.send(f"Ticket: {question}", components=[button])


   @interaction.detect_component(custom_id="ticket_take")
   async def take_ticket(ctx: interaction.ComponentsContext):
       await ctx.update(components=[])
       await ctx.send(f"{ctx.author.mention} takes care of it.")


   client.add_interaction_command(ticket)
   client.add_detect_component(take_ticket)

When the button is clicked, it is removed from the message and the content remains. The user who clicked it is announced in a new message.

In contrast, ``ctx.edit()`` and ``ctx.delete()`` without an ID apply to the first response, so the target depends on the method used for it.

.. list-table::
   :header-rows: 1
   :widths: 30 35 35

   * - First response
     - Target of ``ctx.update()``
     - Target of ``ctx.edit()`` and ``ctx.delete()``
   * - No response yet
     - Message with the component
     - None (fails)
   * - ``ctx.update()``, ``ctx.defer_update()``
     - Message with the component
     - Message with the component
   * - ``ctx.send()``
     - Message with the component
     - New message
   * - ``ctx.defer()``
     - Raises a ``RuntimeError`` until ``ctx.send()`` is called
     - New message
   * - ``ctx.modal()``
     - Message with the component
     - None (fails)

* ``ctx.defer()`` is used for a new message. If editing the message takes longer than 3 seconds, call ``ctx.defer_update()`` first. No loading state is displayed to the user in this case.
* To delete the message with the component, such as for a **Close** button, call ``ctx.defer_update()`` and then ``ctx.delete()``.
* ``ctx.update()`` has no return value. ``ctx.message`` is the message at the time the component was used.
* If a modal was opened by a command, ``ctx.message`` of the modal is ``None``, and ``ctx.update()`` raises a ``RuntimeError``.

Checking the response state
---------------------------

``ctx.send()`` can be called at any time. Methods that must be the first response raise an exception if the interaction has already been responded to.

.. list-table::
   :header-rows: 1
   :widths: 44 28 28

   * - Method
     - Response deferred
     - Already responded
   * - ``ctx.defer()``, ``ctx.defer_update()``
     - :exc:`AlreadyDeferred`
     - ``RuntimeError``
   * - ``ctx.modal()``, ``ctx.launch_activity()``
     - ``RuntimeError``
     - ``RuntimeError``

The state is available as the following attributes.

* ``ctx.deferred`` - ``True`` while the response is deferred and not yet sent
* ``ctx.responded`` - ``True`` after a response was sent

In a function shared by multiple commands, check ``if not (ctx.deferred or ctx.responded):`` before calling ``ctx.defer()``.

Follow-up limit of user installations
-------------------------------------

If the bot is installed only by the user and not in the server, up to five follow-ups can be sent. The first response is not counted.
The remaining number is available as ``ctx.followup_remaining``, which is ``None`` if there is no limit.

Calling ``ctx.send()`` after the limit is reached raises a :exc:`discord.HTTPException`. Combine long lists in a single message.

Attributes of the context
-------------------------

The following attributes are common to all contexts. For the attributes of commands, components and modals, see :doc:`api_context`.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Attribute
     - Description
   * - ``ctx.author``
     - The user who used the command or component, or submitted the modal
   * - ``ctx.guild``, ``ctx.guild_id``
     - The server and its ID
   * - ``ctx.channel``, ``ctx.channel_id``
     - The channel or thread and its ID
   * - ``ctx.me``
     - The bot as a member of the server
   * - ``ctx.created_at``
     - The time of the interaction, a timezone-aware ``datetime``
   * - ``ctx.locale``, ``ctx.guild_locale``
     - The language of the user and of the server. See :doc:`guide_localization`
   * - ``ctx.permissions``, ``ctx.app_permissions``
     - The permissions of the user and of the bot in the channel. See :doc:`guide_permissions`
   * - ``ctx.context``
     - The type of the place, a value of :class:`ApplicationContextType`
   * - ``ctx.entitlements``
     - The purchases and subscriptions of the user and the server, a list of :class:`discord.Entitlement`
   * - ``ctx.attachment_size_limit``
     - The maximum size of a file in bytes
   * - ``ctx.command_guild_id``
     - The ID of the server in which the command is registered, or ``None`` for a global command. See :doc:`guide_guild_commands`
   * - ``ctx.voice_client``
     - The voice connection of the bot in the server, or ``None``
   * - ``ctx.client``, ``ctx.interaction``
     - The client and the :class:`discord.Interaction`
   * - ``ctx.envelope``
     - The raw data sent by Discord (read-only)

.. code-block:: python

   @interaction.command(description="Show what the team needs to know for a bug report")
   async def bug_info(ctx: interaction.ApplicationContext):
       place = "Direct message" if ctx.guild_id is None else f"Server {ctx.guild_id}"
       megabytes = ctx.attachment_size_limit // 1024**2
       text = f"{place}\nLanguage: {ctx.locale}\nFiles: up to {megabytes} MB"
       await ctx.send(text, hidden=True)


   client.add_interaction_command(bug_info)

The example responds with three lines, such as "Direct message", "Language: en-US" and "Files: up to 20 MB".

The values of some attributes depend on the place.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Place
     - Values
   * - DM
     - ``ctx.guild``, ``ctx.guild_id`` and ``ctx.guild_locale`` are ``None``. ``ctx.author`` is a :class:`discord.User`, ``ctx.me`` is ``client.user``, and ``ctx.permissions`` is empty.
   * - Thread
     - ``ctx.channel`` is a :class:`discord.Thread`. The parent channel is ``ctx.channel.parent``.
   * - Server without the bot (user installation)
     - ``ctx.guild`` is ``None``, but ``ctx.guild_id`` is available. ``ctx.author`` and ``ctx.me`` are the same as in DMs. Information about the member is available in the raw data, such as ``ctx.envelope.member.nick``.

The attributes of ``ctx.envelope`` correspond to the `Discord documentation <https://docs.discord.com/developers/interactions/receiving-and-responding>`__. Attributes that do not exist are ``None``.

.. warning::

   ``ctx.envelope`` contains the token of the interaction. Do not send the entire object to a channel.

See also
--------

* :doc:`api_context` - Methods and attributes of the contexts
* :doc:`guide_components` - Creating and handling buttons and select menus
* :doc:`guide_messages` - Messages that are not a response
