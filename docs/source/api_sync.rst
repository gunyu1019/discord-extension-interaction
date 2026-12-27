Synchronization
===============

.. currentmodule:: discord.ext.interaction

Synchronization makes the commands at Discord match those of the code.
:meth:`Client.set_sync_command`, :meth:`Client.plan_sync_commands` and :meth:`Client.apply_sync_commands` use these classes.

Policy
------

.. autoclass:: SyncCommand
   :members:


Plan
----

.. autoclass:: SyncPlan()

.. autoclass:: SyncPlanItem()

.. autoclass:: CommandKey()


Result
------

.. autoclass:: SyncResult()
   :members:

.. autoclass:: SyncResultItem()


Scopes
------

A scope decides in which guilds the commands are registered.

.. autoclass:: GuildScope
   :members:

.. autoclass:: GlobalScope
