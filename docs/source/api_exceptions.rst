Exceptions
==========

.. currentmodule:: discord.ext.interaction

The exceptions raised by this package. Failed requests raise the exceptions of discord.py, such as :exc:`discord.HTTPException`.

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

These exceptions are raised before a request is sent to Discord.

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
