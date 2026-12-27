Responses
=========

.. currentmodule:: discord.ext.interaction

This guide shows everything that commands, buttons and modals can answer with, and how to change or delete an answer later.
The last part lists what the context knows about the user and the place.

Ways to respond
---------------

.. list-table::
   :header-rows: 1
   :widths: 38 36 26

   * - Method
     - What it does
     - Where
   * - :meth:`ctx.send() <InteractionContext.send>`
     - Sends a message
     - Commands, components, modals
   * - :meth:`ctx.defer() <InteractionContext.defer>`
     - Shows that the bot is thinking, until the answer follows
     - Commands, components, modals
   * - :meth:`ctx.edit() <InteractionContext.edit>`, :meth:`ctx.delete() <InteractionContext.delete>`, :meth:`ctx.fetch() <InteractionContext.fetch>`
     - Changes, deletes or gets a message that was sent
     - Commands, components, modals
   * - :meth:`ctx.update() <ComponentsContext.update>`
     - Changes the message that has the button or menu
     - Components, and modals that a component has opened
   * - :meth:`ctx.defer_update() <ComponentsContext.defer_update>`
     - Announces an ``update()`` that takes longer
     - The same as ``update()``
   * - :meth:`ctx.modal() <ApplicationContext.modal>`
     - Opens a modal, see :doc:`guide_modals`
     - Commands, components
   * - :meth:`ctx.launch_activity() <InteractionContext.launch_activity>`
     - Opens the Activity of the bot, see :doc:`guide_activity`
     - Commands, components, modals

An option with autocomplete is answered with suggestions only, see :doc:`guide_autocomplete`.

First response and follow-ups
-----------------------------

Discord expects one first response. Every message after it is a *follow-up*.
You call ``ctx.send()`` for both, and the package decides which one it is.

.. code-block:: python

   import asyncio


   @interaction.command(description="Start a race")
   async def race(ctx: interaction.ApplicationContext):
       await ctx.send("Ready?")
       await asyncio.sleep(3)
       await ctx.send("Go!")


   client.add_interaction_command(race)

"Ready?" is the response to the command. Three seconds later, "Go!" appears as a message of its own.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What was called before
     - What ``ctx.send()`` does
   * - Nothing
     - It sends the first response.
   * - ``ctx.defer()``
     - It puts the answer in the place where the bot is thinking. ``ctx.edit()`` does the same.
   * - ``ctx.defer_update()``
     - It sends a new message. The message with the button stays as it is.
   * - Another response
     - It sends a follow-up.

There are two time limits, and both start when the user does something.

.. list-table::
   :header-rows: 1
   :widths: 75 25

   * - What
     - Time
   * - The first response, also ``ctx.defer()``, ``ctx.defer_update()`` and ``ctx.modal()``
     - 3 seconds
   * - Everything else: the answer after deferring, follow-ups, editing and deleting
     - 15 minutes

If something has to happen later than that, send a normal message to the channel. :doc:`guide_messages` shows how.

What a message can contain
--------------------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Argument of ``ctx.send()``
     - What it is for
   * - ``content``
     - The text, up to 2000 characters. It is the first argument, so you can leave out the name.
   * - ``embed`` or ``embeds``
     - One :class:`discord.Embed`, or a list with up to 10. All of them together can have 6000 characters.
   * - ``file`` or ``files``
     - One :class:`discord.File`, or a list with up to 10
   * - ``components``
     - A list of :doc:`buttons and menus <guide_components>` or :doc:`layouts <guide_components_v2>`
   * - ``poll``
     - A :class:`discord.Poll`
   * - ``hidden``
     - ``True`` shows the message only to the user.
   * - ``silent``
     - ``True`` sends the message without a push or desktop notification.
   * - ``allowed_mentions``
     - Who is notified by the mentions in the message, a :class:`discord.AllowedMentions`
   * - ``suppress_embeds``
     - ``True`` hides all embeds, also the previews of links.
   * - ``delete_after``
     - The number of seconds after which the message is deleted. It has to be within the 15 minutes.
   * - ``tts``
     - ``True`` has the message read out by text-to-speech.

You can combine them, but not ``embed`` with ``embeds`` or ``file`` with ``files``. A message with a layout has no ``content``, embeds or poll.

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

The answer is a box with a blue bar at the side, the name of the server as its title, and two fields below it.

.. photo:: responses-embed

   The embed of ``/server_info``

