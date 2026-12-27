Options
=======

.. currentmodule:: discord.ext.interaction

Describes the types of command options and how to configure their constraints and descriptions.

Required and optional options
-----------------------------

An option is optional if the parameter has a default value or the type hint ``Optional``. Otherwise it is required.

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

If the user enters only ``game``, the bot responds with "Alex plays Chess and needs 4 players."

* An omitted option has the default value of the parameter. With ``Optional`` and without a default value, it is ``None``.
* Discord does not display the default value. Include it in the description of the option if necessary.
* Discord requires that required options come first. The package sorts the options when the command is registered, so the parameters can be defined in any order.

Types
-----

The type of an option is determined by the type hint.

.. list-table::
   :header-rows: 1
   :widths: 40 26 34

   * - Type hint
     - Input
     - Value passed to the function
   * - ``str``
     - Text
     - ``str``
   * - ``int``
     - Integer
     - ``int``
   * - ``float``
     - Number, including decimals
     - ``float``. ``3.0`` for the input 3
   * - ``bool``
     - True or False
     - ``bool``
   * - ``discord.Member`` or ``discord.User``
     - User
     - :class:`discord.Member` or :class:`discord.User`. See :ref:`options-users`.
   * - ``discord.Role``
     - Role
     - :class:`discord.Role`
   * - ``interaction.Mentionable``
     - User or role
     - :class:`discord.Member`, :class:`discord.User` or :class:`discord.Role`
   * - ``discord.TextChannel`` and other channel types
     - Channel or thread
     - The channel object. See :ref:`options-channels`.
   * - ``discord.Attachment``
     - File
     - :class:`discord.Attachment`

* ``int`` and ``float`` support values up to ``2**53`` (16 digits). Discord IDs exceed this limit, so receive them as ``str`` and convert them with ``int()``.
* Dates, emojis and messages have no option type. Receive them as ``str`` and validate them in the function. For messages, :doc:`message commands <guide_commands>` can also be used.

.. _options-users:

Users and roles
---------------

Even with the type hint ``discord.Member``, a :class:`discord.User` is passed if the user is not in the server, or if the command is used in a DM or in a server without the bot.
A ``User`` has no roles, nickname or ``joined_at``, so check the type before using these attributes.

.. code-block:: python

   @interaction.command(description="Show when a member joined")
   async def since(ctx: interaction.ApplicationContext, member: discord.Member):
       if not isinstance(member, discord.Member):
           await ctx.send(f"{member.name} is not in this server.", hidden=True)
           return
       date = discord.utils.format_dt(member.joined_at, "D")
       await ctx.send(f"{member.display_name} joined on {date}.")


   client.add_interaction_command(since)

With :class:`interaction.Mentionable <Mentionable>`, users and roles can both be selected.
Use ``isinstance(target, discord.Role)`` to determine the type of the selected object.

.. _options-channels:

Channels
--------

The class of the channel determines which channels can be selected.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Type hint
     - Selectable channels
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
     - Public and private threads, including threads of announcement channels
   * - ``discord.abc.GuildChannel``
     - All channels
   * - ``Union[discord.TextChannel, discord.Thread]``
     - Channels of both types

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

* Channels that are not in the cache of the bot, such as archived threads, are passed as :class:`~discord.app_commands.AppCommandChannel` or :class:`~discord.app_commands.AppCommandThread`. These objects have ``name`` and ``mention``, but no ``send()``. If the bot has access to the channel, ``fetch()`` returns the full channel object.
* To restrict the channels further, specify ``channel_types`` in :func:`@interaction.option <option>`. For example, ``channel_types=[discord.ChannelType.news]`` allows only announcement channels. This setting takes precedence over the type hint.

Files
-----

.. code-block:: python

   @interaction.command(description="Send a picture to the photo contest")
   @interaction.option(name="photo", description="Your photo", file_types=["image"])
   async def contest(ctx: interaction.ApplicationContext, photo: discord.Attachment):
       await ctx.defer()
       await ctx.send(f"By {ctx.author.mention}", file=await photo.to_file())


   client.add_interaction_command(contest)

The example allows only images and posts the selected image in the channel.

