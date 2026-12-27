Exceptions
==========

.. currentmodule:: discord.ext.interaction

The exceptions that this package raises. Requests that fail raise the exceptions of discord.py, such as :exc:`discord.HTTPException`.

Commands
--------

.. autoexception:: CheckFailure()
.. autoexception:: CommandRegistrationError()
.. autoexception:: CommandNotFound()
.. autoexception:: CommandLimitError()


Responses
---------

.. autoexception:: AlreadyDeferred()
.. autoexception:: InvalidArgument()


Components
----------

They are raised before anything is sent, so nothing has reached Discord.

.. autoexception:: ComponentError()
.. autoexception:: ComponentPlacementError()
.. autoexception:: ComponentLimitError()
.. autoexception:: ComponentFieldError()
.. autoexception:: DuplicateComponentError()
.. autoexception:: MissingAttachmentError()


Extensions
----------

.. autoexception:: ExtensionError()
.. autoexception:: ExtensionNotFound()
.. autoexception:: ExtensionAlreadyLoaded()
.. autoexception:: ExtensionNotLoaded()
.. autoexception:: NoEntryPointError()
.. autoexception:: ExtensionFailed()
