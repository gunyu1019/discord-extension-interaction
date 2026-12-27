Events
======

.. currentmodule:: discord.ext.interaction

The client dispatches these events in addition to :ref:`those of discord.py <discord-api-events>`.
Add a listener for an event with :meth:`Client.listener`. The name of the function is the name of the event.

.. code-block:: python

   @client.listener()
   async def on_command_complete(ctx: interaction.ApplicationContext):
       print(f"{ctx.author} used {ctx.content}")

A listener has to be a coroutine function. An event can have several listeners.

Listeners in a cog
------------------

.. autofunction:: listener

Commands
--------

.. py:function:: on_interaction_command(ctx)
   :async:

   A command was used, also one that the client does not have. ``ctx.is_context`` is ``False`` then.

   The client runs commands in its own handler of this event, so only add a listener to it. See :meth:`Client.on_interaction_command`.

   :param ApplicationContext ctx: The context of the command.

.. py:function:: on_command_complete(ctx)
   :async:

   The function of a command finished without an error.

   :param ApplicationContext ctx: The context of the command.

.. py:function:: on_interaction_command_error(ctx, error)
   :async:

   The function of a command raised an exception, or :meth:`Client.can_run` rejected the command. The error is a :exc:`CheckFailure` in the second case.

   The error is passed to :func:`discord.on_error` as well, which logs it.

   :param ApplicationContext ctx: The context of the command.
   :param Exception error: The exception.

.. py:function:: on_command_sync_error(command, error)
   :async:

   A command could not be registered, edited or deleted at Discord. The other commands are still synchronized.

   :param ApplicationCommand command: The command.
   :param Exception error: Why it failed, e.g. a :exc:`CommandLimitError` or :exc:`discord.HTTPException`.

Autocomplete
------------

.. py:function:: on_autocomplete(ctx)
   :async:

   The user types in an option that has no handler of its own, see :meth:`Command.autocomplete`. Respond with :meth:`AutocompleteContext.autocomplete`; the return value of a listener is ignored.

   :param AutocompleteContext ctx: The context of the request.

.. py:function:: on_autocomplete_error(ctx, error)
   :async:

   The autocomplete handler of an option raised an exception, or Discord refused its choices. If nothing listens to this event, the error is logged.

   :param AutocompleteContext ctx: The context of the request.
   :param Exception error: The exception.

Components
----------

.. py:function:: on_components(ctx)
   :async:

   A button or select menu was used. It is dispatched for every component, after the functions that handle it have finished.

   :param ComponentsContext ctx: The context of the component.

.. py:function:: on_components_cancelled(ctx)
   :async:

   Nothing handled a component: no :func:`detect_component` function, no :meth:`Client.wait_for_component` and no ``discord.ui.View``. This happens to the buttons of old messages after a restart.

   The interaction has no response yet, so you can tell the user here. Components in :attr:`Client.ignore_component_custom_id` do not cause this event.

   :param ComponentsContext ctx: The context of the component.

.. py:function:: on_component_complete(ctx)
   :async:

   A :func:`detect_component` function finished without an error.

   :param ComponentsContext ctx: The context of the component.

.. py:function:: on_component_error(ctx, error)
   :async:

   A :func:`detect_component` function raised an exception, or :meth:`Client.can_run` raised one that is not a :exc:`CheckFailure`.

   The error is passed to :func:`discord.on_error` as well, with ``detect_component`` as the name of the event.

   :param ComponentsContext ctx: The context of the component.
   :param Exception error: The exception.

.. py:function:: on_component_permission_error(ctx, error)
   :async:

   :meth:`Client.can_run` rejected a component. No other error event follows.

   :param ComponentsContext ctx: The context of the component.
   :param CheckFailure error: The reason.

Modals
------

.. py:function:: on_modal(ctx)
   :async:

   A modal was submitted that nothing else handled: no :func:`detect_modal` function, no :meth:`Client.wait_for_modal` and no ``discord.ui.Modal``.

   :param ModalSubmitContext ctx: The context of the submission.

.. py:function:: on_modal_complete(ctx)
   :async:

   A :func:`detect_modal` function finished without an error.

   :param ModalSubmitContext ctx: The context of the submission.

.. py:function:: on_modal_error(ctx, error)
   :async:

   A :func:`detect_modal` function raised an exception.

   The error is passed to :func:`discord.on_error` as well, with ``detect_modal`` as the name of the event.

   :param ModalSubmitContext ctx: The context of the submission.
   :param Exception error: The exception.

Messages
--------

.. py:function:: on_interaction_message(message)
   :async:

   A message was sent. It is the same as :func:`discord.on_message`, but the message has the components of this package.

   It needs the same intents as :func:`discord.on_message`.

   :param Message message: The message.
