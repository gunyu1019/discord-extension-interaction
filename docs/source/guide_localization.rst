Localization
============

.. currentmodule:: discord.ext.interaction

This guide shows how users see your commands in the language that they have set in Discord, and how your bot answers in it.
The examples translate English commands into Korean and Japanese.

What can be translated
----------------------

* **Discord** shows translated names and descriptions of commands, subcommands, groups and options, and translated names of choices.
* **Your bot** answers in the right language, with a function for each language or with ``ctx.locale``. Buttons, menus and modals are part of the answer.

Discord does not translate anything on its own. It only picks from the translations that you have written.
The original can be in any language. Everyone whose language has no translation sees it.

Translating a command
---------------------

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

   * - Language of the user
     - Shown name
     - Function that runs
     - Answer
   * - Korean
     - ``/일정``
     - ``schedule_korean``
     - "다음 게임 모임은 금요일입니다."
   * - Japanese
     - ``/予定``
     - ``schedule``
     - "The next game night is on Friday."
   * - Any other
     - ``/schedule``
     - ``schedule``
     - "The next game night is on Friday."

.. photo:: localization-list

   The same command in a Korean and in an English client

* The first argument of :meth:`@schedule.localization() <Command.localization>` is a :class:`discord.Locale` or its value, such as ``"ko"`` and ``"ja"``.
* Without ``name``, the translated name is that of the function. Python allows letters of all languages there, so ``async def 일정(ctx)`` needs no ``name``. Without ``name`` in the example above, Korean users would see ``/schedule_korean``.
* Without ``description``, users see the original description.
* Only ``schedule`` is added to the client. Its translations come along.
* Options, permissions and ``scope`` are those of the original command.
* Discord always sends the original name to the bot, so ``ctx.name`` is ``"schedule"`` in every language.

Translating only the name and description
-----------------------------------------

If the body of a translated function is empty, the original function runs, as for Japanese above.

* Empty means ``pass``, ``...``, ``return``, ``return None`` or only a docstring.
* With any other line in it, the translated function runs and has to answer itself.
* A function inside a decorator of your own is never empty. Add ``call_original=True`` to ``localization()``, and the original runs whatever the body is. Code that is compiled with Cython or Nuitka needs this as well.

Dictionaries do the same without a function. They are practical if the translations come from a file.

.. code-block:: python

   @interaction.command(
       description="Show how fast the bot answers",
       name_localizations={"ko": "응답속도", "ja": "応答速度"},
       description_localizations={"ko": "봇의 응답 속도를 보여 줍니다"},
   )
   async def speed(ctx: interaction.ApplicationContext):
       await ctx.send(f"{client.latency * 1000:.0f} ms")


   client.add_interaction_command(speed)

Not every text needs a translation. Japanese users see the original description here.
You can use both ways for one command, but not for the same language.

Translating only the answer
---------------------------

``ctx.locale`` is the language of the user. With it, one function can answer in many languages.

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

* ``ctx.guild_locale`` is the language of the server. It fits messages that everyone in the channel reads.
* Only a Community server can choose its language. In all others, ``ctx.guild_locale`` is American English, and in direct messages it is ``None``.
* Both are :class:`discord.Locale` objects. ``ctx.locale == "ko"`` is always ``False``. Compare with ``discord.Locale.korean``, or use ``ctx.locale.value``.
* The functions for :doc:`buttons and menus <guide_components>`, :doc:`modals <guide_modals>` and :doc:`autocomplete <guide_autocomplete>` have the same attributes. There, ``ctx.locale`` is the language of whoever pressed, submitted or types.

Parameters of a translated function
-----------------------------------

A translated function gets the options under the names that they have in the original function.

.. code-block:: python

   @interaction.command(description="Cheer someone on")
   async def cheer(ctx: interaction.ApplicationContext, name: str = "everyone"):
       await ctx.send(f"Go, {name}!")


   @cheer.localization("ko", name="응원", description="누군가를 응원합니다")
   async def cheer_korean(ctx: interaction.ApplicationContext, name: str = "여러분"):
       await ctx.send(f"{name}, 힘내세요!")


   client.add_interaction_command(cheer)

* Parameters that the translated function does not need can be left out.
* If it has a default value of its own, that one is used, as "여러분" here. Otherwise it is the one of the original function.
* Types, limits and choices always come from the original. ``@interaction.option`` on a translated function has no effect.

Options and choices
-------------------

:func:`@interaction.option <option>` and :class:`CommandOptionChoice` have arguments for the translations. Without them, the options keep their original names.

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

Korean users choose between "작은 컵" and "큰 컵". The value is the same in every language, so ``size`` is ``"small"`` or ``"large"`` for everyone.

Subcommands and groups
----------------------

Every level has its own translations.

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

Korean users see ``/노래 투표 시작``. Japanese users see ``/曲 投票 start``, because ``start`` has no Japanese name.

``song`` and ``vote`` never run, so dictionaries are enough for them. They have ``localization()`` too, but the function below it is not called.

User and message commands
-------------------------

They have no description, so only the name is translated. It may have spaces and capital letters.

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

These languages have two variants. If one has no translation, Discord may show the other one instead of the original.

* ``en-US`` (American English) and ``en-GB`` (British English) stand in for each other.
* ``es-ES`` (Spanish from Spain) stands in for ``es-419`` (Latin American Spanish), but not the other way round.

The client picks the function in the same way, so the name and the answer fit together.

If an American command has only a British translation, Americans see the British name as well.
Add the original name to avoid that: ``name_localizations={"en-GB": "colour", "en-US": "color"}``.

Mistakes that raise an error
----------------------------

.. list-table::
   :header-rows: 1
   :widths: 54 46

   * - Mistake
     - Error
   * - Two translations for one language, also if one is in ``name_localizations``
     - ``ValueError``
   * - A language that Discord does not have, such as ``"kr"`` or ``"en"``
     - ``ValueError``
   * - A slash command or option name with spaces or capital letters, or a text that is too long. The limits are those of :doc:`the original <guide_commands>`.
     - ``ValueError``
   * - A parameter that the original function does not have
     - ``TypeError`` in ``add_interaction_command()``
   * - ``@interaction.permission`` on a translated function
     - ``TypeError``
   * - A translated option name that another option of the command has already
     - :exc:`CommandLimitError` when the commands are synchronized. The command is skipped.

Checking the result
-------------------

1. Restart the bot, so that the translations are :doc:`synchronized <guide_synchronization>`.
2. Choose another language in the user settings of Discord and type ``/``.
3. If the old names are still there, reload Discord with :kbd:`Ctrl+R`.
4. Use the command in a language with a translation, and in one without.

See also
--------

* :meth:`Command.localization`: all arguments of the decorator
* :doc:`guide_options`: everything else about options and choices
* :doc:`guide_commands`: subcommands, groups, user and message commands
