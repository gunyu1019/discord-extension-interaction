Splitting the code into files
=============================

.. currentmodule:: discord.ext.interaction

In this chapter you split ``bot.py``, which has more than 200 lines by now, into several files.
Commands that belong together move into a file of their own, so that you find them again when the bot grows.
At the end, the bot does exactly the same as before. Only the code looks different.

The code
--------

You begin with one command, ``/clean``. The others follow when that works.

Create a folder ``cogs`` next to ``bot.py``, and the file ``moderation.py`` in it.

.. code-block:: text

   my-bot/
   ├── bot.py
   └── cogs/
       └── moderation.py

Copy the function ``clean`` with its decorators into the new file.
It goes into a class, so it is indented by four more spaces, and it gets ``self`` as its first parameter.

.. code-block:: python
   :caption: cogs/moderation.py

   from discord.ext import interaction


   class Moderation:
       @interaction.command(description="Delete the latest messages")
       @interaction.permission.guild_only()
       @interaction.permission.has_permission(manage_messages=True)
       @interaction.option(
           name="count", description="How many messages", min_value=1, max_value=50
       )
       async def clean(self, ctx: interaction.ApplicationContext, count: int):
           if not ctx.app_permissions.manage_messages:
               await ctx.send("I need the permission Manage Messages.", hidden=True)
               return
           await ctx.defer(hidden=True)
           deleted = await ctx.channel.purge(limit=count)
           await ctx.send(f"Deleted {len(deleted)} messages.")


   def setup(client: interaction.Client):
       client.add_interaction_cog(Moderation())

Then change two things in ``bot.py``.

1. Delete the function ``clean`` with its decorators.
2. Replace the line ``client.add_interaction_command(clean)`` with this one:

.. code-block:: python
   :caption: bot.py

   client.load_extension("cogs.moderation")

Everything else in ``bot.py`` stays as it is.

Run it
------

Restart the bot with ``python bot.py`` as before and use ``/clean``.
It does the same as in :doc:`tutorial_permissions`, and the other commands work too.

Discord does not notice the move.
The name, the description and the options of ``/clean`` are the same, so the synchronization has nothing to change.

How it works
------------

The cog
```````

The class ``Moderation`` is a *cog*: it groups the commands of one topic.
Listeners and the functions for buttons, select menus and modals can be in it too.

A cog is an ordinary class, and its methods have the decorators you already know.
As in every method, the first parameter is ``self``, the object that the method belongs to. ``ctx`` comes second, and the options follow.

Loading the file
````````````````

.. code-block:: python
   :caption: cogs/moderation.py

   def setup(client: interaction.Client):
       client.add_interaction_cog(Moderation())

:meth:`Client.load_extension` imports the file and calls its function ``setup``. A file that is loaded like this is called an *extension*.
The variable ``client`` only exists in ``bot.py``, so ``setup`` receives the client as an argument.
It is a normal function, without ``async``.

:meth:`Client.add_interaction_cog` adds everything in the cog at once. It needs an object, not the class, so do not forget the parentheses in ``Moderation()``.

You write the name of the file as in an import: ``cogs.moderation`` stands for ``cogs/moderation.py``.
Python looks for the folder ``cogs`` next to ``bot.py``.

If the line with ``load_extension`` is missing, the client does not know the commands of the file, and the synchronization deletes them at Discord.

Move the rest
-------------

Move the other functions in the same way, one file at a time.
For each file, delete the functions and their ``client.add_...`` lines in ``bot.py`` and add a line with ``client.load_extension()``.
The bot works after every file, so restart it each time and try something that you have moved.

.. list-table::
   :header-rows: 1
   :widths: 25 20 55

   * - File
     - Class
     - Functions
   * - ``cogs/basic.py``
     - ``Basic``
     - ``hello``, ``whoami``, ``fortune``, ``lunch``, ``roll``, ``coffee``, ``divide``
   * - ``cogs/panels.py``
     - ``Panels``
     - ``light``, ``praise``, ``order``, ``feedback`` and the functions for their buttons, select menu and modal
   * - ``cogs/errors.py``
     - ``Errors``
     - ``report_error`` and the three listeners

Each file imports what it uses at the top, and has a function ``setup`` below the class.
This is what changes in the code that you move:

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - In one file
     - In a cog
   * - ``async def hello(ctx: ...)``
     - ``async def hello(self, ctx: ...)``
   * - ``@client.listener()``
     - ``@interaction.listener()``
   * - ``await report_error(ctx, error)``
     - ``await self.report_error(ctx, error)``
   * - ``await client.wait_for_component(...)``
     - ``await self.client.wait_for_component(...)``
   * - ``client.add_interaction_command(...)``, ``client.add_detect_component(...)``, ``client.add_detect_modal(...)``
     - Not needed, because ``client.add_interaction_cog()`` adds everything

There is no ``client`` yet when Python reads the class.
That is why listeners have the decorator :func:`@interaction.listener <listener>` here. It marks the method, and the client begins to call it when the cog is added.

The client in a cog
```````````````````

