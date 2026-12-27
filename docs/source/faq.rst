Frequently asked questions
==========================

.. currentmodule:: discord.ext.interaction

Lists common problems by the message or symptom, with their causes and solutions. If there are multiple causes, the most common one is listed first.

Running the bot
---------------

``LoginFailure``, ``KeyError: 'DISCORD_TOKEN'``
```````````````````````````````````````````````

* ``LoginFailure: Improper token has been passed.`` - The token is invalid or has been reset. Click **Reset Token** on the **Bot** page of the `Developer Portal <https://discord.com/developers/applications>`__ and copy the new token. The public key and the client secret cannot be used as the token.
* ``KeyError: 'DISCORD_TOKEN'`` - The environment variable is not set in the current terminal window.

In both cases, set the environment variable as described in :doc:`tutorial_setup` and run ``python bot.py`` in the same window.

The token has been exposed
``````````````````````````

Click **Reset Token** on the **Bot** page of the Developer Portal immediately. The previous token is invalidated.
Deleting the message or file is not sufficient, as the token may already have been copied.
Store the new token in an environment variable as described in :doc:`tutorial_setup`, not in the code.

``ModuleNotFoundError: No module named 'discord'``
``````````````````````````````````````````````````

The virtual environment is not active in the current terminal window. Activate it as described in :doc:`tutorial_setup`.
If the error persists, or if ``ImportError: cannot import name 'interaction' from 'discord.ext'`` is raised, install the package with ``python -m pip install -U discord-extension-interaction``.

If the message ends with ``'discord' is not a package``, a file of the project is named ``discord.py`` and is imported instead of the package. Rename the file, for example to ``bot.py``.

``PrivilegedIntentsRequired``
`````````````````````````````

The code requests an intent that is not enabled in the Developer Portal, for example with ``discord.Intents.all()``.

* Commands, components and modals do not require privileged intents. Use ``discord.Intents.default()``.
* If ``message_content``, ``members`` or ``presences`` is required, enable it under **Privileged Gateway Intents** on the **Bot** page.

``'Client' object has no attribute 'add_interaction_command'``
``````````````````````````````````````````````````````````````

An older version of the package is installed. This documentation applies to version 1.0 and higher.

Check the installed version with ``python -m pip show discord-extension-interaction``, and install the latest version with ``python -m pip install -U discord-extension-interaction``.
For bots that were written for an older version, see the `migration guide <https://github.com/gunyu1019/discord-extension-interaction/blob/main/MIGRATION.md>`__.

The program exits immediately or the bot goes offline
`````````````````````````````````````````````````````

* If the program exits with an error, search for the last line of the error on this page or under **Troubleshooting** in the chapters of the tutorial.
* If the program exits without an error, check that ``client.run()`` is the last line of the file and that the file is saved.
* The bot goes offline when the terminal is closed. For continuous operation, run it on a server that is always online.

Commands
--------

A command is not displayed in the list
``````````````````````````````````````

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Cause
     - Solution
   * - The command is not registered on the client
     - Call ``client.add_interaction_command()`` before ``client.run()``. If the command is in a different file, load the file with ``client.load_extension()``.
   * - The bot was not restarted
     - Stop the bot with :kbd:`Ctrl+C` and run it again after each change.
   * - Discord displays the previous list
     - Reload Discord with :kbd:`Ctrl+R` (:kbd:`Cmd+R` on macOS).
   * - Commands are not synchronized
     - Specify ``interaction.Client(global_sync_command=True, intents=intents)``. This setting also **deletes** commands. See :doc:`tutorial_first_command`.
   * - ``Failed to create command`` is printed in the terminal
     - Check the cause in the remaining part of the line. For common causes, see :doc:`tutorial_options`.
   * - The user does not have the permission
     - Check ``has_permission()`` in the code and the command under **Integrations** in the server settings. See :doc:`guide_permissions`.
   * - The command is used in a DM
     - Commands with ``guild_only()`` and guild commands are displayed only in servers.
   * - The command is age-restricted (``nsfw``)
     - Use the command in an age-restricted channel. It is available only to users aged 18 or older.
   * - The ``GuildScope()`` of the command has no servers
     - Add a server to the scope. See :doc:`guide_guild_commands`.
   * - The bot is not in the server
     - Open the install link of :doc:`tutorial_setup` and select the server.

A command is displayed twice
````````````````````````````

The command is registered both as a global command and as a guild command. ``global_sync_command=True`` applies only to global commands, so guild commands that were registered earlier are kept.
Add the following line before ``client.run()`` with the :doc:`ID of the server <guide_guild_commands>`. When the bot starts, guild commands of this server that are not defined in the code are deleted.

.. code-block:: python

   client.set_sync_command(interaction.SyncCommand(), scope=123456789012345678)

If the commands belong to different bots, rename one of them.

.. _faq-old-command:

A deleted command is still displayed
````````````````````````````````````

Commands remain registered on Discord until they are deleted, even if the bot is offline.

1. Restart the bot with ``global_sync_command=True``. Global commands that are not defined in the code are deleted.
2. Reload Discord with :kbd:`Ctrl+R`.
3. If the command is still displayed, it is a guild command. Add the line of the previous section.

Commands of another program are deleted
```````````````````````````````````````

