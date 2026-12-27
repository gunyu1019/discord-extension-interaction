Preparing your bot
==================

In this chapter you prepare everything a bot needs: Python, this package, an application at Discord and a server to try the bot in.
You do not write any code yet.
At the end, the bot is a member of your server and your computer knows its token.

You need a Discord account and a server where you can add bots.
If you do not have one, create a server just for this tutorial, so that your experiments do not disturb anyone.

1. Check your Python version
----------------------------

Python 3.10 or higher is required. Open a terminal and check which version you have.

.. code-block:: powershell
   :caption: Windows (PowerShell)

   py -3 --version

.. code-block:: bash
   :caption: macOS/Linux

   python3 --version

If the version is older or the command is not found, install Python from `python.org <https://www.python.org/downloads/>`__.

2. Create a virtual environment
-------------------------------

A virtual environment is a folder with packages of its own.
What you install for this bot stays in there and does not get in the way of your other projects.

Create a folder for the bot and a virtual environment in it, and activate the environment.

.. code-block:: powershell
   :caption: Windows (PowerShell)

   mkdir my-bot
   cd my-bot
   py -3 -m venv .venv
   .venv\Scripts\Activate.ps1

.. code-block:: bash
   :caption: macOS/Linux

   mkdir my-bot
   cd my-bot
   python3 -m venv .venv
   source .venv/bin/activate

The line in which you type now begins with ``(.venv)``.
While it does, the command is ``python`` on every system.

.. note::

   Activating only affects the current terminal window.
   When you open a new one, go to the folder and activate the environment again. The last line above is enough for that.

3. Install the package
----------------------

.. code-block:: bash

   python -m pip install -U discord-extension-interaction

Check that it works.

.. code-block:: bash

   python -c "from discord.ext import interaction; print(interaction.__version__)"

This prints the installed version. It has to be ``1.0.0`` or higher.

4. Create an application
------------------------

Discord knows your bot as an *application*. You create it on Discord's website for developers.

1. Open the `Developer Portal <https://discord.com/developers/applications>`__ and log in.
2. Click **New Application**.
3. Enter a name and click **Create**.

The application has a bot from the start, so there is nothing else to create.

.. photo:: setup-new-application

   The window for the new application

.. warning::

   Use a new application for this tutorial, even if you already have a bot.
   The program of the next chapter deletes the commands of the application that are not in its code.

5. Add the bot to your server
-----------------------------

An install link adds the bot to a server. You only have to choose what the bot may do there.

1. Open the **Installation** page in the menu on the left.
2. Under **Installation Contexts**, make sure that **Guild Install** is selected. *Guild* is Discord's technical term for a server.
3. Under **Install Link**, select **Discord Provided Link**.
4. Under **Default Install Settings**, add the scopes ``applications.commands`` and ``bot`` to **Guild Install**.
5. Choose **Send Messages** in the **Permissions** menu that appears now.
6. Save the changes and copy the install link.
7. Open the link in your browser, choose to add the bot to a server, and select your server.

.. photo:: setup-installation

   The **Installation** page with the finished settings

.. photo:: setup-add-to-server

   The window that opens with the install link

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Scope
     - What it allows
   * - ``applications.commands``
     - The application can have commands in the server.
   * - ``bot``
     - The bot joins the server as a member.

The bot is in the member list of your server now.
It is offline, because the program that controls it does not exist yet.

6. Store the token
------------------

The token is the password of your bot. Whoever knows it controls the bot.
That is why it does not belong in your code, which you may want to share one day.

Instead, you store it in an *environment variable*.
That is a named value which the terminal keeps and passes on to the programs you start in it.

1. Open the **Bot** page in the Developer Portal.
2. Click **Reset Token** under **Token** and copy the new token. It is shown only this once. If you lose it, reset it again.

   .. photo:: setup-reset-token

      **Reset Token** on the **Bot** page

3. Set the variable ``DISCORD_TOKEN`` in the terminal of your virtual environment. Replace the text between the quotation marks with your token.

.. code-block:: powershell
   :caption: Windows (PowerShell)

   $env:DISCORD_TOKEN = "paste your token here"

.. code-block:: bash
   :caption: macOS/Linux

   export DISCORD_TOKEN="paste your token here"

Check that Python finds the variable. This does not show the token itself.

.. code-block:: bash

   python -c "import os; print('DISCORD_TOKEN' in os.environ)"

If it prints ``True``, everything is ready.

.. note::

   The variable only exists in this terminal window. Set it again when you open a new one.

.. warning::

   Never show your token to anyone. Do not post it in a chat, a screenshot or on GitHub.
   If someone has seen it, click **Reset Token** right away. The old token stops working then.

Common mistakes
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What you see
     - What to do
   * - PowerShell reports that running scripts is disabled on this system
     - Run ``Set-ExecutionPolicy -Scope Process RemoteSigned`` and activate the environment again. This allows scripts in the current window only.
   * - ``ModuleNotFoundError: No module named 'discord'``
     - The virtual environment is not active in this terminal. Activate it, and install the package if you did that before activating.
   * - The check of the token prints ``False``
     - The variable was set in another terminal window. Set it in the one you are using.
   * - The bot is not in the member list
     - The scope ``bot`` was missing in the install link. Add it on the **Installation** page, save, and open the link again.

Next chapter
------------

Your bot is in the server, but it can not do anything yet.
In :doc:`tutorial_first_command` you write the program that brings it to life.
