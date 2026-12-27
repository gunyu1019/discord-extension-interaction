Localization
============

.. currentmodule:: discord.ext.interaction

Displays commands in the language that the user has set in Discord, and responds in the same language.
The examples translate English commands into Korean and Japanese.

Scope of localization
---------------------

* **Commands** - The names and descriptions of commands, subcommands, groups and options, and the names of choices. Discord displays the translation for the language of the user.
* **Responses** - Messages, components and modals. The bot responds with a function for each language, or selects the text by ``ctx.locale``.

All translations must be specified in the code. Discord does not translate texts automatically.
The original command can be written in any language, and is displayed to users whose language has no translation.

Localizing a command
--------------------

.. code-block:: python

   @interaction.command(description="Show when the next game night is")
   async def schedule(ctx: interaction.ApplicationContext):
       await ctx.send("The next game night is on Friday.")


   @schedule.localization(
       discord.Locale.korean, name="일정", description="다음 게임 모임 날짜를 보여 줍니다"
   )
   async def schedule_korean(ctx: interaction.ApplicationContext):
       await ctx.send("다음 게임 모임은 금요일입니다.")


   @schedule.localization(
       discord.Locale.japanese, name="予定", description="次のゲーム会の日を表示します"
   )
   async def schedule_japanese(ctx: interaction.ApplicationContext):
       pass  # Empty, so schedule() runs.


   client.add_interaction_command(schedule)

.. list-table::
   :header-rows: 1
   :widths: 22 18 26 34

   * - Language
     - Displayed name
     - Called function
     - Response
   * - Korean
     - ``/일정``
     - ``schedule_korean``
     - "다음 게임 모임은 금요일입니다."
   * - Japanese
     - ``/予定``
     - ``schedule``
     - "The next game night is on Friday."
   * - Other languages
     - ``/schedule``
     - ``schedule``
     - "The next game night is on Friday."

.. photo:: localization-list

   The same command in Korean and in English

* The first argument of :meth:`@schedule.localization() <Command.localization>` is a :class:`discord.Locale` or its value, such as ``"ko"`` and ``"ja"``.
* If ``name`` is omitted, the name of the function is used as the translated name. Python supports letters of all languages in function names, so ``name`` is not required for ``async def 일정(ctx)``.
* If ``description`` is omitted, the original description is displayed.
* Only the original command (``schedule``) is registered. The translations are registered with it.
* The options, permissions and ``scope`` of the original command are applied.
* ``ctx.name`` is always the original name (``"schedule"``), regardless of the language.

Localizing only the name and description
----------------------------------------

If the body of a localized function is empty, the original function is called, as in the Japanese translation above.

* A body is considered empty if it contains only ``pass``, ``...``, ``return``, ``return None`` or a docstring.
* If the body contains any other code, the localized function is called and must respond.
* A function that is wrapped by another decorator is not considered empty. Specify ``call_original=True`` in ``localization()`` to call the original function regardless of the body. This is also required for code compiled with Cython or Nuitka.

Translations can also be specified with dictionaries instead of functions, for example if they are loaded from a file.

.. code-block:: python

   @interaction.command(
       description="Show how fast the bot answers",
       name_localizations={"ko": "응답속도", "ja": "応答速度"},
       description_localizations={"ko": "봇의 응답 속도를 보여 줍니다"},
   )
   async def speed(ctx: interaction.ApplicationContext):
       await ctx.send(f"{client.latency * 1000:.0f} ms")


   client.add_interaction_command(speed)

Texts without a translation are displayed in the original language, such as the Japanese description in the example.
Both methods can be used for the same command, but not for the same language.

Localizing the response
-----------------------

``ctx.locale`` is the language of the user. Use it to respond in multiple languages with one function.

.. code-block:: python

   RULES = {
       discord.Locale.korean: "서로 존중해 주세요.",
       discord.Locale.japanese: "お互いを尊重しましょう。",
   }


   @interaction.command(description="Show the most important rule")
   async def rule(ctx: interaction.ApplicationContext):
       text = RULES.get(ctx.locale, "Be kind to each other.")
       await ctx.send(text, hidden=True)


   client.add_interaction_command(rule)

* ``ctx.guild_locale`` is the language of the server. It is suitable for messages that are visible to everyone in the channel.
* The language of a server can only be set in Community servers. In other servers ``ctx.guild_locale`` is American English, and in DMs it is ``None``.
* Both are :class:`discord.Locale` objects, so ``ctx.locale == "ko"`` is always ``False``. Compare with ``discord.Locale.korean`` or use ``ctx.locale.value``.
* The attributes are also available for :doc:`components <guide_components>`, :doc:`modals <guide_modals>` and :doc:`autocomplete <guide_autocomplete>`. ``ctx.locale`` is then the language of the user who triggered the interaction.

Parameters of a localized function
----------------------------------

A localized function receives the options with the parameter names of the original function.

