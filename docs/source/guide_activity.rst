Activities
==========

.. currentmodule:: discord.ext.interaction

An Activity is a web application that runs inside Discord, such as a multiplayer game. Users launch it from the App Launcher with the *entry point command*.

This guide describes how to define the entry point command and how to launch the Activity from commands and components.
For the development of the web application, see `Building an Activity <https://docs.discord.com/developers/activities/building-an-activity>`__ in the Discord documentation.

.. note::

   This feature has not been tested with a real Activity.

Enabling Activities
-------------------

In the `Developer Portal <https://discord.com/developers/applications>`__, select the application, open **Settings** under **Activities** and enable **Enable Activities**.

Discord then creates the entry point command "Launch", which launches the Activity without the bot.
If the default command is sufficient, no code is required.

.. photo:: activity-app-launcher

   The entry point command in the App Launcher

Defining the entry point command
--------------------------------

Define an entry point command to change its name and description.

.. code-block:: python

   play = interaction.ActivityCommand(
       "play",
       "Play the quiz of the week",
       handler=interaction.ActivityHandler.DISCORD_LAUNCH_ACTIVITY,
   )

   client.add_activity_command(play)

After the synchronization, "Launch" is changed to ``play``. The Activity is launched by Discord, so a function is not required.

* :class:`ActivityCommand` is created as an object, not with a decorator, and is registered with :meth:`Client.add_activity_command`.
* Options are not supported. Translations and places are specified with arguments such as ``name_localizations`` and ``contexts``. See :doc:`guide_localization` and :doc:`guide_permissions`.

Selecting the launch method
---------------------------

Specify an :class:`ActivityHandler` as the argument ``handler``.

.. list-table::
   :header-rows: 1
   :widths: 36 64

   * - Value
     - Description
   * - ``DISCORD_LAUNCH_ACTIVITY``
     - Discord launches the Activity and sends a message to the channel. No event is sent to the bot. Suitable if the command only launches the Activity.
   * - ``APP_HANDLER``
     - Calls a function of the bot, which must respond (default). Suitable if additional processing or a custom message is required.

For ``APP_HANDLER``, pass a function as the second argument. It is defined without ``@interaction.command`` and receives only ``ctx``.

.. code-block:: python

   import datetime


   async def open_quiz(ctx: interaction.ApplicationContext):
       if datetime.date.today().weekday() != 4:
           await ctx.send("The quiz is only open on Fridays.", hidden=True)
           return
       await ctx.launch_activity()
       await ctx.send(f"{ctx.author.mention} has joined the quiz.")


   quiz = interaction.ActivityCommand(
       "quiz", "Play the quiz of the week", handler=interaction.ActivityHandler.APP_HANDLER
   )
   client.add_activity_command(quiz, open_quiz)

Permission decorators such as ``@interaction.permission.guild_only()`` can be used on the function.

Launching from commands and components
--------------------------------------

:meth:`ctx.launch_activity() <InteractionContext.launch_activity>` launches the Activity from commands, component handlers and modal handlers.

.. code-block:: python

   @interaction.command(description="Invite the channel to the quiz")
   async def invite(ctx: interaction.ApplicationContext):
       button = interaction.Button(
           discord.ButtonStyle.success, "Play", custom_id="open_quiz"
       )
       await ctx.send("Who wants to play?", components=[button])


   @interaction.detect_component(custom_id="open_quiz")
   async def join_quiz(ctx: interaction.ComponentsContext):
       await ctx.launch_activity()


   client.add_interaction_command(invite)
   client.add_detect_component(join_quiz)

``/invite`` sends a message with a button. The Activity is launched for the user who clicks the button.

* ``launch_activity()`` must be the first response. After ``ctx.send()`` or ``ctx.defer()``, a ``RuntimeError`` is raised.
* A subsequent ``ctx.send()`` sends a :doc:`follow-up <guide_responses>`.
* The return value is a :class:`discord.InteractionCallbackResponse`. Its ``activity_id`` is the ID of the launched instance.

Synchronization
---------------

Each application has only one entry point command. If one is already registered on Discord, it is edited regardless of its name. Otherwise a new one is registered.

The entry point command is **not deleted** by the synchronization, even if it is not defined in the code.
It is also kept by :meth:`Client.overwrite_commands` and :meth:`Client.delete_interaction`. To delete it, use :meth:`Client.delete_command`.

If a command with ``APP_HANDLER`` is removed from the code, it remains on Discord without a function that responds to it. Change it to ``DISCORD_LAUNCH_ACTIVITY`` instead of removing it.

Errors
------

The entry point command is always a global command and cannot be registered for a server.

.. list-table::
   :header-rows: 1
   :widths: 56 44

   * - Cause
     - Error
   * - A second entry point command is registered
     - :exc:`CommandRegistrationError`
   * - ``APP_HANDLER`` without an asynchronous function, or ``DISCORD_LAUNCH_ACTIVITY`` with a function
     - ``TypeError``
   * - The command is registered with ``add_interaction_command()`` or ``add_interaction_guild_command()``
     - ``TypeError``
   * - ``launch_activity()`` is called after a response or in an autocomplete function
     - ``RuntimeError``

See also
--------

* :meth:`Client.add_activity_command` and :class:`ActivityCommand` - Reference of the arguments
* :doc:`guide_synchronization` - Synchronizing commands with Discord
* :doc:`guide_components` - Buttons and other components