``/order`` needs the client to wait for the select menu.
The cog receives it when it is created and keeps it as ``self.client``.

.. code-block:: python
   :caption: cogs/panels.py

   class Panels:
       def __init__(self, client: interaction.Client):
           self.client = client

       # The commands and the other functions


   def setup(client: interaction.Client):
       client.add_interaction_cog(Panels(client))

The other cogs do not use the client, so they have no ``__init__``.

All files at once
`````````````````

``client.load_extensions("cogs")`` loads all files of the folder. It can replace the four lines with ``client.load_extension()``.
A changed file can even be loaded again while the bot is running. :doc:`guide_extensions` shows how.

Complete code
-------------

.. code-block:: text

   my-bot/
   ├── bot.py
   └── cogs/
       ├── basic.py
       ├── errors.py
       ├── moderation.py
       └── panels.py

.. code-block:: python
   :caption: bot.py

   import os

   import discord
   from discord.ext import interaction

   intents = discord.Intents.default()
   client = interaction.Client(global_sync_command=True, intents=intents)

   client.load_extension("cogs.basic")
   client.load_extension("cogs.panels")
   client.load_extension("cogs.moderation")
   client.load_extension("cogs.errors")

   client.run(os.environ["DISCORD_TOKEN"])

.. code-block:: python
   :caption: cogs/basic.py

   import asyncio
   import random

   import discord
   from discord.ext import interaction


   class Basic:
       @interaction.command(description="Say hello to the bot")
       async def hello(self, ctx: interaction.ApplicationContext):
           await ctx.send("Hello!")

       @interaction.command(description="Show who used the command")
       async def whoami(self, ctx: interaction.ApplicationContext):
           await ctx.send(f"You are {ctx.author.display_name}.")

       @interaction.command(description="Get a fortune that only you can see")
       async def fortune(self, ctx: interaction.ApplicationContext):
           result = random.choice(["Great luck", "Good luck", "A quiet day"])
           await ctx.send(f"Your fortune: {result}", hidden=True)

       @interaction.command(description="Let the bot choose your lunch")
       async def lunch(self, ctx: interaction.ApplicationContext):
           await ctx.defer()
           await asyncio.sleep(5)  # Something that takes a while.
           menu = random.choice(["noodles", "curry", "a sandwich"])
           await ctx.send(f"How about {menu}?")

       @interaction.command(description="Roll a die")
       @interaction.option(
           name="sides", description="Number of sides", min_value=2, max_value=100
       )
       async def roll(self, ctx: interaction.ApplicationContext, sides: int = 6):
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
           self, ctx: interaction.ApplicationContext, member: discord.Member, size: str
       ):
           await ctx.send(f"{member.mention}, here is a {size} coffee for you.")

       @interaction.command(description="Divide two numbers")
       async def divide(self, ctx: interaction.ApplicationContext, a: float, b: float):
           if b == 0:
               await ctx.send("I can not divide by 0.", hidden=True)
               return
           await ctx.send(f"{a} / {b} = {a / b}")


   def setup(client: interaction.Client):
       client.add_interaction_cog(Basic())

.. code-block:: python
   :caption: cogs/panels.py

   import asyncio

   import discord
   from discord.ext import interaction


   class Panels:
       def __init__(self, client: interaction.Client):
           self.client = client

       @interaction.command(description="Control the light")
       async def light(self, ctx: interaction.ApplicationContext):
           buttons = interaction.ActionRow(
               [
                   interaction.Button(
                       discord.ButtonStyle.success, "On", custom_id="light_on"
                   ),
                   interaction.Button(
                       discord.ButtonStyle.danger, "Off", custom_id="light_off"
                   ),
               ]
           )
           await ctx.send("The light is off.", components=[buttons])

       @interaction.detect_component(custom_id="light_on")
       async def light_on(self, ctx: interaction.ComponentsContext):
           await ctx.update("The light is on.")

       @interaction.detect_component(custom_id="light_off")
       async def light_off(self, ctx: interaction.ComponentsContext):
           await ctx.update("The light is off.")

       @interaction.command(description="Praise a member")
       async def praise(self, ctx: interaction.ApplicationContext):
           menu = interaction.UserSelection("praise_member", placeholder="Choose a member")
           await ctx.send("Who did a good job?", components=[menu], hidden=True)

       @interaction.detect_component(custom_id="praise_member")
       async def praise_member(self, ctx: interaction.ComponentsContext):
           member = ctx.resolved_values[0]
           await ctx.send(f"Well done, {member.mention}!")

       @interaction.command(description="Order a drink")
       async def order(self, ctx: interaction.ApplicationContext):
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
               selected = await self.client.wait_for_component(
                   "drink", check=check, timeout=30
               )
           except asyncio.TimeoutError:
               await ctx.edit(content="You did not order anything.", components=[])
               return
           await selected.update(f"One {selected.values[0]}, please!", components=[])

       @interaction.command(description="Send feedback about the server")
       async def feedback(self, ctx: interaction.ApplicationContext):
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
       async def feedback_form(self, ctx: interaction.ModalSubmitContext):
           title = ctx.get_component("title").value
           content = ctx.get_component("content").value
           print(f"{ctx.author}: {title} / {content}")
           await ctx.send(f"Thank you for your feedback: {title}", hidden=True)


   def setup(client: interaction.Client):
       client.add_interaction_cog(Panels(client))

.. code-block:: python
   :caption: cogs/moderation.py

   from discord.ext import interaction


   class Moderation:
       @interaction.command(description="Delete the latest messages")
       @interaction.permission.guild_only()
       @interaction.permission.has_permission(manage_messages=True)
       @interaction.option(
           name="count", description="How many messages", min_value=1, max_value=50
       )
       async def clean(self, ctx: interaction.ApplicationContext, count: int):
           if not ctx.app_permissions.manage_messages:
               await ctx.send("I need the permission Manage Messages.", hidden=True)
               return
           await ctx.defer(hidden=True)
           deleted = await ctx.channel.purge(limit=count)
           await ctx.send(f"Deleted {len(deleted)} messages.")


   def setup(client: interaction.Client):
       client.add_interaction_cog(Moderation())

.. code-block:: python
   :caption: cogs/errors.py

   import discord
   from discord.ext import interaction


   class Errors:
       async def report_error(self, ctx: interaction.InteractionContext, error: Exception):
           if isinstance(error, discord.Forbidden):
               text = "I do not have the permission to do that."
           else:
               text = "Something went wrong. Please try again later."
           # A deferred response is already hidden or not, which can not be changed.
           await ctx.send(text, hidden=not ctx.deferred)

       @interaction.listener()
       async def on_interaction_command_error(
           self, ctx: interaction.ApplicationContext, error: Exception
       ):
           await self.report_error(ctx, error)

       @interaction.listener()
       async def on_component_error(
           self, ctx: interaction.ComponentsContext, error: Exception
       ):
           await self.report_error(ctx, error)

       @interaction.listener()
       async def on_components_cancelled(self, ctx: interaction.ComponentsContext):
           await ctx.send("You can not use this, or not any more.", hidden=True)


   def setup(client: interaction.Client):
       client.add_interaction_cog(Errors())

Common mistakes
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What you see
     - What to do
   * - ``ExtensionNotFound: Extension '...' could not be loaded or found.`` or ``ModuleNotFoundError: No module named 'cogs...'``
     - Write the name with a dot and without ``.py``: ``"cogs.moderation"``. If it is right, check the name of the file and that the folder ``cogs`` is next to ``bot.py``.
   * - ``NoEntryPointError: Extension 'cogs.moderation' has no 'setup' function.``
     - Add the function ``setup`` at the end of the file. It is not part of the class, so it is not indented.
   * - ``ExtensionFailed: Extension 'cogs.moderation' raised an error: ...``
     - There is an error in this file. The end of the message says which one. The next three rows are examples.
   * - ``... TypeError: add_interaction_cog() needs an instance, not the class 'Moderation'.``
     - The parentheses are missing. Write ``Moderation()``.
   * - ``... NameError: name 'client' is not defined``
     - Replace ``@client.listener()`` with ``@interaction.listener()``.
   * - ``... CommandRegistrationError: The command clean is already an existing command.``
     - The command is still in ``bot.py``. Delete the function there, and the line that adds it.
   * - ``TypeError: Basic.hello() takes 1 positional argument but 2 were given``
     - ``self`` is missing as the first parameter of the method.

Next chapter
------------

This was the last chapter. Your bot has commands with options, buttons, select menus and a modal, it checks permissions, and it tells users when something goes wrong.

From here on, the guides explain one feature each. Begin with :doc:`guide_commands`.
:doc:`guide_components_v2` and :doc:`guide_extensions` are good ideas after that.
If something does not work, look for it in :doc:`faq`.
