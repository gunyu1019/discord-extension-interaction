Frequently asked questions
==========================

.. currentmodule:: discord.ext.interaction

Look for what you see in Discord or in the terminal. If a problem has several causes, the most likely one comes first.

Starting the bot
----------------

``LoginFailure`` or ``KeyError: 'DISCORD_TOKEN'``
`````````````````````````````````````````````````

* ``LoginFailure: Improper token has been passed.``: the token is wrong or was reset. Click **Reset Token** on the **Bot** page in the `Developer Portal <https://discord.com/developers/applications>`__ and copy the new one. The public key and the client secret are not the token.
* ``KeyError: 'DISCORD_TOKEN'``: the environment variable is not set in this terminal window. It only exists in the window where you have set it.

In both cases, set the variable as in :doc:`tutorial_setup`, and start the bot in the same window with ``python bot.py``.

Somebody has seen my token
``````````````````````````

Click **Reset Token** on the **Bot** page in the Developer Portal right away. The old token stops working then.
Deleting the message or the file is not enough, because somebody may have copied the token.
Set the new one as in :doc:`tutorial_setup`, so that it is not in your code.

``ModuleNotFoundError: No module named 'discord'``
``````````````````````````````````````````````````

The virtual environment is not active in this terminal window. Activate it as in :doc:`tutorial_setup`.
If the error stays, or if it is ``ImportError: cannot import name 'interaction' from 'discord.ext'``, install the package with ``python -m pip install -U discord-extension-interaction``.

If the message ends with ``'discord' is not a package``, your own file is called ``discord.py``, and Python imports that one. Give it another name, like ``bot.py``.

``PrivilegedIntentsRequired``
`````````````````````````````

The code asks for an intent that is turned off in the Developer Portal, for example with ``discord.Intents.all()``.

* Commands, buttons, menus and modals do not need such an intent. Write ``discord.Intents.default()``.
* If you need ``message_content``, ``members`` or ``presences``, turn it on under **Privileged Gateway Intents** on the **Bot** page.

``'Client' object has no attribute 'add_interaction_command'``
``````````````````````````````````````````````````````````````

An older version of the package is installed. This documentation is for version 1.0 and higher.

``python -m pip show discord-extension-interaction`` shows your version, and ``python -m pip install -U discord-extension-interaction`` installs the latest one.
If your bot was written for the old version, read the `migration guide <https://github.com/gunyu1019/discord-extension-interaction/blob/main/MIGRATION.md>`__ first.

The program ends at once, or the bot goes offline
`````````````````````````````````````````````````

* If it ends right after the start with an error, look for its last line on this page and under **Common mistakes** in the tutorial.
* If it ends without an error, ``client.run()`` is missing at the end of the file, or the file was not saved.
* If you close the terminal, the program ends, and the bot goes offline with it. To keep it online, run it on a computer that is always on, such as a rented server.

Commands
--------

My command is not in the list
`````````````````````````````

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Cause
     - What to do
   * - The command is not added to the client
     - Call ``client.add_interaction_command()`` for it, above ``client.run()``. If it is in another file, load the file with ``client.load_extension()``.
   * - The bot was not restarted
     - Stop it with :kbd:`Ctrl+C` and start it again after every change.
   * - Discord still shows the old list
     - Reload it with :kbd:`Ctrl+R`, or :kbd:`Cmd+R` on a Mac.
   * - The commands are not synchronized
     - Write ``interaction.Client(global_sync_command=True, intents=intents)``. This also **deletes** commands, see :doc:`tutorial_first_command`.
   * - The terminal shows ``Failed to create command``
     - The rest of the line is the reason. :doc:`tutorial_options` explains the common ones.
   * - You are not allowed to use it
     - Look for ``has_permission()`` above the function, and for the command under **Integrations** in the server settings. See :doc:`guide_permissions`.
   * - You are in a direct message
     - Commands with ``guild_only()`` and commands of certain servers are only shown in servers.
   * - The command is age-restricted (``nsfw``)
     - Use it in an age-restricted channel. Users have to be at least 18 years old.
   * - Its ``GuildScope()`` has no servers
     - The command is registered nowhere then. Add your server, see :doc:`guide_guild_commands`.
   * - The bot is not in this server
     - Open the install link from :doc:`tutorial_setup` again and choose the server.

A command is in the list twice
``````````````````````````````

It is registered as a global command and also as a command of this server. ``global_sync_command=True`` only takes care of the global ones, so an old command of the server stays.
Add this line above ``client.run()``, with the :doc:`ID of your server <guide_guild_commands>`. When the bot starts, it deletes the commands of this server that are not in your code.

.. code-block:: python

   client.set_sync_command(interaction.SyncCommand(), scope=123456789012345678)