.. code-block:: python

   @interaction.command(description="Cheer someone on")
   async def cheer(ctx: interaction.ApplicationContext, name: str = "everyone"):
       await ctx.send(f"Go, {name}!")


   @cheer.localization("ko", name="응원", description="누군가를 응원합니다")
   async def cheer_korean(ctx: interaction.ApplicationContext, name: str = "여러분"):
       await ctx.send(f"{name}, 힘내세요!")


   client.add_interaction_command(cheer)

* Parameters that are not used can be omitted.
* A default value in the localized function takes precedence, such as "여러분" in the example. Otherwise the default value of the original function is used.
* Types, constraints and choices are always taken from the original function. ``@interaction.option`` has no effect on a localized function.

Localizing options and choices
------------------------------

Specify the translations in :func:`@interaction.option <option>` and :class:`CommandOptionChoice`.

.. code-block:: python

   @interaction.command(description="Order a drink")
   @interaction.option(
       name="size",
       description="Size of the cup",
       name_localizations={"ko": "크기", "ja": "サイズ"},
       description_localizations={"ko": "컵의 크기", "ja": "カップの大きさ"},
       choices=[
           interaction.CommandOptionChoice(
               "Small", "small", name_localizations={"ko": "작은 컵", "ja": "小"}
           ),
           interaction.CommandOptionChoice(
               "Large", "large", name_localizations={"ko": "큰 컵", "ja": "大"}
           ),
       ],
   )
   async def drink(ctx: interaction.ApplicationContext, size: str):
       await ctx.send("☕" if size == "small" else "☕☕")


   client.add_interaction_command(drink)

"작은 컵" and "큰 컵" are displayed to Korean users. The values are not translated, so ``size`` is ``"small"`` or ``"large"`` in every language.

Localizing subcommands and groups
---------------------------------

Translations are specified separately for the command, the group and the subcommand.

.. code-block:: python

   @interaction.command(
       description="Songs of this server", name_localizations={"ko": "노래", "ja": "曲"}
   )
   async def song(ctx: interaction.ApplicationContext):
       pass


   @song.subcommand_group(
       description="The song of the week", name_localizations={"ko": "투표", "ja": "投票"}
   )
   async def vote(ctx: interaction.ApplicationContext):
       pass


   @vote.subcommand(description="Start the vote")
   async def start(ctx: interaction.ApplicationContext):
       await ctx.send("Which song is the best?")


   @start.localization("ko", name="시작", description="투표를 시작합니다")
   async def start_korean(ctx: interaction.ApplicationContext):
       await ctx.send("어떤 노래가 가장 좋나요?")


   client.add_interaction_command(song)

``/노래 투표 시작`` is displayed to Korean users. ``start`` has no Japanese translation, so ``/曲 投票 start`` is displayed to Japanese users.

``song`` and ``vote`` are not called, so specifying the translations with dictionaries is recommended. If ``localization()`` is used for them, the localized function is not called either.

Localizing user and message commands
------------------------------------

These commands have no description, so only the name is translated. The name can contain spaces and uppercase letters.

.. code-block:: python

   @interaction.user(name="Give a star")
   async def give_star(ctx: interaction.UserCommandContext):
       await ctx.send(f"A star for {ctx.target.mention}!")


   @give_star.localization("ko", name="별 주기")
   async def give_star_korean(ctx: interaction.UserCommandContext):
       await ctx.send(f"{ctx.target.mention}님에게 별을 드립니다!")


   client.add_interaction_command(give_star)

English and Spanish
-------------------

If only one variant of English or Spanish is translated, Discord may display it for the other variant instead of the original.

* ``en-US`` (American English) and ``en-GB`` (British English) substitute each other.
* ``es-ES`` (Spain) substitutes ``es-419`` (Latin America), but not the reverse.

The client selects the function by the same rule, so the displayed name and the language of the response match.

If an American English command has only a British translation, the British name is also displayed to American users.
To prevent this, specify the original name as well: ``name_localizations={"en-GB": "colour", "en-US": "color"}``.

Errors
------

.. list-table::
   :header-rows: 1
   :widths: 54 46

   * - Cause
     - Error
   * - The same language is translated twice, including ``name_localizations``
     - ``ValueError``
   * - The language is not supported by Discord, such as ``"kr"`` or ``"en"``
     - ``ValueError``
   * - The name of a slash command or option contains spaces or uppercase letters, or a text exceeds the :doc:`limit <guide_commands>`
     - ``ValueError``
   * - The localized function has a parameter that the original function does not have
     - ``TypeError`` in ``add_interaction_command()``
   * - ``@interaction.permission`` is used on a localized function
     - ``TypeError``
   * - The translated name of an option is already used by another option of the command
     - :exc:`CommandLimitError` during the synchronization. The command is not registered.

Checking the result
-------------------

1. Restart the bot to :doc:`synchronize <guide_synchronization>` the translations.
2. Change the language in the user settings of Discord and type ``/``.
3. If the previous names are still displayed, reload Discord with :kbd:`Ctrl+R`.

Check both a language with a translation and a language without one.

See also
--------

* :meth:`Command.localization` - Arguments of the decorator
* :doc:`guide_options` - Options and choices
* :doc:`guide_commands` - Subcommands, groups, user commands and message commands
