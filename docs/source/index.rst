Introduction
============

discord-extension-interaction adds slash commands, buttons, select menus and modals to a Discord bot written in Python.
It is built on `discord.py <https://github.com/Rapptz/discord.py>`__, and everything discord.py offers stays available.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Feature
     - What you can do
   * - Commands
     - Slash commands with options, subcommands and autocomplete, and commands in the context menu of users and messages
   * - Components
     - Buttons, select menus and the layouts of Components V2
   * - Modals
     - Windows that ask for text, choices or files
   * - Synchronization
     - Registering the commands of your code at Discord, and changing or deleting them when the code changes

.. note::

   The package replaces the command frameworks of discord.py.
   It can not be used together with ``discord.ext.commands`` or ``discord.app_commands.CommandTree``.

Installation
------------

**Python 3.10 or higher is required.** discord.py is installed along with the package.

.. code-block:: bash

   # Linux/macOS
   python3 -m pip install -U discord-extension-interaction

   # Windows
   py -3 -m pip install -U discord-extension-interaction

Quick example
-------------

This bot answers ``/ping`` with "Pong!".
It reads its token from the environment variable ``DISCORD_TOKEN``.

.. code-block:: python

   import os

   import discord
   from discord.ext import interaction

   intents = discord.Intents.default()
   client = interaction.Client(global_sync_command=True, intents=intents)


   @interaction.command(description="Check whether the bot is running")
   async def ping(ctx: interaction.ApplicationContext):
       await ctx.send("Pong!")


   client.add_interaction_command(ping)
   client.run(os.environ["DISCORD_TOKEN"])

.. warning::

   With ``global_sync_command=True``, global commands that are registered at Discord but missing in your code are **deleted**.
   Use a new application to try the examples, not the one of a bot that is already in use.

There are more programs like this one in the `examples <https://github.com/gunyu1019/discord-extension-interaction/tree/main/examples>`__ on GitHub.

Where to start
--------------

* **This is your first Discord bot**: begin with :doc:`tutorial_setup`. The tutorial builds one bot, chapter by chapter. All it asks for is Python up to decorators.
* **You have finished the tutorial**: the guides explain one feature each, in full. :doc:`guide_commands` is a good first one.
* **You are looking for an argument or a return value**: see the API reference, beginning with :doc:`api_client`.
* **Something does not work**: look for the symptom in :doc:`faq`.
* **You are coming from 0.6.x or 0.7.0**: read the `migration guide <https://github.com/gunyu1019/discord-extension-interaction/blob/main/MIGRATION.md>`__.

.. toctree::
   :maxdepth: 1
   :hidden:
   :caption: Getting Started

   Introduction <self>

.. toctree::
   :maxdepth: 1
   :hidden:
   :caption: Tutorial

   tutorial_setup
   tutorial_first_command
   tutorial_responses
   tutorial_options
   tutorial_buttons
   tutorial_select_menus
   tutorial_modals
   tutorial_permissions
   tutorial_errors
   tutorial_cogs

.. toctree::
   :maxdepth: 1
   :hidden:
   :caption: Guides

   guide_commands
   guide_options
   guide_autocomplete
   guide_localization
   guide_permissions
   guide_guild_commands
   guide_responses
   guide_components
   guide_components_v2
   guide_modals
   guide_events
   guide_messages
   guide_extensions
   guide_synchronization
   guide_activity
   guide_http
   guide_permission_api

.. toctree::
   :maxdepth: 2
   :hidden:
   :caption: API Reference

   api_client
   api_events
   api_context
   api_commands
   api_components
   api_modals
   api_messages
   api_sync
   api_permissions
   api_http
   api_enums
   api_exceptions

.. toctree::
   :maxdepth: 1
   :hidden:
   :caption: Troubleshooting

   faq
   Migration guide <https://github.com/gunyu1019/discord-extension-interaction/blob/main/MIGRATION.md>
   Changelog <https://github.com/gunyu1019/discord-extension-interaction/blob/main/CHANGELOG.md>
