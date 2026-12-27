Limiting who can use a command
==============================

.. currentmodule:: discord.ext.interaction

In this chapter you write ``/clean``, which deletes the latest messages of a channel.
Not everyone should be able to do that, so Discord only shows the command to members who are allowed to manage messages.
At the end, the bot also notices when it lacks this permission itself, and says so.

The code
--------

Put the function above the lines that begin with ``client.add_``, and the last line of this block below them.

.. code-block:: python

   @interaction.command(description="Delete the latest messages")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_messages=True)
   @interaction.option(
       name="count", description="How many messages", min_value=1, max_value=50
   )
   async def clean(ctx: interaction.ApplicationContext, count: int):
       if not ctx.app_permissions.manage_messages:
           await ctx.send("I need the permission Manage Messages.", hidden=True)
           return
       await ctx.defer(hidden=True)
       deleted = await ctx.channel.purge(limit=count)
       await ctx.send(f"Deleted {len(deleted)} messages.")


   client.add_interaction_command(clean)

Run it
------

.. warning::

   Deleted messages can not be brought back.
   Create a new channel for this chapter and only use the command there.

Restart the bot and write a few messages in the new channel. Then use ``/clean`` with 3 as the ``count``.

The bot answers "I need the permission Manage Messages." and deletes nothing.
This is correct: in :doc:`tutorial_setup` you only gave it the permission Send Messages.

Now give the bot the permission that is missing.

1. Open the settings of your server and choose **Roles**.
2. Choose the role with the name of your bot.
3. Turn on **Manage Messages** in the permissions of the role and save the changes.

   .. photo:: permissions-role

      **Manage Messages** in the permissions of the role

Use ``/clean`` again. You do not need to restart the bot for that.
The three latest messages disappear, and the bot answers "Deleted 3 messages."
Only you can see the answers.

How it works
------------

Two different questions
```````````````````````

When a member uses ``/clean``, it is the bot that deletes the messages.
That is why there are two questions, and the code answers each of them in a different place.

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * - Question
     - May the user use the command?
     - May the bot delete messages?
   * - In the code
     - ``guild_only()`` and ``has_permission()`` above the function
     - ``ctx.app_permissions`` in the function
   * - Who checks it
     - Discord, before the command reaches the bot
     - Your function, when it runs
   * - If not
     - The command is not in the list.
     - The bot answers that it needs a permission.

The messages are only deleted if both answers are yes.
In your first try, you were allowed to use the command, but the bot was not allowed to do the work.

What the user may do
````````````````````

.. code-block:: python

   @interaction.command(description="Delete the latest messages")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_messages=True)
   async def clean(ctx: interaction.ApplicationContext, count: int):
       ...

:func:`@interaction.permission.has_permission <permission.has_permission>` names the permission that a member needs for the command.
With several, such as ``has_permission(manage_messages=True, kick_members=True)``, a member needs all of them.
You find all names in :class:`discord.Permissions`.

:func:`@interaction.permission.guild_only <permission.guild_only>` makes the command available in servers only.
Without it, the command would also appear in direct messages with the bot, where there are no server permissions and nothing to clean up.

Both settings are registered at Discord together with the command. The package does not check them again when the command runs.

``has_permission()`` is also only a default.
Administrators can allow or forbid the command for single roles, members and channels in the server settings under **Integrations**, see :doc:`guide_permissions`.

.. note::

   You do not notice this limit yourself, because the owner and the administrators of a server can use every command.
   To see the effect, ask a friend to join your server, or use a second account.
   As long as this member does not have the permission Manage Messages, ``/clean`` is not in the list.

What the bot may do
```````````````````

.. code-block:: python

   if not ctx.app_permissions.manage_messages:
       await ctx.send("I need the permission Manage Messages.", hidden=True)
       return

:attr:`ctx.app_permissions <InteractionContext.app_permissions>` contains the permissions of the bot in the channel where the command was used.
Every permission is ``True`` or ``False``, and the names are the same as in ``has_permission()``.
Discord sends the current permissions with every command. That is why the bot did not need a restart.

