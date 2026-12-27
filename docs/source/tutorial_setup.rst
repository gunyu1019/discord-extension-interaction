Setting up
==========

Prepares the development environment for the tutorial: installing Python and the package, creating an application on Discord, and adding the bot to a server.
A Discord account and a server with the permission to add bots are required. A separate server for testing is recommended.

1. Checking the Python version
------------------------------

Python 3.10 or higher is required. Run the following command in a terminal to check the installed version.

.. code-block:: powershell
   :caption: Windows (PowerShell)

   py -3 --version

.. code-block:: bash
   :caption: macOS/Linux

   python3 --version

If the version is lower or the command is not found, install Python from `python.org <https://www.python.org/downloads/>`__.

2. Creating a virtual environment
---------------------------------

A virtual environment is a separate environment in which packages are installed per project.
Create a project folder and a virtual environment, and activate it.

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

When the environment is active, the prompt of the terminal begins with ``(.venv)``.
In this state, the ``python`` command can be used on every operating system.

.. note::

   The activation applies only to the current terminal window.
   In a new window, move to the project folder and run the last line of the commands above again.

3. Installing the package
-------------------------

.. code-block:: bash

   python -m pip install -U discord-extension-interaction

Check the installed version. It must be ``1.0.0`` or higher.

.. code-block:: bash

   python -c "from discord.ext import interaction; print(interaction.__version__)"

4. Creating an application
--------------------------

On Discord, a bot belongs to an *application*. Applications are created in the Developer Portal.

1. Log in to the `Developer Portal <https://discord.com/developers/applications>`__.
2. Click **New Application**.
3. Enter a name and click **Create**.

The bot is created together with the application.

.. photo:: setup-new-application

   Creating a new application

.. warning::

   Use a new application for the tutorial, not the one of an existing bot.
   The code of the next chapter deletes all commands of the application that are not defined in the code.

5. Adding the bot to a server
-----------------------------

Configure the permissions of the bot and add it to the server with an install link.

1. Open the **Installation** page in the menu on the left.
2. Check that **Guild Install** is selected under **Installation Contexts**. *Guild* is the term for a server in the Discord API.
3. Select **Discord Provided Link** under **Install Link**.
4. Add the scopes ``applications.commands`` and ``bot`` to **Guild Install** under **Default Install Settings**.
5. Select **Send Messages** in the **Permissions** menu.
6. Save the changes and copy the install link.
7. Open the link in a browser, select the option to add the bot to a server, and select the server.

.. photo:: setup-installation

   The completed settings on the **Installation** page

.. photo:: setup-add-to-server

   The screen opened by the install link

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Scope
     - Description
   * - ``applications.commands``
     - Allows the application to register commands in the server
   * - ``bot``
     - Adds the bot to the server as a member

The bot is added to the member list of the server. It is displayed as offline until the program is running.

6. Storing the token
--------------------

The token is the credential with which the bot logs in. The bot can be controlled by anyone who has it, so the token must not be written in the code.
The tutorial stores it in an *environment variable*, which programs started from the terminal can read.

1. Open the **Bot** page in the Developer Portal.
2. Click **Reset Token** under **Token** and copy the issued token. The token is displayed only once. If it is lost, it must be reset again.

   .. photo:: setup-reset-token

      **Reset Token** on the **Bot** page

3. In the terminal with the active virtual environment, set the variable ``DISCORD_TOKEN`` to the copied token.

.. code-block:: powershell
   :caption: Windows (PowerShell)

   $env:DISCORD_TOKEN = "paste your token here"

.. code-block:: bash
   :caption: macOS/Linux

   export DISCORD_TOKEN="paste your token here"

Check that Python can read the variable. The command does not print the token.

.. code-block:: bash

   python -c "import os; print('DISCORD_TOKEN' in os.environ)"

If ``True`` is printed, the setup is complete.

.. note::

   The variable applies only to the current terminal window. It must be set again in a new window.

.. warning::

   Do not share the token in chats, screenshots or public repositories.
   If the token is exposed, click **Reset Token** immediately. The previous token is invalidated.

Troubleshooting
---------------

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Symptom
     - Solution
   * - PowerShell reports that running scripts is disabled on this system
     - Run ``Set-ExecutionPolicy -Scope Process RemoteSigned`` and activate the environment again. The setting applies only to the current window.
   * - ``ModuleNotFoundError: No module named 'discord'``
     - The virtual environment is not active. Activate it, and install the package again if it was installed outside of the environment.
   * - The token check prints ``False``
     - The variable was set in a different terminal window. Set it in the current window.
   * - The bot is not in the member list
     - The install link does not include the ``bot`` scope. Add the scope on the **Installation** page, save the changes and open the link again.

Next steps
----------

Create the first command of the bot in :doc:`tutorial_first_command`.
