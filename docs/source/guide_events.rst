Events
======

.. currentmodule:: discord.ext.interaction

The client tells you about everything that happens in Discord and in your bot.
This guide shows how to react to it, which events this package adds, and where errors go.

Listening to an event
---------------------

.. code-block:: python

   @client.listener()
   async def on_command_complete(ctx: interaction.ApplicationContext):
       print(f"{ctx.author} used {ctx.content}")

After every command there is a line in the terminal, such as ``mina used /weather Seoul``.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Way
     - Use it for
   * - :meth:`@client.listener() <Client.listener>`
     - A function in the file that has the ``client``
   * - :func:`@interaction.listener() <listener>`
     - A method of a cog. It listens as long as the cog is added.
   * - :meth:`client.add_listener(function) <Client.add_listener>`
     - A function from another file, or one that listens only for a while. :meth:`Client.remove_listener` ends it.

* The name of the function is the name of the event. If you need another name, pass the event as ``name``, for example ``@client.listener(name="on_command_complete")``.
* An event can have several listeners. They start in the order they were added, and do not wait for each other.
* The function has to be ``async`` and accept all arguments of the event. A misspelled event is not reported. The function is never called then.

Events of discord.py
--------------------

A listener receives the :ref:`events of discord.py <discord-api-events>` in the same way. Its documentation names the intent that an event needs.

.. code-block:: python

   intents = discord.Intents.default()
   intents.members = True
   client = interaction.Client(global_sync_command=True, intents=intents)


   @client.listener()
   async def on_member_join(member: discord.Member):
       channel = member.guild.system_channel
       if channel is not None:
           await channel.send(f"Welcome, {member.mention}!")

``members``, ``presences`` and ``message_content`` are not in the default intents.
Turn them on in the Developer Portal too, on the **Bot** page under **Privileged Gateway Intents**. Otherwise the bot does not start.
Commands, components and modals need no intent.

.. warning::

   ``@client.event`` of discord.py works as well, but an event has only one such function, and it replaces what the client does on its own.
   With a function named ``on_interaction_command``, no command runs any more. A method of that name in a subclass of :class:`Client` has the same effect.
   Use a listener, which is called in addition.

Listeners in a cog
------------------

This cog counts how often each command is used.

.. code-block:: python

   from collections import Counter


   class Statistics:
       def __init__(self):
           self.uses = Counter()

       @interaction.listener()
       async def on_command_complete(self, ctx: interaction.ApplicationContext):
           self.uses[ctx.name] += 1

       @interaction.command(description="Show the most popular commands")
       async def popular(self, ctx: interaction.ApplicationContext):
           lines = [f"{name}: {count}" for name, count in self.uses.most_common(5)]
           await ctx.send("\n".join(lines) or "Nobody has used a command yet.")


   client.add_interaction_cog(Statistics())

A method can have the decorator several times, each with another ``name``, to listen to several events.

Events of this package
----------------------

:doc:`api_events` describes their arguments.

.. list-table::
   :header-rows: 1
   :widths: 14 52 34

   * - Topic
     - Event
     - When it happens
   * - Command
     - ``on_interaction_command``
     - Somebody used a command.
   * -
     - ``on_command_complete``
     - The function of a command finished.
   * -
     - ``on_interaction_command_error``
     - The function failed or was not allowed to run.
   * - Component
     - ``on_component_complete``
     - A ``detect_component`` function finished.
   * -
     - ``on_component_error``
     - A ``detect_component`` function failed.
   * -
     - ``on_component_permission_error``
     - :meth:`Client.can_run` rejected a component.
   * -
     - ``on_components_cancelled``
     - Nobody handled a component, see :doc:`guide_components`.
   * -
     - ``on_components``
     - A component was used, whoever handled it.
   * - Modal
     - ``on_modal_complete``
     - A ``detect_modal`` function finished.
   * -
     - ``on_modal_error``
     - A ``detect_modal`` function failed.
   * -
     - ``on_modal``
     - Nobody handled a modal, see :doc:`guide_modals`.
   * - Autocomplete
     - ``on_autocomplete``
     - The user types in an option without a function of its own, see :doc:`guide_autocomplete`.
   * -
     - ``on_autocomplete_error``
     - The function of an option failed.
   * - Synchronization
     - ``on_command_sync_error``
     - Discord does not have a command as it is in your code, see :doc:`guide_synchronization`.
   * - Message
     - ``on_interaction_message``
     - Somebody sent a message, see :doc:`guide_messages`.

