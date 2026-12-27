Options
=======

.. currentmodule:: discord.ext.interaction

This guide shows which values a command can ask for, how to limit them, and how to describe them to the user.

Required and optional options
-----------------------------

An option is optional if its parameter has a default value or the type hint ``Optional``. Otherwise it is required.

.. code-block:: python

   from typing import Optional


   @interaction.command(description="Look for players")
   async def party(
       ctx: interaction.ApplicationContext,
       game: str,
       note: Optional[str],
       players: int = 4,
   ):
       text = f"{ctx.author.display_name} plays {game} and needs {players} players."
       if note is not None:
           text += f" Note: {note}"
       await ctx.send(text)


   client.add_interaction_command(party)

If Alex only fills in ``game``, the bot answers "Alex plays Chess and needs 4 players."

* An option that is left out has its default value, here ``4``. With ``Optional`` and no default value, it is ``None``.
* Discord does not show the default value. Write it in the description if the user should know it.
* Discord wants the required options first. The package puts them in this order when it registers the command, so the order of your parameters does not matter.

Types
-----

The type hint decides what the user can enter.

.. list-table::
   :header-rows: 1
   :widths: 40 26 34

   * - Type hint
     - What the user enters
     - What the function receives
   * - ``str``
     - A text
     - The text
   * - ``int``
     - A whole number
     - The number
   * - ``float``
     - A number, also with decimals
     - A ``float``, so ``3.0`` for 3
   * - ``bool``
     - True or False
     - ``True`` or ``False``
   * - ``discord.Member`` or ``discord.User``
     - A user
     - A :class:`discord.Member` or :class:`discord.User`, see below
   * - ``discord.Role``
     - A role
     - A :class:`discord.Role`
   * - ``interaction.Mentionable``
     - A user or a role
     - One of the three above
   * - ``discord.TextChannel`` and others
     - A channel or thread
     - The channel, see below
   * - ``discord.Attachment``
     - A file
     - A :class:`discord.Attachment`

* ``int`` and ``float`` end at ``2**53``, a number with 16 digits. The IDs of Discord are longer, so take them as ``str`` and use ``int()`` in the function.
* There is no type for dates, emojis or messages. Take a ``str`` and check it in the function. For messages, there are also :doc:`message commands <guide_commands>`.

Members and roles
-----------------

With the type hint ``discord.Member``, the function can still receive a :class:`discord.User`.
This happens if the user is not in the server, or if the command is used in a DM or in a server without the bot.
A ``User`` has no roles, no nickname and no ``joined_at``, so check it before you use them.

.. code-block:: python

   @interaction.command(description="Show when a member joined")
   async def since(ctx: interaction.ApplicationContext, member: discord.Member):
       if not isinstance(member, discord.Member):
           await ctx.send(f"{member.name} is not in this server.", hidden=True)
           return
       date = discord.utils.format_dt(member.joined_at, "D")
       await ctx.send(f"{member.display_name} joined on {date}.")


   client.add_interaction_command(since)

With :class:`interaction.Mentionable <Mentionable>`, the user chooses from users and roles together.
``isinstance(target, discord.Role)`` tells you which one it is.

Channels
--------

The class of the channel decides which channels Discord offers.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Type hint
     - Channels in the list
   * - ``discord.TextChannel``
     - Text and announcement channels
   * - ``discord.VoiceChannel``
     - Voice channels
   * - ``discord.StageChannel``
     - Stage channels
   * - ``discord.ForumChannel``
     - Forum and media channels
   * - ``discord.CategoryChannel``
     - Categories
   * - ``discord.Thread``
     - Public and private threads, also those of announcement channels
   * - ``discord.abc.GuildChannel``
     - All of them
   * - ``Union[discord.TextChannel, discord.Thread]``
     - Those of both types

.. code-block:: python

   from typing import Union


   @interaction.command(description="Send a text to a channel")
   @interaction.permission.has_permission(manage_messages=True)
   async def say(
       ctx: interaction.ApplicationContext,
       channel: Union[discord.TextChannel, discord.Thread],
       text: str,
   ):
       if not isinstance(channel, (discord.TextChannel, discord.Thread)):
           channel = await channel.fetch()  # The bot does not know this channel yet.
       await channel.send(text)
       await ctx.send(f"Sent to {channel.mention}.", hidden=True)


   client.add_interaction_command(say)

* A channel that the bot does not know, such as an archived thread, is an :class:`~discord.app_commands.AppCommandChannel` or :class:`~discord.app_commands.AppCommandThread`. It has a ``name`` and a ``mention``, but no ``send()``. ``fetch()`` returns the real channel if the bot may see it.
* If a class allows too much, use ``channel_types`` of :func:`@interaction.option <option>`. ``channel_types=[discord.ChannelType.news]`` only allows announcement channels. It replaces what the type hint says.

Files
-----

.. code-block:: python

   @interaction.command(description="Send a picture to the photo contest")
   @interaction.option(name="photo", description="Your photo", file_types=["image"])
   async def contest(ctx: interaction.ApplicationContext, photo: discord.Attachment):
       await ctx.defer()
       await ctx.send(f"By {ctx.author.mention}", file=await photo.to_file())


   client.add_interaction_command(contest)

The user can only choose a picture, and the bot posts it in the channel.

* ``file_types`` has up to 10 items: ``"image"``, ``"video"``, ``"audio"`` or an extension such as ``".pdf"``. Without it, every file is allowed.
* Discord only looks at the name of the file. The content can be something else, so check it if your code opens the file.
* The link ``photo.url`` expires. To keep the file, send it in a message as above, or save it with ``await photo.save("photo.png")``.

