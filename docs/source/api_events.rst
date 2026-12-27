Events
======

.. currentmodule:: discord.ext.interaction

The client dispatches the following events in addition to the :ref:`events of discord.py <discord-api-events>`. Register a listener with :meth:`Client.listener`. The name of the function is the name of the event.

.. code-block:: python

   @client.listener()
   async def on_command_complete(ctx: interaction.ApplicationContext):
       print(f"{ctx.author} used {ctx.content}")

A listener must be a coroutine function. Multiple listeners can be registered for an event.

Listeners of a cog
------------------

.. autofunction:: listener

Commands
--------

.. py:function:: on_interaction_command(ctx)
   :async:

   Dispatched when a command is used, including commands that are not registered on the client. In this case, ``ctx.is_context`` is ``False``.

   Commands are executed by the default handler of this event, so it must only be received with a listener. See :meth:`Client.on_interaction_command`.

   :param ApplicationContext ctx: The context of the command.

.. py:function:: on_command_complete(ctx)
   :async:

   Dispatched when a command is completed without an exception.

   :param ApplicationContext ctx: The context of the command.

.. py:function:: on_interaction_command_error(ctx, error)
   :async:

   Dispatched when a command raises an exception or is rejected by :meth:`Client.can_run`. In the latter case, the exception is a :exc:`CheckFailure`.

   The exception is also passed to :func:`discord.on_error`, which logs it.

   :param ApplicationContext ctx: The context of the command.
   :param Exception error: The exception.

.. py:function:: on_command_sync_error(command, error)
   :async:

   Dispatched when a command cannot be registered, edited or deleted on Discord. The remaining commands are still synchronized.

   :param ApplicationCommand command: The affected command.
   :param Exception error: The cause, such as a :exc:`CommandLimitError` or :exc:`discord.HTTPException`.

Autocomplete
------------

.. py:function:: on_autocomplete(ctx)
   :async:

   Dispatched when the user enters an option without an autocomplete handler. See :meth:`Command.autocomplete`. Respond with :meth:`AutocompleteContext.autocomplete`. The return value of a listener is ignored.

   :param AutocompleteContext ctx: The context of the request.

.. py:function:: on_autocomplete_error(ctx, error)
   :async:

   Dispatched when an autocomplete handler raises an exception or Discord rejects the choices. If no listener is registered, the exception is logged.

   :param AutocompleteContext ctx: The context of the request.
   :param Exception error: The exception.

Components
----------

.. py:function:: on_components(ctx)
   :async:

   Dispatched when a component is used, after its handlers have been completed. This includes all components.

   :param ComponentsContext ctx: The context of the component.

.. py:function:: on_components_cancelled(ctx)
   :async:

   Dispatched when a component without a handler is used, that is, without a :func:`detect_component` handler, a waiting :meth:`Client.wait_for_component` or a ``discord.ui.View``. This applies, for example, to buttons of previous messages after a restart.

   The interaction has not been responded to, so a message can be sent to the user. The event is not dispatched for components in :attr:`Client.ignore_component_custom_id`.

   :param ComponentsContext ctx: The context of the component.

.. py:function:: on_component_complete(ctx)
   :async:

   Dispatched when a :func:`detect_component` handler is completed without an exception.

   :param ComponentsContext ctx: The context of the component.

.. py:function:: on_component_error(ctx, error)
   :async:

   Dispatched when a :func:`detect_component` handler raises an exception, or when :meth:`Client.can_run` raises an exception other than :exc:`CheckFailure`.

   The exception is also passed to :func:`discord.on_error` with the event name ``detect_component``.

   :param ComponentsContext ctx: The context of the component.
   :param Exception error: The exception.

.. py:function:: on_component_permission_error(ctx, error)
   :async:

   Dispatched when a component is rejected by :meth:`Client.can_run`. No other error event is dispatched.

   :param ComponentsContext ctx: The context of the component.
   :param CheckFailure error: The cause.

Modals
------

.. py:function:: on_modal(ctx)
   :async:

   Dispatched when a modal without a handler is submitted, that is, without a :func:`detect_modal` handler, a waiting :meth:`Client.wait_for_modal` or a ``discord.ui.Modal``.

   :param ModalSubmitContext ctx: The context of the submitted modal.

.. py:function:: on_modal_complete(ctx)
   :async:

   Dispatched when a :func:`detect_modal` handler is completed without an exception.

   :param ModalSubmitContext ctx: The context of the submitted modal.

.. py:function:: on_modal_error(ctx, error)
   :async:

   Dispatched when a :func:`detect_modal` handler raises an exception.

   The exception is also passed to :func:`discord.on_error` with the event name ``detect_modal``.

   :param ModalSubmitContext ctx: The context of the submitted modal.
   :param Exception error: The exception.

Messages
--------

.. py:function:: on_interaction_message(message)
   :async:

   Dispatched when a message is sent. Same as :func:`discord.on_message`, but the message contains the components of this package.

   Requires the same intents as :func:`discord.on_message`.

   :param Message message: The message.