The order of events
-------------------

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * -
     - A command
     - A component with a ``detect_component`` function
   * - First
     - The function and ``on_interaction_command`` run at the same time
     - The function runs
   * - It worked
     - ``on_command_complete``
     - ``on_component_complete``, then ``on_components``
   * - It failed
     - ``on_interaction_command_error``
     - ``on_component_error``, then ``on_components``

``on_interaction_command`` can not stop a command. :doc:`guide_permissions` shows how to do that.
The event is useful for commands that Discord still shows, but that are not in your code any more. Nothing else answers these.

.. code-block:: python

   @client.listener()
   async def on_interaction_command(ctx: interaction.ApplicationContext):
       if not ctx.is_context:
           await ctx.send("This command does not exist any more.", hidden=True)

The event needs at least one command of the same kind in your code. A bot without any user command does not notice an old one.

What the context tells a listener
---------------------------------

The context is the same object that the function of the command or component receives.

* ``ctx.author``, ``ctx.guild``, ``ctx.channel``: who used it, and where
* ``ctx.responded``: whether there is an answer already
* ``ctx.deferred``: whether the user is waiting for a deferred answer
* ``ctx.custom_id``: the component or the modal

Commands have some more:

* ``ctx.content``: the command with its subcommand and the values, such as ``/note show rules``
* ``ctx.name``: the name of the command, without the subcommand
* ``ctx.function``: the command or subcommand in your code, or ``None``
* ``ctx.is_context``: whether your code has the command

How errors travel
-----------------

An exception in your function goes two ways: to the event for it, where you can tell the user, and to :func:`discord.on_error`, which logs it in the terminal.
A listener does not change the logging, so you still see every error. Do not rely on which of the two comes first.

.. code-block:: python

   @client.listener()
   async def on_interaction_command_error(
       ctx: interaction.ApplicationContext, error: Exception
   ):
       text = "The command stopped." if ctx.responded else "The command did not work."
       await ctx.send(text, hidden=not ctx.deferred)

.. list-table::
   :header-rows: 1
   :widths: 30 54 16

   * - What fails
     - Event
     - ``on_error``
   * - A command, also if :meth:`Client.can_run` rejects it
     - ``on_interaction_command_error``
     - Yes
   * - A ``detect_component`` function
     - ``on_component_error``
     - Yes
   * - A component that ``can_run`` rejects
     - ``on_component_permission_error``
     - No, and nothing is logged
   * - A ``detect_modal`` function
     - ``on_modal_error``
     - Yes
   * - The autocomplete of an option
     - ``on_autocomplete_error``
     - No. It is logged if nothing listens to the event.
   * - The synchronization of a command
     - ``on_command_sync_error``
     - No, but it is always logged
   * - A listener
     - None
     - Yes

An error after ``wait_for_component()`` belongs to the function that was waiting. In a command, that is ``on_interaction_command_error``.
If a listener fails, the other listeners and the command go on.

All errors in one channel
`````````````````````````

``on_error`` is not an event but a method of the client, so a listener for it is never called. This is where you need ``@client.event``.

.. code-block:: python

   import sys
   import traceback

   LOG_CHANNEL_ID = 123456789012345678


   @client.event
   async def on_error(event: str, *args, **kwargs):
       traceback.print_exc()  # This function replaces the logging.
       channel = client.get_channel(LOG_CHANNEL_ID)
       if channel is not None:
           await channel.send(f"{sys.exc_info()[0].__name__} in {event}")

Waiting for one event
---------------------

:meth:`client.wait_for() <discord.Client.wait_for>` of discord.py waits in the middle of a function. The name of the event has no ``on_`` here.

.. code-block:: python

   import asyncio


   @interaction.command(description="Tell me when somebody joins a voice channel")
   @interaction.permission.guild_only()
   async def notify_me(ctx: interaction.ApplicationContext):
       await ctx.send("I will tell you.", hidden=True)

       def check(member, before, after):
           return member.guild == ctx.guild and not before.channel and after.channel

       try:
           member, before, after = await client.wait_for(
               "voice_state_update", check=check, timeout=600
           )
       except asyncio.TimeoutError:
           await ctx.send("Nobody came.", hidden=True)
           return
       await ctx.send(f"{member.mention} is in {after.channel.mention}.", hidden=True)


   client.add_interaction_command(notify_me)

``check`` receives the arguments of the event. If there are several, the result is a tuple.
For components and modals, use :meth:`Client.wait_for_component` and :meth:`Client.wait_for_modal`. ``wait_for("components")`` only watches, and another function still has to answer.

See also
--------

* :doc:`api_events`: all events with their arguments
* :doc:`tutorial_errors`: telling users about errors, step by step
* :doc:`guide_permissions`: a condition for every command
* :doc:`guide_extensions`: listeners in files that are loaded and unloaded
