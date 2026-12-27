Contexts
========

.. currentmodule:: discord.ext.interaction

A context is the first argument of every function that handles a command, a component or a modal.
It knows who used it and where, and it has the methods to respond.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - What was used
     - Context
   * - A slash command
     - :class:`ApplicationContext`
   * - A user command
     - :class:`UserCommandContext`
   * - A message command
     - :class:`MessageCommandContext`
   * - A button or select menu
     - :class:`ComponentsContext`
   * - A modal
     - :class:`ModalSubmitContext`
   * - An option with autocomplete
     - :class:`AutocompleteContext`

All of them have the attributes and methods of :class:`InteractionContext`.

InteractionContext
------------------

.. autoclass:: InteractionContext()
   :members:
   :inherited-members:


Contexts of commands
--------------------

.. autoclass:: ApplicationContext()
   :members:
   :inherited-members: InteractionContext, ResponseMixin

.. autoclass:: UserCommandContext()
   :members:

.. autoclass:: MessageCommandContext()
   :members:

.. autoclass:: AutocompleteContext()
   :members:
   :inherited-members: ApplicationContext, BaseApplicationContext, ModalResponseMixin, InteractionContext, ResponseMixin
   :exclude-members: launch_activity

.. autoclass:: SubcommandContext()


Contexts of components and modals
---------------------------------

.. autoclass:: ComponentsContext()
   :members:
   :inherited-members: InteractionContext, ResponseMixin

.. autoclass:: ModalSubmitContext()
   :members:


Raw data
--------

.. autoclass:: Envelope()
