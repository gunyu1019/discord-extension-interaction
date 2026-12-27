Restricting commands
====================

.. currentmodule:: discord.ext.interaction

Restricts a command by the permissions of the user and checks the permissions of the bot.
The ``/clean`` command of this chapter deletes the latest messages of a channel. It is displayed only to members with the permission Manage Messages.

Writing the command
-------------------

Add the command above the ``client.add_...`` lines, and register it below them.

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

The user and the bot require separate permissions. The messages are deleted only if both conditions are met.

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * -
     - Permission of the user
     - Permission of the bot
   * - Purpose
     - Whether the user can use the command
     - Whether the bot can delete messages
   * - Code
     - ``guild_only()`` and ``has_permission()``
     - ``ctx.app_permissions``
   * - Checked by
     - Discord, before the command is sent to the bot
     - The function of the command
   * - If not met
     - The command is not displayed in the list
     - The bot responds with the required permission

Permissions of the user
-----------------------

.. code-block:: python

   @interaction.command(description="Delete the latest messages")
   @interaction.permission.guild_only()
   @interaction.permission.has_permission(manage_messages=True)
   async def clean(ctx: interaction.ApplicationContext, count: int):
       ...

* :func:`@interaction.permission.has_permission <permission.has_permission>` - Specifies the permissions required to use the command. If multiple permissions are specified, such as ``has_permission(manage_messages=True, kick_members=True)``, all of them are required. For the names of the permissions, see :class:`discord.Permissions`.
* :func:`@interaction.permission.guild_only <permission.guild_only>` - Restricts the command to servers. Without it, the command is also displayed in direct messages with the bot.

Both settings are registered on Discord together with the command. The package does not check them again when the command is used.

``has_permission()`` specifies only the default. Administrators can allow or deny the command for each role, member and channel under **Integrations** in the server settings.
For details, see :doc:`guide_permissions`.

.. note::

   The owner and the administrators of a server can use all commands, regardless of the restriction.
   Test the restriction with an account that does not have the permission Manage Messages.

Permissions of the bot
----------------------

.. code-block:: python

   if not ctx.app_permissions.manage_messages:
       await ctx.send("I need the permission Manage Messages.", hidden=True)
       return

:attr:`ctx.app_permissions <InteractionContext.app_permissions>` is a :class:`discord.Permissions` object with the permissions of the bot in the channel in which the command was used.
Discord sends the current permissions with every command, so changes are applied without a restart.

Without this check, an error occurs when the messages are deleted, and the user receives no response.

Deleting messages
-----------------

.. code-block:: python

   await ctx.defer(hidden=True)
   deleted = await ctx.channel.purge(limit=count)
   await ctx.send(f"Deleted {len(deleted)} messages.")

``ctx.channel`` is the channel in which the command was used.
``purge()`` is a method of discord.py that deletes up to ``limit`` of the latest messages and returns the deleted messages as a list.

* The bot also requires the permission Read Message History to find the messages.
* Deleting can take longer than 3 seconds, so the response is deferred. After ``ctx.defer(hidden=True)``, the following ``ctx.send()`` is also displayed only to the user.
* Messages older than 14 days are deleted one by one, which takes longer. The example limits the number of messages with ``max_value=50``.

Running the bot
---------------

.. warning::

   Deleted messages cannot be restored. Test the command in a separate channel.

Restart the bot, send some messages in the test channel and run ``/clean`` with ``count`` set to 3.
The bot was added with the permission Send Messages only in :doc:`tutorial_setup`, so it responds with "I need the permission Manage Messages."

Grant the permission to the bot in the server settings.

1. Open the server settings and select **Roles**.
2. Select the role with the name of the bot.
3. Enable **Manage Messages** in the permissions of the role and save the changes.

   .. photo:: permissions-role

      **Manage Messages** in the permissions of the role

Run ``/clean`` again. The three latest messages are deleted, and the bot responds with "Deleted 3 messages."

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

Troubleshooting
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Symptom
     - Solution
   * - ``ValueError: has_permission() needs at least one permission set to True.``
     - Specify at least one permission, such as ``manage_messages=True``.
   * - ``TypeError: Unknown permission name: 'manage_message'``
     - The name of the permission is incorrect. For the available names, see :class:`discord.Permissions`.
   * - ``TypeError: guild_only() takes 0 positional arguments but 1 was given``
     - The parentheses after ``guild_only`` are missing.
   * - ``TypeError: light_on: permissions can only be set on a top-level command, ...``
     - The decorator was used on the handler of a component or a modal. It is only available for commands.
   * - ``Forbidden: 403 Forbidden (error code: 50013): Missing Permissions``
     - The bot does not have the permission for the operation. Check ``ctx.app_permissions`` first, as in the example.
   * - The bot keeps responding with "I need the permission Manage Messages."
     - Check that the changes to the role were saved, and that the permission is not denied in the channel settings.
   * - The bot responds with "Deleted 0 messages."
     - The channel has no messages, or the bot does not have the permission Read Message History.

Next steps
----------

:doc:`tutorial_errors` describes how to respond to the user when an unexpected error occurs.