The programs use the same token. With ``global_sync_command=True``, each program deletes the global commands that are not defined in its own code.
Create a separate application for each program as described in :doc:`tutorial_setup`. The deleted commands are registered again when the program is restarted.

If the programs must share a token, add the following line to both of them to prevent deletions. See :doc:`guide_synchronization`.

.. code-block:: python

   client.set_sync_command(interaction.SyncCommand(delete=False))

Changes to descriptions or options are not displayed
````````````````````````````````````````````````````

Changes are sent to Discord when the bot starts. Restart the bot and reload Discord with :kbd:`Ctrl+R`.
If ``Failed to edit command`` is printed in the terminal, the previous version is kept until the error is resolved.

Update time of global commands
``````````````````````````````

Global commands are registered immediately when the bot starts, and are displayed after Discord is reloaded with :kbd:`Ctrl+R`.
If a user runs a changed command before the client has loaded the new version, Discord rejects the command and loads the new version.

``message.content`` is empty in ``on_message``
``````````````````````````````````````````````

The message content intent is required to receive the content of messages.
Enable **Message Content Intent** on the **Bot** page of the Developer Portal, and add the second line of the following code.

.. code-block:: python

   intents = discord.Intents.default()
   intents.message_content = True
   client = interaction.Client(global_sync_command=True, intents=intents)

.. photo:: faq-message-content-intent

   **Message Content Intent** on the **Bot** page

Responses
---------

"The application did not respond"
`````````````````````````````````

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Cause
     - Solution
   * - An error occurred in the function
     - Resolve the error printed in the terminal. To inform the user about errors, see :doc:`tutorial_errors`.
   * - The bot is offline
     - Run ``python bot.py``.
   * - The function takes longer than 3 seconds
     - Call ``await ctx.defer()`` in the first line of the function. See :doc:`tutorial_responses`.
   * - A blocking function stops the entire bot
     - Replace ``time.sleep()`` with ``await asyncio.sleep()``, and ``requests`` with ``aiohttp``.
   * - The function ends without a response
     - Check that ``ctx.send()`` is called in all branches, including those in which an ``if`` condition is not met.
   * - The command was removed from the code
     - See :ref:`A deleted command is still displayed <faq-old-command>`.
   * - ``on_interaction_command`` is defined with ``@client.event``
     - This replaces the execution of commands. Use ``@client.listener()``.

``Unknown interaction``
```````````````````````

``NotFound: 404 Not Found (error code: 10062): Unknown interaction`` is raised if the first response is sent after more than 3 seconds.
Call ``await ctx.defer()`` in the first line of the function.
If it is already called, another function blocks the entire bot, such as ``time.sleep()`` in another command.

Changes to the code are not applied
```````````````````````````````````

Save the file, stop the bot with :kbd:`Ctrl+C` and run it again.

If the previous behavior persists, another process is still running with the previous code, for example in a different terminal window. Commands are sent to both processes.
If both respond, ``Interaction has already been acknowledged`` is raised in one of them. Stop all processes and run the bot once.

Changing the visibility of a response
`````````````````````````````````````

``ctx.send("...", hidden=True)`` sends a message that is displayed only to the user. For a deferred response, use ``ctx.defer(hidden=True)``.

The visibility cannot be changed by editing the message.
To display the content to everyone, send a new message with ``ctx.send()`` without ``hidden=True``.

``This interaction has already been responded to``, ``deferred``
````````````````````````````````````````````````````````````````

``ctx.defer()`` and ``ctx.modal()`` can only be used as the first response. ``ctx.send()`` can be called multiple times.

* ``RuntimeError: This interaction has already been responded to.`` - ``ctx.defer()`` or ``ctx.modal()`` was called after ``ctx.send()``. Move ``ctx.defer()`` to the first line. To open a modal, remove the preceding ``ctx.send()``.
* ``AlreadyDeferred: This interaction has already been deferred.`` - Remove the second ``ctx.defer()``.
* ``RuntimeError: This interaction has already been deferred.`` - Remove ``ctx.defer()`` before ``ctx.modal()``.

Sending more than 2000 characters
`````````````````````````````````

Discord rejects the message with ``HTTPException: 400 Bad Request (error code: 50035): Invalid Form Body``. The following function splits the text into multiple messages.

.. code-block:: python

   async def send_parts(ctx: interaction.InteractionContext, text: str):
       for start in range(0, len(text), 2000):
           await ctx.send(text[start : start + 2000])

Call ``await send_parts(ctx, text)`` instead of ``ctx.send()``. For very long texts, sending a file is recommended. See :doc:`guide_responses`.

``Missing Permissions``, ``Missing Access``
```````````````````````````````````````````

