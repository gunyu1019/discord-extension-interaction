Synchronization
===============

.. currentmodule:: discord.ext.interaction

The synchronization applies the commands defined in the code to the commands registered on Discord. The classes on this page are used by :meth:`Client.set_sync_command`, :meth:`Client.plan_sync_commands` and :meth:`Client.apply_sync_commands`.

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

A scope specifies the guilds in which commands are registered.

.. autoclass:: GuildScope
   :members:

.. autoclass:: GlobalScope