If the two commands belong to different bots, this does not help. One of them needs another name.

.. _faq-old-command:

An old command does not go away
```````````````````````````````

Discord keeps a command until it is deleted, even if the bot is offline.

1. Restart the bot with ``global_sync_command=True``. This deletes old global commands.
2. Reload Discord with :kbd:`Ctrl+R`.
3. If the command is still there, it is a command of this server. Use the line from the previous question.

The commands of my other program are gone
`````````````````````````````````````````

Both programs use the same token. With ``global_sync_command=True``, each of them deletes the global commands that are not in its own code.
Create a separate application for each program, as in :doc:`tutorial_setup`. A program registers its commands again when it starts.

If they have to share a token, put this line into both, so that neither deletes commands. See :doc:`guide_synchronization`.

.. code-block:: python

   client.set_sync_command(interaction.SyncCommand(delete=False))

Discord still shows the old description or options
``````````````````````````````````````````````````

The bot sends the changes when it starts, so restart it. Then reload Discord with :kbd:`Ctrl+R`.
If the terminal shows ``Failed to edit command``, Discord keeps the old version until you fix this error.

Do I have to wait an hour for global commands?
``````````````````````````````````````````````

No. The bot registers them when it starts, and :kbd:`Ctrl+R` loads the new list.
If somebody uses a changed command before their Discord has the new version, Discord refuses the command and loads the new version.

``message.content`` is empty in ``on_message``
``````````````````````````````````````````````

Discord only sends the texts of most messages to bots with the message content intent.
Turn on **Message Content Intent** on the **Bot** page in the Developer Portal, and add the second line to your code.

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
     - What to do
   * - There is an error in the terminal
     - The function failed before it answered. Fix the error. :doc:`tutorial_errors` shows how to tell the user as well.
   * - The bot is offline
     - Start it with ``python bot.py``.
   * - The function needs longer than 3 seconds
     - Write ``await ctx.defer()`` in its first line, see :doc:`tutorial_responses`.
   * - A slow function stops the whole bot
     - Replace ``time.sleep()`` with ``await asyncio.sleep()``, and ``requests`` with ``aiohttp``.
   * - The function ends without an answer
     - Every way through the function needs a ``ctx.send()``, also the one where an ``if`` does not apply.
   * - The command is not in your code any more
     - See :ref:`An old command does not go away <faq-old-command>`.
   * - ``@client.event`` is above ``on_interaction_command``
     - This replaces the part of the client that runs the commands. Use ``@client.listener()``.

``Unknown interaction``
```````````````````````

``NotFound: 404 Not Found (error code: 10062): Unknown interaction`` means that the first response came after more than 3 seconds.
Write ``await ctx.defer()`` in the first line of the function.
If it is there already, something else stops the whole bot, such as ``time.sleep()`` in another command.

The bot still answers as before my change
`````````````````````````````````````````

Save the file, stop the bot with :kbd:`Ctrl+C` and start it again.

If this does not help, a second program with the old code is still running, for example in another terminal window. Both receive the commands.
If both answer, one of them gets the error ``Interaction has already been acknowledged``. Stop all of them, and start the bot once.

How do I hide an answer, and can I make it public later?
````````````````````````````````````````````````````````

``ctx.send("...", hidden=True)`` is only visible to the user of the command or button. If you defer the response, write ``ctx.defer(hidden=True)``.

A message stays hidden or public, and editing it does not change that.
To show something to everyone afterwards, call ``ctx.send()`` once more without ``hidden=True``. This sends a new message.

``This interaction has already been responded to`` or ``deferred``
``````````````````````````````````````````````````````````````````

``ctx.defer()`` and ``ctx.modal()`` only work as the first response. ``ctx.send()`` can be called several times.

* ``RuntimeError: This interaction has already been responded to.``: ``ctx.defer()`` or ``ctx.modal()`` comes after ``ctx.send()``. Move ``ctx.defer()`` to the first line. A modal can not be combined with ``ctx.send()`` before it.
* ``AlreadyDeferred: This interaction has already been deferred.``: remove the second ``ctx.defer()``.
* ``RuntimeError: This interaction has already been deferred.``: remove the ``ctx.defer()`` before ``ctx.modal()``.

My text is longer than 2000 characters
``````````````````````````````````````

Discord refuses it with ``HTTPException: 400 Bad Request (error code: 50035): Invalid Form Body``. This function sends it in parts.

.. code-block:: python

   async def send_parts(ctx: interaction.InteractionContext, text: str):
       for start in range(0, len(text), 2000):
           await ctx.send(text[start : start + 2000])

Call it with ``await send_parts(ctx, text)`` instead of ``ctx.send()``. A very long text is better in a file, see :doc:`guide_responses`.