The bot does not have the permission required for the operation. To check the permission in advance, see :doc:`tutorial_permissions`.

1. Enable the permission for the role of the bot in the server settings.
2. Check that the permission is not denied in the channel settings. ``Missing Access`` usually occurs if the bot cannot view the channel.
3. To kick or ban members or change their roles, the role of the bot must be higher than the highest role of the member.

Components and modals
---------------------

"This interaction failed"
`````````````````````````

The causes of "The application did not respond" also apply to components. Respond with ``ctx.update()`` or ``ctx.send()``, and call ``ctx.defer_update()`` first if the processing takes longer than 3 seconds.
The following causes are specific to components.

.. photo:: faq-interaction-failed

   A button without a response

* The component has no handler. Check that the handler is registered with ``client.add_detect_component()`` and that the ``custom_id`` is identical, including the case.
* The context of the command was used for the response. After ``wait_for_component``, respond with the returned context, such as ``selected.update()``. See :doc:`tutorial_select_menus`.
* The command is no longer waiting. See the following section.

Buttons stop working after some time or after a restart
```````````````````````````````````````````````````````

``wait_for_component`` accepts one interaction, and only until the ``timeout`` or until the bot is stopped.

* For permanent buttons, use ``detect_component`` as in :doc:`tutorial_buttons`. It also handles previous messages as long as the ``custom_id`` is unchanged.
* For temporary buttons, remove them after the timeout with ``ctx.edit(components=[])``. To respond to expired buttons, see :doc:`tutorial_errors`.

Restricting the users of a button
`````````````````````````````````

By default, all users who can see the message can use its buttons.

* ``hidden=True`` - The message is displayed only to the user.
* ``wait_for_component`` - Compare the users in ``check``. See :doc:`tutorial_select_menus`.
* ``detect_component`` - Compare ``ctx.author`` in the handler. To determine the owner of a button, see :doc:`guide_components`.

A modal does not open or cannot be submitted
````````````````````````````````````````````

1. Remove ``ctx.defer()`` and ``ctx.send()`` before ``ctx.modal()``. A modal must be the first response.
2. After ``wait_for_component``, open the modal with the returned context, such as ``selected.modal()``.
3. A modal cannot be opened in response to a modal. Respond with a button that opens the next modal.
4. For a ``ComponentPlacementError``, see the last section of **Components and modals**.
5. If an error is displayed after the submission, the modal has no handler. Check that the handler is registered with ``client.add_detect_modal()`` and that the ``custom_id`` is identical.

``wait_for_component`` does not return
``````````````````````````````````````

1. Check that the ``custom_id`` is identical to the ``custom_id`` of the component, including the case.
2. Check that ``check`` returns ``True``. Without a ``return`` statement, ``None`` is returned, which is treated as ``False``.
3. If multiple functions wait for the same ``custom_id``, the first one receives the interaction. Compare the message in ``check``. See :doc:`tutorial_select_menus`.
4. Specify a ``timeout``. Otherwise the function waits until the bot is stopped.

``ComponentPlacementError`` and other component errors
``````````````````````````````````````````````````````

The package validates components before sending them.
The message begins with the position of the component, with indexes starting at 0. ``components[0].components[1]`` is the second button in the first row.

* :exc:`ComponentPlacementError` - The component is not allowed at this position. Commonly caused by a :class:`TextInput` that is not placed in a :class:`Label`.
* :exc:`ComponentLimitError` - The number of components or the length of a text exceeds the limit. A row can contain up to 5 buttons.
* :exc:`ComponentFieldError` - A required value is missing or invalid, such as the ``custom_id`` of a button.
* :exc:`DuplicateComponentError` - Two components have the same ``custom_id``.

Debugging
---------

Checking errors
```````````````

Errors are printed in the terminal in which the bot is running. The last line is the error, and the lines with the names of the project files show where it occurred.
If no error is printed, add ``print("Here")`` to the first line of the function. If the text is not printed either, the function is not called.

Writing the log to a file
`````````````````````````

Replace the line with ``client.run()`` with the following code.

.. code-block:: python

   import logging
   import os

   handler = logging.FileHandler("discord.log", encoding="utf-8")
   client.run(os.environ["DISCORD_TOKEN"], log_handler=handler, log_level=logging.INFO)

The log is written to ``discord.log`` instead of the terminal. Only errors that stop the program are printed in the terminal.
``logging.DEBUG`` provides more detailed logs, which include the input of users.

Reporting an issue
``````````````````

Search the `issues on GitHub <https://github.com/gunyu1019/discord-extension-interaction/issues>`__ and create a new issue if the problem has not been reported. Include the following information.

* The steps to reproduce the problem, the expected result and the actual result
* The complete error in the terminal, from ``Traceback`` to the last line
* A minimal code example that reproduces the problem, **without the token**
* The version of the package and the output of ``python -m discord -v``
