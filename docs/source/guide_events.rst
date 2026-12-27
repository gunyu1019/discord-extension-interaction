Events
======

.. currentmodule:: discord.ext.interaction

Describes how to register event listeners, the events added by this package, and how errors are dispatched.

Registering a listener
----------------------

.. code-block:: python

   @client.listener()
   async def on_command_complete(ctx: interaction.ApplicationContext):
       print(f"{ctx.author} used {ctx.content}")

Each time a command is used, a line such as ``mina used /weather Seoul`` is printed in the terminal.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Method
     - Purpose
   * - :meth:`@client.listener() <Client.listener>`
     - Functions in the file that defines the ``client``
   * - :func:`@interaction.listener() <listener>`
     - Methods of a cog. Active while the cog is registered.
   * - :meth:`client.add_listener(function) <Client.add_listener>`
     - Functions of other files, or temporary listeners. Removed with :meth:`Client.remove_listener`.

* The name of the function is used as the name of the event. To use a different function name, specify ``name``, such as ``@client.listener(name="on_command_complete")``.
* Multiple listeners can be registered for an event. They are started in the order of registration and run concurrently.
* The function must be asynchronous and accept all arguments of the event. An incorrect event name does not raise an error, and the function is not called.

Events of discord.py
--------------------

Listeners also support the :ref:`events of discord.py <discord-api-events>`. For the intents required by an event, see the documentation of discord.py.

.. code-block:: python

   intents = discord.Intents.default()
   intents.members = True
   client = interaction.Client(global_sync_command=True, intents=intents)


   @client.listener()
   async def on_member_join(member: discord.Member):
       channel = member.guild.system_channel
       if channel is not None:
           await channel.send(f"Welcome, {member.mention}!")

``members``, ``presences`` and ``message_content`` are not included in the default intents.
They must also be enabled under **Privileged Gateway Intents** on the **Bot** page of the Developer Portal. Otherwise the bot does not start.
Commands, components and modals do not require intents.

.. warning::

   ``@client.event`` of discord.py allows only one function per event and replaces the default behavior of the client.
   If it is used for ``on_interaction_command``, commands are no longer executed. The same applies to a method with this name in a subclass of :class:`Client`.
   Use a listener to keep the default behavior.

Using listeners in a cog
------------------------

The following cog counts how often each command is used.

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

To handle multiple events with one method, use the decorator multiple times with different values for ``name``.

Events of this package
----------------------

For the arguments of the events, see :doc:`api_events`.

.. list-table::
   :header-rows: 1
   :widths: 14 52 34

   * - Category
     - Event
     - Trigger
   * - Command
     - ``on_interaction_command``
     - A command was used
   * -
     - ``on_command_complete``
     - A command was completed
   * -
     - ``on_interaction_command_error``
     - A command failed or was rejected
   * - Component
     - ``on_component_complete``
     - A ``detect_component`` handler was completed
   * -
     - ``on_component_error``
     - A ``detect_component`` handler failed
   * -
     - ``on_component_permission_error``
     - A component was rejected by :meth:`Client.can_run`
   * -
     - ``on_components_cancelled``
     - A component without a handler was used. See :doc:`guide_components`
   * -
     - ``on_components``
     - A component was used, regardless of the handler
   * - Modal
     - ``on_modal_complete``
     - A ``detect_modal`` handler was completed
   * -
     - ``on_modal_error``
     - A ``detect_modal`` handler failed
   * -
     - ``on_modal``
     - A modal without a handler was submitted. See :doc:`guide_modals`
   * - Autocomplete
     - ``on_autocomplete``
     - An option without an autocomplete function is being entered. See :doc:`guide_autocomplete`
   * -
     - ``on_autocomplete_error``
     - An autocomplete function failed
   * - Synchronization
     - ``on_command_sync_error``
     - A command could not be synchronized. See :doc:`guide_synchronization`
   * - Message
     - ``on_interaction_message``
     - A message was sent. See :doc:`guide_messages`

Order of events
---------------

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * -
     - Command
     - Component with a ``detect_component`` handler
   * - Start
     - The function and ``on_interaction_command`` run concurrently
     - The handler runs
   * - Success
     - ``on_command_complete``
     - ``on_component_complete``, then ``on_components``
   * - Failure
     - ``on_interaction_command_error``
     - ``on_component_error``, then ``on_components``

``on_interaction_command`` cannot prevent the execution of a command. To restrict commands, see :doc:`guide_permissions`.
Use the event to respond to commands that were removed from the code but are still registered on Discord.

.. code-block:: python

   @client.listener()
   async def on_interaction_command(ctx: interaction.ApplicationContext):
       if not ctx.is_context:
           await ctx.send("This command does not exist any more.", hidden=True)

The event occurs only if the client has at least one command of the same type. For example, it does not occur for a previous user command if the bot has no user commands.

Context of a listener
---------------------

A listener receives the same context object as the function of the command or component.

* ``ctx.author``, ``ctx.guild``, ``ctx.channel`` - The user, server and channel
* ``ctx.responded`` - Whether a response was sent
* ``ctx.deferred`` - Whether the response is deferred and not yet sent
* ``ctx.custom_id`` - The ``custom_id`` of the component or modal

The following attributes are also available for commands.

* ``ctx.content`` - The command with its subcommand and options, such as ``/note show rules``
* ``ctx.name`` - The name of the top-level command
* ``ctx.function`` - The command or subcommand defined in the code, or ``None``
* ``ctx.is_context`` - Whether the command is defined in the code

Error dispatching
-----------------

An exception raised in a function is passed to the corresponding error event and to :func:`discord.on_error`, which logs it in the terminal.
Registering a listener does not disable the logging. The order of the two is not guaranteed.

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

   * - Source
     - Event
     - ``on_error``
   * - Command, including rejections by :meth:`Client.can_run`
     - ``on_interaction_command_error``
     - Yes
   * - ``detect_component`` handler
     - ``on_component_error``
     - Yes
   * - Component rejected by ``can_run``
     - ``on_component_permission_error``
     - No (not logged)
   * - ``detect_modal`` handler
     - ``on_modal_error``
     - Yes
   * - Autocomplete function
     - ``on_autocomplete_error``
     - No (logged if no listener is registered)
   * - Synchronization
     - ``on_command_sync_error``
     - No (always logged)
   * - Listener
     - None
     - Yes

An exception raised after ``wait_for_component()`` belongs to the waiting function. For a command, ``on_interaction_command_error`` occurs.
An exception in a listener does not affect other listeners or the command.

Sending errors to a channel
```````````````````````````

``on_error`` is a method of the client, not an event, so it cannot be received with a listener. Use ``@client.event`` in this case.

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

Waiting for an event
--------------------

:meth:`client.wait_for() <discord.Client.wait_for>` of discord.py waits for an event inside a function. The name of the event is specified without ``on_``.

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

``check`` receives the arguments of the event. If the event has multiple arguments, a tuple is returned.

For components and modals, use :meth:`Client.wait_for_component` and :meth:`Client.wait_for_modal`. ``wait_for("components")`` does not handle the component, so another handler must respond to it.

See also
--------

* :doc:`api_events` - Arguments of all events
* :doc:`tutorial_errors` - Basic example of error handling
* :doc:`guide_permissions` - Conditions for all commands
* :doc:`guide_extensions` - Listeners in extensions
