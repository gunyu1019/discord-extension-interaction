Introduction
============

discord-extension-interaction is a Python package that extends `discord.py <https://github.com/Rapptz/discord.py>`__ with slash commands, components and modals.
All features of discord.py remain available.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Feature
     - Description
   * - Commands
     - Slash commands with options, subcommands and autocomplete, user commands and message commands
   * - Components
     - Buttons, select menus and Components V2 layouts
   * - Modals
     - Dialogs with text inputs, select menus and file uploads
   * - Synchronization
     - Registering, editing and deleting commands on Discord according to the code

.. note::

   This package replaces the command frameworks of discord.py.
   It cannot be used together with ``discord.ext.commands`` or ``discord.app_commands.CommandTree``.

Installation
------------

**Python 3.10 or higher is required.** discord.py is installed as a dependency.

.. code-block:: bash

   # Linux/macOS
   python3 -m pip install -U discord-extension-interaction

   # Windows
   py -3 -m pip install -U discord-extension-interaction

Example
-------

The following bot responds to ``/ping`` with "Pong!".
The token is read from the environment variable ``DISCORD_TOKEN``.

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

   With ``global_sync_command=True``, global commands that are registered on Discord but not defined in the code are **deleted**.
   Run the examples with a new application, not with a bot in production.

For more examples, see the `examples <https://github.com/gunyu1019/discord-extension-interaction/tree/main/examples>`__ directory on GitHub.

Documentation
-------------

* **Tutorial** - Builds a bot step by step, starting with :doc:`tutorial_setup`. Requires basic knowledge of Python, including decorators.
* **Guides** - Describe each feature in detail, starting with :doc:`guide_commands`.
* **API Reference** - Lists the parameters, return values and exceptions of all classes and methods, starting with :doc:`api_client`.
* **Troubleshooting** - Lists common problems with commands and responses, and their solutions, in :doc:`faq`.
* **Migration** - Describes the changes from 0.6.x and 0.7.0 in the `migration guide <https://github.com/gunyu1019/discord-extension-interaction/blob/main/MIGRATION.md>`__.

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