Without this check, deleting would fail with an error, and the user would not find out why.

Deleting the messages
`````````````````````

.. code-block:: python

   await ctx.defer(hidden=True)
   deleted = await ctx.channel.purge(limit=count)
   await ctx.send(f"Deleted {len(deleted)} messages.")

Deleting can take longer than 3 seconds, so the command defers the response first.
As in :doc:`tutorial_responses`, the message after ``ctx.defer(hidden=True)`` is hidden as well.

``ctx.channel`` is the channel where the command was used.
Its method ``purge()`` comes from discord.py. It deletes the latest messages, up to the number in ``limit``, and returns the deleted messages as a list.
To find the messages, the bot also needs the permission Read Message History.

Messages that are older than 14 days are deleted one by one, which is slow. That is a good reason for ``max_value=50`` in the option.

Complete code
-------------

.. code-block:: python
   :caption: bot.py

   import asyncio
   import os
   import random

   import discord
   from discord.ext import interaction

   intents = discord.Intents.default()
   client = interaction.Client(global_sync_command=True, intents=intents)


   @interaction.command(description="Say hello to the bot")
   async def hello(ctx: interaction.ApplicationContext):
       await ctx.send("Hello!")


   @interaction.command(description="Show who used the command")
   async def whoami(ctx: interaction.ApplicationContext):
       await ctx.send(f"You are {ctx.author.display_name}.")


   @interaction.command(description="Get a fortune that only you can see")
   async def fortune(ctx: interaction.ApplicationContext):
       result = random.choice(["Great luck", "Good luck", "A quiet day"])
       await ctx.send(f"Your fortune: {result}", hidden=True)


   @interaction.command(description="Let the bot choose your lunch")
   async def lunch(ctx: interaction.ApplicationContext):
       await ctx.defer()
       await asyncio.sleep(5)  # Something that takes a while.
       menu = random.choice(["noodles", "curry", "a sandwich"])
       await ctx.send(f"How about {menu}?")


   @interaction.command(description="Roll a die")
   @interaction.option(
       name="sides", description="Number of sides", min_value=2, max_value=100
   )
   async def roll(ctx: interaction.ApplicationContext, sides: int = 6):
       await ctx.send(f"You rolled {random.randint(1, sides)}.")


   @interaction.command(description="Buy a member a coffee")
   @interaction.option(name="member", description="Who gets the coffee")
   @interaction.option(
       name="size",
       description="Size of the cup",
       choices=[
           interaction.CommandOptionChoice("Small", "small"),
           interaction.CommandOptionChoice("Large", "large"),
       ],
   )
   async def coffee(
       ctx: interaction.ApplicationContext, member: discord.Member, size: str
   ):
       await ctx.send(f"{member.mention}, here is a {size} coffee for you.")


   @interaction.command(description="Control the light")
   async def light(ctx: interaction.ApplicationContext):
       buttons = interaction.ActionRow(
           [
               interaction.Button(discord.ButtonStyle.success, "On", custom_id="light_on"),
               interaction.Button(
                   discord.ButtonStyle.danger, "Off", custom_id="light_off"
               ),
           ]
       )
       await ctx.send("The light is off.", components=[buttons])


   @interaction.detect_component(custom_id="light_on")
   async def light_on(ctx: interaction.ComponentsContext):
       await ctx.update("The light is on.")


   @interaction.detect_component(custom_id="light_off")
   async def light_off(ctx: interaction.ComponentsContext):
       await ctx.update("The light is off.")


   @interaction.command(description="Praise a member")
   async def praise(ctx: interaction.ApplicationContext):
       menu = interaction.UserSelection("praise_member", placeholder="Choose a member")
       await ctx.send("Who did a good job?", components=[menu], hidden=True)


   @interaction.detect_component(custom_id="praise_member")
   async def praise_member(ctx: interaction.ComponentsContext):
       member = ctx.resolved_values[0]
       await ctx.send(f"Well done, {member.mention}!")


   @interaction.command(description="Order a drink")
   async def order(ctx: interaction.ApplicationContext):
       menu = interaction.Selection(
           "drink",
           options=[
               interaction.SelectOption("Coffee", "coffee"),
               interaction.SelectOption("Green tea", "green tea"),
               interaction.SelectOption("Orange juice", "orange juice"),
           ],
           placeholder="Choose a drink",
       )
       message = await ctx.send("What would you like to drink?", components=[menu])

       def check(selected: interaction.ComponentsContext) -> bool:
           return selected.message.id == message.id and selected.author == ctx.author

       try:
           selected = await client.wait_for_component("drink", check=check, timeout=30)
       except asyncio.TimeoutError:
           await ctx.edit(content="You did not order anything.", components=[])
           return
       await selected.update(f"One {selected.values[0]}, please!", components=[])


   @interaction.command(description="Send feedback about the server")
   async def feedback(ctx: interaction.ApplicationContext):
       await ctx.modal(
           "feedback_form",
           "Feedback",
           [
               interaction.Label(
                   interaction.TextInput(
                       "title", style=discord.TextStyle.short, max_length=50
                   ),
                   label="Title",
               ),
               interaction.Label(
                   interaction.TextInput(
                       "content", style=discord.TextStyle.paragraph, required=False
                   ),
                   label="Details",
                   description="You can leave this empty.",
               ),
           ],
       )


   @interaction.detect_modal(custom_id="feedback_form")
   async def feedback_form(ctx: interaction.ModalSubmitContext):
       title = ctx.get_component("title").value
       content = ctx.get_component("content").value
       print(f"{ctx.author}: {title} / {content}")
       await ctx.send(f"Thank you for your feedback: {title}", hidden=True)


   @interaction.command(description="Delete the latest messages")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_messages=True)
   @interaction.option(
       name="count", description="How many messages", min_value=1, max_value=50
   )
   async def clean(ctx: interaction.ApplicationContext, count: int):
       if not ctx.app_permissions.manage_messages:
           await ctx.send("I need the permission Manage Messages.", hidden=True)
           return
       await ctx.defer(hidden=True)
       deleted = await ctx.channel.purge(limit=count)
       await ctx.send(f"Deleted {len(deleted)} messages.")


   client.add_interaction_command(hello)
   client.add_interaction_command(whoami)
   client.add_interaction_command(fortune)
   client.add_interaction_command(lunch)
   client.add_interaction_command(roll)
   client.add_interaction_command(coffee)
   client.add_interaction_command(light)
   client.add_detect_component(light_on)
   client.add_detect_component(light_off)
   client.add_interaction_command(praise)
   client.add_detect_component(praise_member)
   client.add_interaction_command(order)
   client.add_interaction_command(feedback)
   client.add_detect_modal(feedback_form)
   client.add_interaction_command(clean)
   client.run(os.environ["DISCORD_TOKEN"])

Common mistakes
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What you see
     - What to do
   * - ``ValueError: has_permission() needs at least one permission set to True.``
     - The parentheses are empty. Write a permission into them, like ``manage_messages=True``.
   * - ``TypeError: Unknown permission name: 'manage_message'``
     - The name is misspelled. Look it up in :class:`discord.Permissions`.
   * - ``TypeError: guild_only() takes 0 positional arguments but 1 was given``
     - The parentheses after ``guild_only`` are missing.
   * - ``TypeError: light_on: permissions can only be set on a top-level command, ...``
     - The decorator is above the function of a button, a select menu or a modal. It only works on commands.
   * - ``Forbidden: 403 Forbidden (error code: 50013): Missing Permissions``
     - The bot tried something that it has no permission for. Check ``ctx.app_permissions`` before, as in this chapter.
   * - The bot still answers "I need the permission Manage Messages."
     - Check that the role of the bot was saved. A channel can also deny the permission in its own settings.
   * - The bot answers "Deleted 0 messages."
     - The channel is empty, or the bot does not have the permission Read Message History there.

Next chapter
------------

The bot says what is wrong when a permission is missing. But you can not foresee every problem like this one.
In :doc:`tutorial_errors` the user gets an answer even if a command fails unexpectedly.
