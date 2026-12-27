Receiving over HTTP
===================

.. currentmodule:: discord.ext.interaction

Receives commands, components and modals with a web server instead of a gateway connection.

.. note::

   This feature has not been tested on the live Discord service. The guide describes the behavior of the code.

Gateway and HTTP
----------------

* **Gateway** - ``client.run()`` connects the bot to the gateway of Discord and keeps the connection open.
* **HTTP** - Discord sends a request to a specified URL each time a command, component or modal is used.

.. list-table::
   :header-rows: 1
   :widths: 24 28 48

   * - Item
     - Gateway
     - HTTP
   * - Start
     - ``client.run()``
     - Web server, without ``client.run()``
   * - Commands, autocomplete, components, modals
     - Supported
     - Supported
   * - Other events, such as ``on_message``, ``on_ready`` and ``on_guild_remove``
     - Supported
     - Not supported
   * - Cache of servers, channels and members
     - Depends on the intents
     - Not available
   * - Registering commands
     - ``global_sync_command=True``
     - ``client.apply_sync_commands()``
   * - Public HTTPS URL
     - Not required
     - Required

An application can use only one of the two methods.

HTTP is suitable if the bot uses only commands, components and modals, and one of the following applies. In other cases, the gateway is recommended.

* The bot is integrated into an existing web application.
* The hosting environment supports web servers, but no persistent outgoing connections.

Running the web server
----------------------

The web server uses `aiohttp <https://docs.aiohttp.org/en/stable/web.html>`__, which is a dependency of discord.py. The extra ``http`` additionally installs PyNaCl, which is required to verify the signatures of the requests.

.. code-block:: bash

   python -m pip install -U "discord-extension-interaction[http]"

.. code-block:: python
   :caption: bot.py

   import os

   import discord
   from aiohttp import web
   from discord.ext import interaction
   from discord.ext.interaction.aiohttp_interactions import AiohttpInteractionAdapter

   client = interaction.Client(intents=discord.Intents.default())


   @interaction.command(description="Show when the shop is open")
   async def hours(ctx: interaction.ApplicationContext):
       await ctx.send("The shop is open from 9:00 to 18:00.", hidden=True)


   client.add_interaction_command(hours)


   async def on_startup(app: web.Application):
       await client.login(os.environ["DISCORD_TOKEN"])
       await client.apply_sync_commands()


   async def on_cleanup(app: web.Application):
       await client.close()


   app = web.Application()
   app.on_startup.append(on_startup)
   app.on_cleanup.append(on_cleanup)

   adapter = AiohttpInteractionAdapter(client, public_key=os.environ["DISCORD_PUBLIC_KEY"])
   adapter.register(app, "/interactions")

   if __name__ == "__main__":
       web.run_app(app, port=8080)

Commands are defined in the same way as for the gateway. The following parts are different.

* :meth:`client.login() <discord.Client.login>` logs in without connecting to the gateway, and executes the :doc:`startup tasks <guide_extensions>`.
* Commands are not synchronized automatically. Call :meth:`client.apply_sync_commands() <Client.apply_sync_commands>`. As with ``global_sync_command=True``, global commands that are not defined in the code are **deleted**.
* ``DISCORD_PUBLIC_KEY`` is the **Public Key** on the **General Information** page of the `Developer Portal <https://discord.com/developers/applications>`__. Set it as an environment variable, in the same way as the token in :doc:`tutorial_setup`. The public key is not confidential.
* The adapter processes the requests to the path ``/interactions``.

Setting the endpoint URL
------------------------

The server must be accessible from the internet with an ``https://`` URL. The program listens only on port 8080 over HTTP, so HTTPS must be provided by the hosting environment or a reverse proxy.
For local development, use a tunneling service that exposes port 8080 with a public URL.

1. Start the program.
2. Open the **General Information** page of the application in the Developer Portal.
3. Enter the URL including the path as **Interactions Endpoint URL**, such as ``https://bot.example.com/interactions``.
4. Save the changes.

.. photo:: http-endpoint-url

   **Interactions Endpoint URL** on the **General Information** page

When the URL is saved, Discord sends requests to verify it, so the program must be running.
If the URL is rejected, check the path, the public key and the system time of the server.

After the URL is set, all interactions are sent to it. A bot started with ``client.run()`` does not receive commands until the field is cleared.

Status codes
------------

