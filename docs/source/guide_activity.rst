Activities
==========

.. currentmodule:: discord.ext.interaction

An Activity is a web app that runs inside Discord, for example a game that friends play together.
Users open it from the App Launcher with a special command, the *entry point command*.

This guide shows how to define that command, and how to open the Activity from other commands and from buttons.
The web app itself is not made with this package. Discord explains it in `Building an Activity <https://docs.discord.com/developers/activities/building-an-activity>`__.

.. note::

   This part of the package has not been tried with a real Activity yet.

Before you start
----------------

Open your application in the `Developer Portal <https://discord.com/developers/applications>`__, choose **Settings** below **Activities** and turn on **Enable Activities**.

Discord then creates an entry point command with the name "Launch", which opens the Activity without your bot.
If that is all you need, your code does not have to mention it.

.. photo:: activity-app-launcher

   An entry point command in the App Launcher

Defining the entry point command
--------------------------------

With a command of your own, you choose the name and the description.

.. code-block:: python

   play = interaction.ActivityCommand(
       "play",
       "Play the quiz of the week",
       handler=interaction.ActivityHandler.DISCORD_LAUNCH_ACTIVITY,
   )

   client.add_activity_command(play)

When the commands are synchronized, "Launch" becomes ``play``. Discord still opens the Activity itself, so there is no function.

* :class:`ActivityCommand` is an object and not a decorator, and it has its own method, :meth:`Client.add_activity_command`.
* It has no options. Translations and the places where it can be used are arguments, such as ``name_localizations`` and ``contexts``. See :doc:`guide_localization` and :doc:`guide_permissions`.

Choosing who opens the Activity
-------------------------------

The argument ``handler`` is an :class:`ActivityHandler`.

* ``DISCORD_LAUNCH_ACTIVITY``: Discord opens the Activity and sends a message to the channel. Your bot is not told. Choose it if the command always opens the Activity.
* ``APP_HANDLER``: your function runs and has to answer. Choose it if something has to happen first, or if you want to send a message of your own. This is the default.

With ``APP_HANDLER``, pass a function as the second argument. It is written without ``@interaction.command``, and ``ctx`` is its only argument.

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

Permissions such as ``@interaction.permission.guild_only()`` are written above the function.

Opening the Activity from a command or a button
-----------------------------------------------

:meth:`ctx.launch_activity() <InteractionContext.launch_activity>` works in every command, and in the functions for buttons, menus and modals.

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

``/invite`` sends the button, and the Activity opens for whoever presses it.

* ``launch_activity()`` has to be the first answer. After ``ctx.send()`` or ``ctx.defer()`` it raises a ``RuntimeError``.
* After it, ``ctx.send()`` sends a :doc:`follow-up message <guide_responses>`.
* It returns a :class:`discord.InteractionCallbackResponse`. Its ``activity_id`` is the ID of the running instance.

What synchronization does
-------------------------

An application has only one entry point command. If Discord has one already, it is edited to match your code, whatever its name is. Otherwise yours is registered.

It is **never deleted**, also if your code has none.
:meth:`Client.overwrite_commands` and :meth:`Client.delete_interaction` keep it at Discord as well. Only :meth:`Client.delete_command` deletes it.

Do not remove a command with ``APP_HANDLER`` from your code without a replacement. It stays at Discord, but nobody answers it any more. Change it to ``DISCORD_LAUNCH_ACTIVITY`` instead.

Limits and errors
-----------------

The entry point command is always global. A server can not have one of its own.

.. list-table::
   :header-rows: 1
   :widths: 56 44

   * - Mistake
     - Error
   * - Adding a second entry point command
     - :exc:`CommandRegistrationError`
   * - ``APP_HANDLER`` without an ``async`` function, or ``DISCORD_LAUNCH_ACTIVITY`` with a function
     - ``TypeError``
   * - Adding it with ``add_interaction_command()`` or ``add_interaction_guild_command()``
     - ``TypeError``
   * - ``launch_activity()`` when there is an answer already, or in an autocomplete function
     - ``RuntimeError``

See also
--------

* :meth:`Client.add_activity_command` and :class:`ActivityCommand`: all arguments
* :doc:`guide_synchronization`: when commands are sent to Discord
* :doc:`guide_components`: more about buttons
