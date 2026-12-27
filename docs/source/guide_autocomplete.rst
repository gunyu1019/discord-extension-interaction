Autocomplete
============

.. currentmodule:: discord.ext.interaction

With autocomplete, the bot suggests values for an option while the user types.
This guide shows how to write the function that suggests them, and what it knows about the input.

Choices or autocomplete
-----------------------

.. list-table::
   :header-rows: 1
   :widths: 30 35 35

   * -
     - ``choices``
     - Autocomplete
   * - Number of values
     - Up to 25
     - Any number, up to 25 at a time
   * - Where they come from
     - Fixed when the command is registered
     - From your code, new for every input
   * - Other values
     - Not possible
     - The user can send any value

Use :doc:`choices <guide_options>` for a short list that stays the same, and autocomplete for everything else.
Both are for options of the types ``str``, ``int`` and ``float``, but an option can only have one of them.

Suggesting values
-----------------

Set ``autocomplete=True`` for the option, and write a second function with ``@tag.autocomplete()``, where ``tag`` is the command.

.. code-block:: python

   TAGS = {
       "rules": "Be kind to each other.",
       "roles": "You can choose your roles in the channel #roles.",
       "voice": "Mute your microphone if you do not speak.",
   }


   @interaction.command(description="Show a saved text")
   @interaction.option(name="name", description="Name of the text", autocomplete=True)
   async def tag(ctx: interaction.ApplicationContext, name: str):
       if name not in TAGS:
           await ctx.send(f"There is no text called {name}.", hidden=True)
           return
       await ctx.send(TAGS[name])


   @tag.autocomplete(option_name="name")
   async def suggest_tags(ctx: interaction.AutocompleteContext):
       typed = ctx.options["name"].lower()
       return [name for name in TAGS if typed in name][:25]


   client.add_interaction_command(tag)

As long as nothing is typed, the user sees all three names. After an ``r``, only "rules" and "roles" are left.

.. photo:: autocomplete-suggestions

   The suggestions for what the user has typed

* The function runs again when the input changes. ``ctx.options`` has the new text then.
* At most 25 suggestions are allowed. ``[:25]`` cuts off the rest.
* The user can ignore the suggestions and send something else. Always check the value in the command, as ``tag`` does.
* In a cog, the function is a method that begins with ``self``, as usual.

Names and values
----------------

A text in the list is both what the user sees and what the command receives.
If the two differ, use :class:`CommandOptionChoice`.

.. code-block:: python

   EVENTS = {"101": "Movie night", "102": "Chess tournament", "103": "Karaoke"}


   @interaction.command(description="Join an event")
   @interaction.option(name="event", description="Name of the event", autocomplete=True)
   async def join(ctx: interaction.ApplicationContext, event: str):
       if event not in EVENTS:
           await ctx.send("Please choose an event from the list.", hidden=True)
           return
       await ctx.send(f"{ctx.author.display_name} joins: {EVENTS[event]}")


   @join.autocomplete(option_name="event")
   async def suggest_events(ctx: interaction.AutocompleteContext):
       typed = ctx.options["event"].lower()
       await ctx.autocomplete(
           [
               interaction.CommandOptionChoice(title, number)
               for number, title in EVENTS.items()
               if typed in title.lower()
           ]
       )


   client.add_interaction_command(join)

The user sees "Movie night", and ``event`` is ``"101"``.

:meth:`ctx.autocomplete() <AutocompleteContext.autocomplete>` does the same as ``return``, and you can still run code after it.
It only takes ``CommandOptionChoice`` objects. A returned list can also have ``str``, ``int`` and ``float`` in it.

What the user has entered
-------------------------

``ctx.options`` has the input so far. The keys are the names of the options, even if the parameters have other names.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Option
     - Value in ``ctx.options``
   * - The one where the user is typing
     - Always a ``str``, also for ``int`` and ``float``. It is ``""`` at the beginning.
   * - Others with ``str``, ``int``, ``float``, ``bool``
     - The value with its own type
   * - Others with a user, role, channel or file
     - A :class:`discord.Object`, which only has an ``id``
   * - Those that are still empty
     - Not there, even if they are required. Read them with ``ctx.options.get()``.

``ctx.option_focused`` is a list with the name of the option where the user is typing.
``ctx.author``, ``ctx.guild`` and the other :doc:`attributes of a context <guide_responses>` are there as well.

This option takes any number of minutes and suggests the usual ones.
The input is compared as a text, but the suggestions are numbers, because ``minutes`` is an ``int``.

.. code-block:: python

   @interaction.command(description="Start a timer")
   @interaction.option(
       name="minutes", description="Length", min_value=1, max_value=600, autocomplete=True
   )
   async def timer(ctx: interaction.ApplicationContext, minutes: int):
       await ctx.send(f"The timer ends in {minutes} minutes.")


   @timer.autocomplete(option_name="minutes")
   async def suggest_minutes(ctx: interaction.AutocompleteContext):
       typed = ctx.options["minutes"]
       return [x for x in (5, 10, 15, 30, 60, 90, 120) if str(x).startswith(typed)]


   client.add_interaction_command(timer)