``Missing Permissions`` or ``Missing Access``
`````````````````````````````````````````````

The bot is not allowed to do what your code asks for. :doc:`tutorial_permissions` shows how to check this first and tell the user.

1. Turn on the permission for the role of the bot in the server settings.
2. Check the settings of the channel, which can deny it again. With ``Missing Access``, the bot usually can not see the channel.
3. To kick or ban members or to change their roles, the role of the bot has to be above theirs in the list of roles.

Buttons, menus and modals
-------------------------

"This interaction failed"
`````````````````````````

It has the same causes as "The application did not respond" above. Answer with ``ctx.update()`` or ``ctx.send()``, and first with ``ctx.defer_update()`` if you need longer than 3 seconds.
There are more causes with buttons and menus.

.. photo:: faq-interaction-failed

   A button that nothing has answered

* No function belongs to the button or menu. Call ``client.add_detect_component()``, and write the ``custom_id`` the same way in both places, including capital letters.
* The answer goes to the command. After ``wait_for_component``, answer with the context that it returns, as in ``selected.update()``. See :doc:`tutorial_select_menus`.
* The command has stopped waiting. See the next question.

My buttons stop working after a while or after a restart
````````````````````````````````````````````````````````

``wait_for_component`` receives one click, and only until its ``timeout`` or until the bot stops.

* If the buttons should always work, use ``detect_component`` as in :doc:`tutorial_buttons`. It also answers old messages, as long as the ``custom_id`` stays the same.
* Otherwise, remove them when the time is up, with ``ctx.edit(components=[])``. :doc:`tutorial_errors` shows an answer for late clicks.

Somebody else presses the button
````````````````````````````````

Everyone who sees a message can press its buttons.

* Send the message with ``hidden=True``, so that only one person sees it.
* With ``wait_for_component``, compare the two users in ``check``, as in :doc:`tutorial_select_menus`.
* With ``detect_component``, compare ``ctx.author`` in the function. :doc:`guide_components` shows how it knows whose button it is.

The modal does not open, or can not be submitted
````````````````````````````````````````````````

1. Remove every ``ctx.defer()`` and ``ctx.send()`` before ``ctx.modal()``. The modal has to be the first response.
2. After ``wait_for_component``, open it with the new context, as in ``selected.modal()``.
3. A modal can not follow another modal. Answer the first one with a button that opens the second one.
4. If the terminal shows a ``ComponentPlacementError``, see the last question of this section.
5. If Discord shows an error after submitting, no function received the modal. Add it with ``client.add_detect_modal()``, and write the ``custom_id`` the same way in both places.

``wait_for_component`` never continues
``````````````````````````````````````

1. Compare the ``custom_id`` with the one of the button, including capital letters.
2. Let ``check`` return ``True``. Without a ``return``, the result is ``None``, which counts as ``False``.
3. If several commands wait for the same ``custom_id``, the first one takes the click. Compare the message in ``check``, as in :doc:`tutorial_select_menus`.
4. Set a ``timeout``. Without it, the function waits until the bot stops.

``ComponentPlacementError`` and other component errors
``````````````````````````````````````````````````````

The package checks components before it sends them.
The message begins with the place, counted from 0. ``components[0].components[1]`` is the second button in the first row.

* :exc:`ComponentPlacementError`: the component is not allowed there. Often a :class:`TextInput` is not in a :class:`Label`.
* :exc:`ComponentLimitError`: there are too many components, or a text is too long. A row has at most 5 buttons.
* :exc:`ComponentFieldError`: a value is missing or does not fit, such as the ``custom_id`` of a button.
* :exc:`DuplicateComponentError`: two components have the same ``custom_id``.

Finding errors
--------------

Where do I see the error?
`````````````````````````

In the terminal where the bot runs. The last line is the error, and the line with the name of your file says where it happened.
If there is nothing, write ``print("Here")`` in the first line of the function. If this does not appear either, the bot does not call the function.

How do I write the log to a file?
`````````````````````````````````

Replace the line with ``client.run()``.

.. code-block:: python

   import logging
   import os

   handler = logging.FileHandler("discord.log", encoding="utf-8")
   client.run(os.environ["DISCORD_TOKEN"], log_handler=handler, log_level=logging.INFO)

The log is in ``discord.log`` now, and not in the terminal any more. Only an error that ends the program is still shown there.
``logging.DEBUG`` writes much more, also what users have entered.

How do I ask for help?
``````````````````````

Search the `issues on GitHub <https://github.com/gunyu1019/discord-extension-interaction/issues>`__ first, and open a new one if there is no answer. It should have:

* what you did, what you expected and what happened instead
* the whole error from the terminal, from ``Traceback`` to the last line
* the smallest code that shows the problem, **without your token**
* the version of this package, and what ``python -m discord -v`` prints