Files
`````

``discord.File`` takes the path of a file, such as ``discord.File("rules.pdf")``, or data from the memory.

.. code-block:: python

   import io


   @interaction.command(description="Get the roles of this server as a file")
   @interaction.permission.guild_only()
   async def role_list(ctx: interaction.ApplicationContext):
       names = "\n".join(role.name for role in ctx.guild.roles)
       file = discord.File(io.BytesIO(names.encode()), filename="roles.txt")
       await ctx.send("These are all roles.", file=file)


   client.add_interaction_command(role_list)

* Create a new ``discord.File`` for every message, because sending one closes it.
* Each file can have up to ``ctx.attachment_size_limit`` bytes, which depends on the user and the server.
* For an image in an embed, send both together and write ``embed.set_image(url="attachment://chart.png")`` with the name of the file.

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

With ``multiple=True``, everyone can choose several answers.
A poll has up to 300 characters for the question and up to 10 answers with 55 characters each, and it ends after 32 days at the latest.
It can not be changed after it was sent.

.. photo:: responses-poll

   The poll of ``/event_day``

Mentions
````````

Mentions of users notify them. Mentions of roles and ``@everyone`` appear in a response, but notify nobody.

* ``allowed_mentions=discord.AllowedMentions(roles=True)`` notifies the mentioned roles as well.
* ``allowed_mentions=discord.AllowedMentions.none()`` notifies nobody. Use it if the text comes from a user.
* ``interaction.Client(allowed_mentions=...)`` sets the default for all messages.

Hidden responses
----------------

Whether a message is hidden is decided when it is sent, and can not be changed later. Each follow-up can be different.

.. code-block:: python

   @interaction.command(description="Suggest an idea for the server")
   async def suggest(ctx: interaction.ApplicationContext, idea: str):
       nobody = discord.AllowedMentions.none()
       await ctx.send(f"New idea: {idea}", allowed_mentions=nobody)
       await ctx.send("Thank you! The team reads all ideas.", hidden=True)


   client.add_interaction_command(suggest)

Everyone sees the idea. Only the user sees the thanks.

A deferred response is decided by ``ctx.defer()``, because the message is already there while the bot is thinking.

* After ``ctx.defer(hidden=True)``, the answer is hidden. ``ctx.send()`` does not need ``hidden=True`` any more.
* After ``ctx.defer()``, the answer is for everyone. ``ctx.send("...", hidden=True)`` raises a ``RuntimeError`` then, and sends nothing.

Editing and deleting
--------------------

``ctx.edit()`` and ``ctx.delete()`` without an ID belong to the first response.
For a follow-up, pass the ID of the message that ``ctx.send()`` has returned.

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

After ten minutes, the first message has a new text and no button any more, and the hidden note is gone.

Only what you pass is changed, also by ``ctx.update()``. To remove something, pass an empty value:

* ``content=None`` removes the text, ``embed=None`` all embeds, and ``components=[]`` all buttons and menus.
* ``attachments`` of ``ctx.edit()`` is the list of all files that the message has afterwards. ``[]`` removes them, and ``[*message.attachments, discord.File("photo.png")]`` adds one to those of ``message``.
* ``ctx.update()`` has ``file`` and ``files`` instead, which replace the old files. ``files=[]`` removes them.

``ctx.send()``, ``ctx.edit()`` and ``ctx.fetch()`` return a :class:`Message`, with attributes such as ``id``, ``jump_url`` and ``components``.
Its own methods, such as ``message.edit()``, have no limit of 15 minutes. But they need access to the channel, and they do not work for hidden messages. See :doc:`guide_messages`.

Updating the message of a button
--------------------------------

``ctx.update()`` always changes the message that has the button or menu, whatever you have sent before.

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

Pressing the button removes it from the ticket, whose text stays. A new message says who helps.

``ctx.edit()`` and ``ctx.delete()`` without an ID are different. They belong to the first response, and that can be either message.

.. list-table::
   :header-rows: 1
   :widths: 30 35 35

   * - First response
     - ``ctx.update()`` changes
     - ``ctx.edit()`` and ``ctx.delete()`` change
   * - None yet
     - The message with the button
     - Nothing, they fail
   * - ``ctx.update()``, ``ctx.defer_update()``
     - The message with the button
     - The message with the button
   * - ``ctx.send()``
     - The message with the button
     - The new message
   * - ``ctx.defer()``
     - Nothing until ``ctx.send()`` has answered, it raises a ``RuntimeError``
     - The new message
   * - ``ctx.modal()``
     - The message with the button
     - Nothing, they fail

* ``ctx.defer()`` announces a new message, so an update does not fit. If the update takes longer than 3 seconds, call ``ctx.defer_update()`` first. The user sees no sign of waiting then.
* ``ctx.defer_update()`` followed by ``ctx.delete()`` deletes the message with the button, for example for a button **Close**.
* ``ctx.update()`` returns nothing. ``ctx.message`` is the message as it was when the button was pressed.
* In the function of a modal, ``ctx.message`` is ``None`` if a command has opened it. ``ctx.update()`` raises a ``RuntimeError`` then.

Responding twice
----------------

``ctx.send()`` works at any time. The methods that have to be the first response raise an error if there is one already.

* ``ctx.defer()`` and ``ctx.defer_update()`` raise :exc:`AlreadyDeferred` if the response is deferred, and a ``RuntimeError`` if there was an answer.
* ``ctx.modal()`` and ``ctx.launch_activity()`` raise a ``RuntimeError`` in both cases.

Two attributes tell what has happened so far. ``ctx.deferred`` is ``True`` while a deferred response waits for its answer, and ``ctx.responded`` is ``True`` after an answer.
A function that is used by several commands can check ``if not (ctx.deferred or ctx.responded):`` before it calls ``ctx.defer()``.

Follow-ups of user-installed apps
---------------------------------

If a user has installed the bot for themselves, but the server has not, Discord allows only five follow-ups. The first response does not count.
``ctx.followup_remaining`` is the number that is left, or ``None`` if there is no limit.

At 0, another ``ctx.send()`` raises a :exc:`discord.HTTPException`. Put long lists into one message instead.

What the context knows
----------------------

Every context has these attributes. The ones that belong to a command, component or modal are in :doc:`api_context`.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Attribute
     - What it is
   * - ``ctx.author``
     - Who used the command, pressed the button or sent the modal
   * - ``ctx.guild``, ``ctx.guild_id``
     - The server and its ID
   * - ``ctx.channel``, ``ctx.channel_id``
     - The channel or thread and its ID
   * - ``ctx.me``
     - The bot as a member of the server
   * - ``ctx.created_at``
     - When it happened, a ``datetime`` with time zone
   * - ``ctx.locale``, ``ctx.guild_locale``
     - The language of the user and of the server, see :doc:`guide_localization`
   * - ``ctx.permissions``, ``ctx.app_permissions``
     - What the user and the bot are allowed to do in this channel, see :doc:`guide_permissions`
   * - ``ctx.context``
     - The kind of place, a value of :class:`ApplicationContextType`
   * - ``ctx.entitlements``
     - The purchases and subscriptions of the user and the server, a list of :class:`discord.Entitlement`
   * - ``ctx.attachment_size_limit``
     - The size of the largest file that you can send, in bytes
   * - ``ctx.command_guild_id``
     - The server that the command is registered to, or ``None`` for a global command. See :doc:`guide_guild_commands`.
   * - ``ctx.voice_client``
     - The voice connection of the bot in this server, or ``None``
   * - ``ctx.client``, ``ctx.interaction``
     - The client, and the :class:`discord.Interaction`
   * - ``ctx.envelope``
     - Everything that Discord has sent, read-only

.. code-block:: python

   @interaction.command(description="Show what the team needs to know for a bug report")
   async def bug_info(ctx: interaction.ApplicationContext):
       place = "Direct message" if ctx.guild_id is None else f"Server {ctx.guild_id}"
       megabytes = ctx.attachment_size_limit // 1024**2
       text = f"{place}\nLanguage: {ctx.locale}\nFiles: up to {megabytes} MB"
       await ctx.send(text, hidden=True)


   client.add_interaction_command(bug_info)

The answer has three lines, for example "Direct message", "Language: en-US" and "Files: up to 20 MB".

Some attributes depend on the place.

* **Direct messages**: ``ctx.guild``, ``ctx.guild_id`` and ``ctx.guild_locale`` are ``None``. ``ctx.author`` is a :class:`discord.User` instead of a :class:`discord.Member`, ``ctx.me`` is ``client.user``, and ``ctx.permissions`` is empty.
* **Threads**: ``ctx.channel`` is a :class:`discord.Thread`, and ``ctx.channel.parent`` is the channel that it belongs to.
* **Servers without the bot**, where only the user has installed it: ``ctx.guild`` is ``None``, but ``ctx.guild_id`` is there. ``ctx.author`` and ``ctx.me`` are the same as in direct messages. Details of the member are in the envelope, for example ``ctx.envelope.member.nick``.

``ctx.envelope`` has the names of the `Discord documentation <https://docs.discord.com/developers/interactions/receiving-and-responding>`__, and a missing name is ``None``.
It contains the token of the interaction, so do not send all of it to a channel.

See also
--------

* :doc:`api_context`: all methods and attributes of the contexts
* :doc:`guide_components`: buttons and select menus, and how to react to them
* :doc:`guide_messages`: messages that do not answer anything