Suggestions that depend on another option
-----------------------------------------

.. code-block:: python

   MENU = {
       "Drinks": ["Coffee", "Green tea", "Lemonade"],
       "Food": ["Cheesecake", "Sandwich", "Tomato soup"],
   }


   @interaction.command(description="Order in the café of the server")
   @interaction.option(
       name="kind",
       description="Drinks or food",
       choices=[interaction.CommandOptionChoice(x, x) for x in MENU],
   )
   @interaction.option(name="item", description="What you want", autocomplete=True)
   async def order(ctx: interaction.ApplicationContext, kind: str, item: str):
       if item not in MENU[kind]:
           await ctx.send(f"{item} is not on the menu.", hidden=True)
           return
       await ctx.send(f"Here you are: {item}")


   @order.autocomplete(option_name="item")
   async def suggest_items(ctx: interaction.AutocompleteContext):
       items = MENU.get(ctx.options.get("kind"), [])
       typed = ctx.options["item"].lower()
       return [x for x in items if typed in x.lower()]


   client.add_interaction_command(order)

With "Food" in ``kind``, the user only sees food in ``item``.
Users can fill in the options in any order. If ``kind`` is still empty, the list is empty as well.

Subcommands
-----------

A subcommand has its own ``autocomplete()``. Its options are one level deeper, in ``ctx.options["subcommand"].options``.

.. code-block:: python

   SONGS = ["Blue Sky", "Night Train", "Rainy Day"]


   @interaction.command(description="Songs for the voice channel")
   async def playlist(ctx: interaction.ApplicationContext):
       pass


   @playlist.subcommand(description="Add a song")
   @interaction.option(name="song", description="Title", autocomplete=True)
   async def add(ctx: interaction.ApplicationContext, song: str):
       await ctx.send(f"Added: {song}")


   @playlist.subcommand(description="Remove a song")
   @interaction.option(name="song", description="Title", autocomplete=True)
   async def remove(ctx: interaction.ApplicationContext, song: str):
       await ctx.send(f"Removed: {song}")


   @add.autocomplete(option_name="song")
   @remove.autocomplete(option_name="song")
   async def suggest_songs(ctx: interaction.AutocompleteContext):
       typed = ctx.options["subcommand"].options["song"].lower()
       return [song for song in SONGS if typed in song.lower()][:25]


   client.add_interaction_command(playlist)

One function can suggest values for several options, as ``suggest_songs`` does.
For a subcommand in a group, the options are in ``ctx.options["subcommand_group"].options["subcommand"].options``.

One listener for all commands
-----------------------------

If an option has no function of its own, the bot receives the event ``on_autocomplete`` instead.
This is useful if many commands have the same option.

.. code-block:: python

   LANGUAGES = ["English", "French", "German", "Japanese", "Korean", "Spanish"]


   @interaction.command(description="Translate a text")
   @interaction.option(name="text", description="Text to translate")
   @interaction.option(name="language", description="Language", autocomplete=True)
   async def translate(ctx: interaction.ApplicationContext, text: str, language: str):
       await ctx.send(f"In {language}: {text}")


   @client.listener()
   async def on_autocomplete(ctx: interaction.AutocompleteContext):
       if ctx.option_focused != ["language"]:
           return
       typed = ctx.options["language"].lower()
       found = [x for x in LANGUAGES if typed in x.lower()]
       await ctx.autocomplete([interaction.CommandOptionChoice(x, x) for x in found])


   client.add_interaction_command(translate)

* A listener has to call ``ctx.autocomplete()``. What it returns is ignored.
* Only one function can answer. If the option has its own function, the event does not happen.
* ``ctx.name`` is the name of the command. For a subcommand, it is the command that it belongs to, and the input is one level deeper as above.

Errors
------

If the function of an option raises an exception, the event ``on_autocomplete_error`` follows.
You can not send the user a message there. Discord shows them that the options could not be loaded.

.. code-block:: python

   @client.listener()
   async def on_autocomplete_error(ctx: interaction.AutocompleteContext, error: Exception):
       print(f"No suggestions for {ctx.option_focused} of /{ctx.name}: {error!r}")

Without this listener, the error is logged.
An exception in a listener for ``on_autocomplete`` is always logged and does not cause this event. See :doc:`guide_events`.

Limits
------

* **25 suggestions.** With more, there is a :exc:`CommandLimitError` and the user sees none.
* **100 characters** for a name, and for a value if it is a text. A name can not be empty. Discord refuses the answer otherwise.
* **3 seconds** to answer. ``ctx.defer()`` does not help here, because only suggestions are an answer. Load slow data when the bot starts, and only search in it while the user types.
* No answer at all is an error for the user. If nothing fits, return ``[]``. A function without ``return`` answers nothing, unless it calls ``ctx.autocomplete()``.
* :meth:`Client.can_run` is not asked for suggestions. Do not suggest anything that only some users may see.

See also
--------

* :meth:`Command.autocomplete`: the decorator with all rules
* :class:`AutocompleteContext`: all attributes of the context
* :doc:`guide_options`: types, choices and limits of options