* ``file_types`` takes up to 10 items: ``"image"``, ``"video"``, ``"audio"`` or an extension such as ``".pdf"``. If omitted, all files are allowed.
* Discord checks only the name of the file. If the code opens the file, validate its content separately.
* ``photo.url`` expires after some time. To keep the file, send it in a message as in the example, or save it with ``await photo.save("photo.png")``.

Setting choices
---------------

Choices restrict the values of an option to a list.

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

If the user selects "One hour", ``time`` is ``60``.

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Method
     - Purpose
   * - :class:`CommandOptionChoice`
     - The displayed name differs from the value, or the name is :doc:`localized <guide_localization>`
   * - ``Literal``
     - The displayed name is identical to the value. All values must have the same type: ``str``, ``int`` or ``float``

* The type of the values must match the type hint. ``time`` is an ``int``, so the values are integers.
* An option can have up to 25 choices. For more values or for dynamic values, use :doc:`autocomplete <guide_autocomplete>`.

Setting ranges and lengths
--------------------------

.. code-block:: python

   @interaction.command(description="Rate the last event")
   @interaction.option(name="stars", description="1 to 5", min_value=1, max_value=5)
   @interaction.option(
       name="comment", description="What did you like?", min_length=10, max_length=300
   )
   async def rate(ctx: interaction.ApplicationContext, stars: int, comment: str):
       await ctx.send("⭐" * stars + f" {comment}")


   client.add_interaction_command(rate)

.. list-table::
   :header-rows: 1
   :widths: 40 25 35

   * - Argument
     - Type
     - Constraint
   * - ``min_value``, ``max_value``
     - ``int``, ``float``
     - Value of the number
   * - ``min_length``, ``max_length``
     - ``str``
     - Number of characters

Discord does not send the command until all values meet the constraints. The minimum and the maximum can be specified separately.

Defining the option
-------------------

The description and the other settings of an option can be specified in three ways. All of them support the same settings.
If the description is omitted, Discord displays "No description."

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Method
     - Purpose
   * - :func:`@interaction.option(...) <option>`
     - General use, as in the examples above
   * - ``Annotated[str, interaction.CommandOption(...)]``
     - An option is shared by multiple parameters or commands, or its name differs from the parameter
   * - ``@interaction.command(options=[...])``
     - A list of :class:`CommandOption` objects already exists

The following example uses an option defined with ``Annotated`` for two parameters.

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

Both options have the same description and length. The names are taken from the parameters.

Using a different option name
-----------------------------

The name of an option can be a word that cannot be used as a parameter in Python, such as ``from``.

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

Options are assigned to the parameters in the following order.

1. Options whose name matches a parameter are assigned to this parameter (``reason``).
2. The remaining options are assigned to the remaining parameters in the order of definition (``from`` to ``source``, ``to`` to ``target``).

.. warning::

   Because of the second rule, a typo in ``name`` does not raise an error, and the option is registered with the wrong name or assigned to the wrong parameter.
   An option in ``Annotated`` is always assigned to its own parameter: ``source: Annotated[discord.VoiceChannel, interaction.CommandOption(name="from")]``.

Limits
------

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Item
     - Limit
   * - Options per command or subcommand
     - 25
   * - Name of an option
     - 1 to 32 characters. Same characters as the name of a :doc:`slash command <guide_commands>`
   * - Description of an option
     - 1 to 100 characters
   * - Choices per option
     - Up to 25. Names of 1 to 100 characters, string values of up to 100 characters
   * - ``min_length`` and ``max_length``
     - Up to 6000

Errors
------

Invalid settings are detected at one of the following stages.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Stage
     - Error
   * - ``@interaction.option()``
     - ``TypeError`` if ``choices`` and ``autocomplete`` are used together. ``ValueError`` if a length exceeds 6000 or a file type is unknown.
   * - ``client.add_interaction_command()``
     - ``TypeError`` if a setting does not match the type (such as ``min_value`` for ``str``), if there are more options than parameters, or if two options have the same name.
   * - Synchronization
     - ``TypeError`` if a type hint is missing or not supported. :exc:`CommandLimitError` if a limit is exceeded. ``Failed to create command`` and the cause are logged, and the bot runs without the command.

See also
--------

* :doc:`api_commands` - Arguments of ``option`` and ``CommandOption``
* :doc:`guide_autocomplete` - Suggesting values during the input
* :doc:`tutorial_options` - Common errors and their messages
