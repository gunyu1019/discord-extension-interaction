Receiving over HTTP
===================

.. currentmodule:: discord.ext.interaction

Discord can send commands, components and modals to a web server instead of to a connected bot.
This guide shows the program for it, the setting in the Developer Portal, and what is different from a connected bot.

.. note::

   Receiving over HTTP has not been tried on the real Discord yet. The guide describes what the code does.

Gateway or HTTP
---------------

``client.run()`` connects the bot to the *gateway* of Discord and keeps this connection open.
Over HTTP there is no connection. Discord sends a request to your address whenever someone uses a command.

.. list-table::
   :header-rows: 1
   :widths: 24 28 48

   * - What
     - Gateway
     - HTTP
   * - How it is started
     - ``client.run()``
     - A web server, without ``client.run()``
   * - Commands, autocomplete, components, modals
     - Received
     - Received
   * - Other events, such as ``on_message``, ``on_ready`` or ``on_guild_remove``
     - Received
     - Not received
   * - Servers, channels and members that the client knows
     - Those that your intents allow
     - None
   * - Registering the commands
     - ``global_sync_command=True``
     - ``client.apply_sync_commands()``
   * - Public HTTPS address
     - Not needed
     - Needed

An application receives its commands in one of the two ways, never in both.

HTTP is the better choice if the bot only has commands, components and modals, and one of these is true:

* You already have a web application, and the bot can be a part of it.
* Your hosting runs web servers, but no programs that keep a connection to another service.

In all other cases the gateway is less work.

The program
-----------

The web server is `aiohttp <https://docs.aiohttp.org/en/stable/web.html>`__, which discord.py already uses. The extra ``http`` also installs PyNaCl, which checks that a request really comes from Discord.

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

The commands are the same as for a connected bot. Only the part below them is new.

* :meth:`client.login() <discord.Client.login>` logs the bot in without connecting it. It also runs the :doc:`startup tasks <guide_extensions>`.
* Nothing is synchronized on its own. :meth:`client.apply_sync_commands() <Client.apply_sync_commands>` registers the commands, and like ``global_sync_command=True`` it **deletes** global commands that are not in the code.
* ``DISCORD_PUBLIC_KEY`` is the **Public Key** on the page **General Information** in the `Developer Portal <https://discord.com/developers/applications>`__. Set it in the same way as the token in :doc:`tutorial_setup`. It is not a secret.
* The adapter receives the requests for the path ``/interactions``.

Entering the address
--------------------

The server has to be reachable from the internet, at an address that begins with ``https://``. The program itself only speaks HTTP on port 8080, so your hosting or a web server in front of it has to add HTTPS.
On your own computer you need a tunnel, a program that gives port 8080 a public address.

1. Start the program.
2. Open your application in the Developer Portal, and there the page **General Information**.
3. Enter the address with the path in **Interactions Endpoint URL**, for example ``https://bot.example.com/interactions``.
4. Save the changes.

.. photo:: http-endpoint-url

   **Interactions Endpoint URL** on the page **General Information**

Discord sends requests to the address at once, and only accepts it if the answers are right. That is why the program has to run before.
If Discord refuses the address, check the path, the public key and the clock of the server.

From now on, Discord sends everything to this address. A bot that you start with ``client.run()`` does not receive commands any more until you empty the field.

What the adapter answers
------------------------

You need this table when you look at the log of your web server.

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Status
     - Meaning
   * - ``200``
     - Discord has checked the connection with a PING, and the adapter has answered it.
   * - ``202``
     - A command, component or modal was received. Your function runs now, and ``ctx`` sends its responses in requests of its own.
   * - ``401``
     - The signature is missing or wrong, the request is older than five minutes, or it was received before. Discord sends wrong signatures on purpose to see whether you check them, so a few are normal.
   * - ``503``
     - The client is not logged in.
   * - ``400``, ``408``, ``413``
     - The request is broken, too slow or too large.
   * - ``500``
     - The request could not be processed. The log of the program has the reason.

An exception in your function does not change the status. It arrives in the :doc:`error events <guide_events>` as usual.

What is different in your functions
-----------------------------------

Responding works as always, with the same three seconds for the first response, ``defer()`` and follow-up messages. ``client.wait_for_component()`` works too.
What is missing is everything that the client learns from the gateway.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - What
     - Over HTTP
   * - ``ctx.guild``
     - ``None``, also in a server. ``ctx.guild_id`` has the ID.
   * - ``ctx.author`` and members in options
     - A :class:`discord.User` without roles and nickname. ``ctx.permissions`` still has the permissions of the user.
   * - ``ctx.channel``
     - Sending messages works.
   * - ``client.guilds``, ``client.get_channel()``
     - Empty and ``None``. Request what you need, for example with ``await client.fetch_channel(...)``.
   * - ``client.wait_until_ready()``
     - Waits forever, because the client never becomes ready.
   * - Commands that are added, removed or reloaded while the server runs
     - Discord only learns of them with the next ``await client.apply_sync_commands()``.

Commands for certain servers have to be registered by hand too. ``await scope.add_guild(...)`` does that for a :class:`GuildScope`, and ``await client.apply_sync_commands(scope=...)`` for all commands of a server.
The bot does not notice when it is removed from a server, so a ``GuildScope`` keeps the server until you call ``await scope.remove_guild(...)``. See :doc:`guide_guild_commands`.

Adding the bot to a web application
-----------------------------------

The adapter only adds one path, so the application can have others.
If you collect your paths in a list, use ``adapter.handle`` like any other function for requests.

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

``/`` shows how many commands the bot has, and ``/interactions`` is the address for Discord.

* Log in in ``on_startup``, not earlier. The client only works in the event loop of the web server.
* A middleware must not change the body of the request, because the signature belongs to exactly these bytes.
* If the server runs as several processes, each of them receives a part of the requests. ``wait_for_component()`` does not see a click that arrives in another process.
* The adapter is made for aiohttp. There is none for other web frameworks.

Answering inside the request
----------------------------

Normally the adapter answers ``202`` at once, and your function runs after that. Some hosting services stop the program as soon as a request is answered.
For them, ``inline_handler`` takes a function whose result is the answer.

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

The dictionary is an `interaction response <https://docs.discord.com/developers/interactions/receiving-and-responding#interaction-response-object>`__ as Discord defines it. Type 4 is a message, and the flag 64 hides it from others.

* The function receives everything. Your commands, component and modal functions and events do not run.
* It has 2.5 seconds and is cancelled after that. ``ctx.defer()`` does not give it more time.
* It can also respond with ``ctx`` and return nothing. ``await client.process_interaction(ctx)`` runs the registered command in this way.
* Exceptions and the time limit are reported to ``client.on_error``.
* The client has to be logged in here too.

See also
--------

* :doc:`api_http`: all arguments of the adapter
* :doc:`guide_synchronization`: what ``apply_sync_commands()`` does and how to limit it
* :doc:`guide_responses`: responding, deferring and follow-up messages