Choices
-------

With choices, the user picks a value from a list and can not enter anything else.

.. code-block:: python

   from typing import Literal


   @interaction.command(description="Get a reminder before the next event")
   @interaction.option(
       name="time",
       description="How long before the event",
       choices=[
           interaction.CommandOptionChoice("15 minutes", 15),
           interaction.CommandOptionChoice("One hour", 60),
           interaction.CommandOptionChoice("One day", 1440),
       ],
   )
   async def remind(
       ctx: interaction.ApplicationContext,
       time: int,
       place: Literal["DM", "Channel"] = "DM",
   ):
       await ctx.send(f"Place: {place}, minutes before the event: {time}", hidden=True)


   client.add_interaction_command(remind)

If the user picks "One hour", ``time`` is ``60``.

* Use :class:`CommandOptionChoice` if the list shows something else than the value, or if the names are :doc:`translated <guide_localization>`.
* Use ``Literal`` if both are the same. Its values are all ``str``, all ``int`` or all ``float``.
* The values have to fit the type hint. ``time`` is an ``int``, so they are numbers.
* An option has up to 25 choices. For more, or for a list that changes, let the bot suggest values while the user types. See :doc:`guide_autocomplete`.

Ranges and lengths
------------------

.. code-block:: python

   @interaction.command(description="Rate the last event")
   @interaction.option(name="stars", description="1 to 5", min_value=1, max_value=5)
   @interaction.option(
       name="comment", description="What did you like?", min_length=10, max_length=300
   )
   async def rate(ctx: interaction.ApplicationContext, stars: int, comment: str):
       await ctx.send("⭐" * stars + f" {comment}")


   client.add_interaction_command(rate)

Discord does not send the command until both values fit.

``min_value`` and ``max_value`` are for ``int`` and ``float``, ``min_length`` and ``max_length`` for ``str``.
You can use one without the other.

Three ways to describe an option
--------------------------------

Without a description, Discord shows "No description." The description and all other settings can be in three places.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Place
     - When to use it
   * - :func:`@interaction.option(...) <option>`
     - Normally, as in the examples above
   * - ``Annotated[str, interaction.CommandOption(...)]``
     - If several parameters or commands need the same option, or if its name differs from the parameter
   * - ``@interaction.command(options=[...])``
     - If you already have a list of :class:`CommandOption` objects

All three know the same settings. This is an option in ``Annotated`` that is used twice.

.. code-block:: python

   from typing import Annotated

   Player = Annotated[
       str, interaction.CommandOption(description="Name in the game", max_length=16)
   ]


   @interaction.command(description="Compare two players")
   async def compare(
       ctx: interaction.ApplicationContext, player: Player, opponent: Player
   ):
       await ctx.send(f"{player} against {opponent}: 3 to 1")


   client.add_interaction_command(compare)

Both options have the same description and length. Their names are those of the parameters.

Names that differ from the parameter
------------------------------------

The user can see a name that Python does not allow for a parameter, such as ``from``.

.. code-block:: python

   @interaction.command(description="Move everyone to another voice channel")
   @interaction.permission.has_permission(move_members=True)
   @interaction.option(name="from", description="Where the members are")
   @interaction.option(name="to", description="Where they go")
   @interaction.option(name="reason", description="Reason for the audit log")
   async def move(
       ctx: interaction.ApplicationContext,
       source: discord.VoiceChannel,
       target: discord.VoiceChannel,
       reason: str = None,
   ):
       for member in source.members:
           await member.move_to(target, reason=reason)
       await ctx.send(f"Everyone from {source.name} is in {target.name} now.")


   client.add_interaction_command(move)

1. An option with the name of a parameter belongs to this parameter. Here it is ``reason``.
2. The other options belong to the parameters that are left, in the order in which they are written. So ``from`` is ``source``, and ``to`` is ``target``.

.. warning::

   Because of the second rule, a misspelled ``name`` is not an error. The option has the wrong name then, or belongs to the wrong parameter.
   An option in ``Annotated`` always belongs to its parameter: ``source: Annotated[discord.VoiceChannel, interaction.CommandOption(name="from")]``.

Limits and errors
-----------------

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - What
     - Limit
   * - Options of a command or subcommand
     - 25
   * - Name of an option
     - 1 to 32 characters, with the same rules as the name of a :doc:`slash command <guide_commands>`
   * - Description of an option
     - 1 to 100 characters
   * - Choices of an option
     - 25, with names of 1 to 100 characters and texts of up to 100 characters as values
   * - ``min_length`` and ``max_length``
     - Up to 6000

A mistake is reported in one of three steps.

* ``@interaction.option()`` raises a ``TypeError`` for ``choices`` together with ``autocomplete``, and a ``ValueError`` for a length over 6000 or an unknown file type.
* ``client.add_interaction_command()`` raises a ``TypeError`` if a setting does not fit the type, such as ``min_value`` for a ``str``. It also does so for more options than parameters, and for two options with the same name.
* The rest is found when the command is registered: a ``TypeError`` for a type hint that is missing or not supported, a :exc:`CommandLimitError` for the limits above. The bot keeps running without this command, and the terminal shows ``Failed to create command`` and the reason.

See also
--------

* :doc:`api_commands`: all arguments of ``option`` and ``CommandOption``
* :doc:`guide_autocomplete`: suggest values while the user types
* :doc:`tutorial_options`: common mistakes with their messages