The adapter responds with the following status codes, which are displayed in the log of the web server.

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Status
     - Description
   * - ``200``
     - Response to a PING request of Discord
   * - ``202``
     - A command, component or modal was received. The function is executed, and the responses of ``ctx`` are sent as separate requests.
   * - ``401``
     - The signature is missing or invalid, the request is older than 5 minutes, or it was already processed. Discord regularly sends requests with invalid signatures to test the verification.
   * - ``503``
     - The client is not logged in
   * - ``400``, ``408``, ``413``
     - The request is malformed, timed out or too large
   * - ``500``
     - The request could not be processed. The cause is in the log of the program.

Exceptions in a function do not affect the status code and are dispatched as :doc:`error events <guide_events>`.

Differences in functions
------------------------

Responses, including the limit of 3 seconds, ``defer()``, follow-ups and ``client.wait_for_component()``, work in the same way as with the gateway.
Data that is provided by the gateway is not available.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Item
     - Over HTTP
   * - ``ctx.guild``
     - ``None``, including in servers. The ID is available as ``ctx.guild_id``.
   * - ``ctx.author`` and members in options
     - A :class:`discord.User` without roles and nickname. The permissions of the user are available as ``ctx.permissions``.
   * - ``ctx.channel``
     - Can be used to send messages
   * - ``client.guilds``, ``client.get_channel()``
     - Empty and ``None``. Fetch the data with requests, such as ``await client.fetch_channel(...)``.
   * - ``client.wait_until_ready()``
     - Waits indefinitely, as the client does not become ready
   * - Commands added, removed or reloaded while the server is running
     - Applied to Discord with the next ``await client.apply_sync_commands()``

Guild commands must also be registered manually: with ``await scope.add_guild(...)`` for a :class:`GuildScope`, or with ``await client.apply_sync_commands(scope=...)`` for all commands of a server.
The bot is not notified when it is removed from a server, so the server remains in the ``GuildScope`` until ``await scope.remove_guild(...)`` is called. See :doc:`guide_guild_commands`.

Integrating into a web application
----------------------------------

The adapter adds a single route, so other routes can be defined in the same application.
To define the routes as a list, use ``adapter.handle`` as the request handler.

.. code-block:: python

   async def start_page(request: web.Request) -> web.Response:
       number = len(client.get_interaction())
       return web.Response(text=f"This bot has {number} commands.")


   website = web.Application()
   website.on_startup.append(on_startup)
   website.on_cleanup.append(on_cleanup)
   website.add_routes(
       [web.get("/", start_page), web.post("/interactions", adapter.handle)]
   )

``/`` displays the number of commands, and ``/interactions`` processes the requests of Discord.

* Log in within ``on_startup``. The client must use the event loop of the web server.
* Middlewares must not modify the body of the request, as the signature is verified with the original body.
* With multiple processes, each process receives only a part of the requests. ``wait_for_component()`` does not receive interactions that are sent to another process.
* The adapter supports only aiohttp. Other web frameworks are not supported.

Responding within the request
-----------------------------

By default, the adapter responds with ``202`` and then executes the function. Some hosting environments stop the program when the request has been responded to.
In such environments, specify ``inline_handler``. The return value of the function is sent as the response to the request.

.. code-block:: python

   async def answer(ctx: interaction.InteractionContext):
       if ctx.type is discord.InteractionType.application_command and ctx.name == "hours":
           text = "The shop is open from 9:00 to 18:00."
       else:
           text = "This is not available."
       return {"type": 4, "data": {"content": text, "flags": 64}}


   inline_adapter = AiohttpInteractionAdapter(
       client, public_key=os.environ["DISCORD_PUBLIC_KEY"], inline_handler=answer
   )

The dictionary is an `interaction response <https://docs.discord.com/developers/interactions/receiving-and-responding#interaction-response-object>`__ as defined by Discord. In the example, type 4 is a message, and the flag 64 displays it only to the user.

* All requests are passed to the function. Registered commands, handlers and events are not executed.
* The function is cancelled after 2.5 seconds. ``ctx.defer()`` does not extend this limit.
* The function can also respond with ``ctx`` and return nothing. ``await client.process_interaction(ctx)`` executes the registered command.
* Exceptions and timeouts are passed to ``client.on_error``.
* The client must be logged in.

See also
--------

* :doc:`api_http` - Arguments of the adapter
* :doc:`guide_synchronization` - Behavior and restrictions of ``apply_sync_commands()``
* :doc:`guide_responses` - Responses, deferring and follow-ups
