Splitting the code into files
=============================

.. currentmodule:: discord.ext.interaction

Splits ``bot.py`` into multiple files by feature, using cogs and extensions. The behavior of the bot does not change.

* **Cog** - A class that groups related commands, listeners and handlers
* **Extension** - A Python file that is loaded with :meth:`Client.load_extension`

Creating an extension
---------------------

Move the ``/clean`` command to a separate file. Create the folder ``cogs`` next to ``bot.py``, and the file ``moderation.py`` in it.

.. code-block:: text

   my-bot/
   ├── bot.py
   └── cogs/
       └── moderation.py

Move the function ``clean`` including its decorators into a class, and add ``self`` as the first parameter.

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

Change ``bot.py`` as follows. The remaining code does not change.

1. Delete the function ``clean`` including its decorators.
2. Replace ``client.add_interaction_command(clean)`` with the following line.

.. code-block:: python
   :caption: bot.py

   client.load_extension("cogs.moderation")

Restart the bot with ``python bot.py`` and run ``/clean``. It works in the same way as in :doc:`tutorial_permissions`.
The name, description and options are unchanged, so the command on Discord is not modified.

Defining a cog
``````````````

A cog is a regular class. Its methods use the same decorators as functions.
The first parameter is ``self``, followed by ``ctx`` and the options.

Loading an extension
````````````````````

.. code-block:: python
   :caption: cogs/moderation.py

   def setup(client: interaction.Client):
       client.add_interaction_cog(Moderation())

:meth:`Client.load_extension` imports the file and calls its function ``setup`` with the client.
``setup`` must be a regular function without ``async``.

* The name of the file is specified in the same way as in an import statement: ``cogs/moderation.py`` is ``cogs.moderation``. The folder ``cogs`` must be in the same location as ``bot.py``.
* :meth:`Client.add_interaction_cog` registers all commands, listeners and handlers of the cog. An instance (``Moderation()``) must be passed, not the class.
* If ``load_extension`` is not called, the commands of the file are not registered and are deleted from Discord during the synchronization.

Moving the remaining code
-------------------------

Move the remaining functions in the same way. For each file, delete the functions and their ``client.add_...`` lines from ``bot.py``, and add a ``client.load_extension()`` line.
The bot can be run after each file, so check the result step by step.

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
     - ``light``, ``praise``, ``order``, ``feedback`` and the handlers of their components and modal
   * - ``cogs/errors.py``
     - ``Errors``
     - ``report_error`` and the three listeners

Import the required modules at the top of each file, and define ``setup`` below the class.
The following parts of the code must be changed.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - ``bot.py``
     - Cog
   * - ``async def hello(ctx: ...)``
     - ``async def hello(self, ctx: ...)``
   * - ``@client.listener()``
     - ``@interaction.listener()``
   * - ``await report_error(ctx, error)``
     - ``await self.report_error(ctx, error)``
   * - ``await client.wait_for_component(...)``
     - ``await self.client.wait_for_component(...)``
   * - ``client.add_interaction_command(...)``, ``client.add_detect_component(...)``, ``client.add_detect_modal(...)``
     - Not required. Registered by ``client.add_interaction_cog()``

The ``client`` is not available when the class is defined. In a cog, use :func:`@interaction.listener <listener>` to define a listener. It is registered when the cog is added.

Using the client in a cog
`````````````````````````

``/order`` requires the client for ``wait_for_component()``.
Pass the client when the cog is created and store it as ``self.client``.

.. code-block:: python
   :caption: cogs/panels.py

   class Panels:
       def __init__(self, client: interaction.Client):
           self.client = client

       # The commands and the other functions


   def setup(client: interaction.Client):
       client.add_interaction_cog(Panels(client))

Cogs that do not use the client do not require ``__init__``.

Loading all files
`````````````````

``client.load_extensions("cogs")`` loads all files of a folder and can replace the four ``client.load_extension()`` calls.
To reload a file while the bot is running, see :doc:`guide_extensions`.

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

Troubleshooting
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Symptom
     - Solution
   * - ``ExtensionNotFound: Extension '...' could not be loaded or found.`` or ``ModuleNotFoundError: No module named 'cogs...'``
     - Specify the name with a dot and without ``.py``, such as ``"cogs.moderation"``. Check the name of the file and that the folder ``cogs`` is in the same location as ``bot.py``.
   * - ``NoEntryPointError: Extension 'cogs.moderation' has no 'setup' function.``
     - Define the function ``setup`` at the end of the file, outside of the class.
   * - ``ExtensionFailed: Extension 'cogs.moderation' raised an error: ...``
     - An error occurred in the file. The cause is at the end of the message. The next three rows are examples.
   * - ``... TypeError: add_interaction_cog() needs an instance, not the class 'Moderation'.``
     - The parentheses are missing. Pass ``Moderation()``.
   * - ``... NameError: name 'client' is not defined``
     - Replace ``@client.listener()`` with ``@interaction.listener()``.
   * - ``... CommandRegistrationError: The command clean is already an existing command.``
     - The command is also registered in ``bot.py``. Delete the function and its registration from ``bot.py``.
   * - ``TypeError: Basic.hello() takes 1 positional argument but 2 were given``
     - ``self`` is missing as the first parameter of the method.

Next steps
----------

This is the last chapter of the tutorial. For details on each feature, see the guides.

* :doc:`guide_commands` - Types of commands and subcommands
* :doc:`guide_components_v2` - Layouts of messages
* :doc:`guide_extensions` - Loading, unloading and reloading extensions
* :doc:`faq` - Common errors and solutions
