Contexts
========

.. currentmodule:: discord.ext.interaction

A context is passed as the first argument to all functions that handle a command, a component or a modal. It provides information about the interaction and the methods to respond to it.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Interaction
     - Context
   * - Slash command
     - :class:`ApplicationContext`
   * - User command
     - :class:`UserCommandContext`
   * - Message command
     - :class:`MessageCommandContext`
   * - Button or select menu
     - :class:`ComponentsContext`
   * - Modal
     - :class:`ModalSubmitContext`
   * - Autocomplete
     - :class:`AutocompleteContext`

All contexts provide the attributes and methods of :class:`InteractionContext`.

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
