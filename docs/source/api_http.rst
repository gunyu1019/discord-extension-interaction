HTTP interactions
=================

.. currentmodule:: discord.ext.interaction

By default, a bot receives interactions through its gateway connection. With this class, interactions are received by an `aiohttp <https://docs.aiohttp.org/en/stable/>`__ web server instead.

Installation
------------

The extra ``http`` is required. The class is not included in ``discord.ext.interaction`` and must be imported from its own module.

.. code-block:: bash

   python -m pip install -U "discord-extension-interaction[http]"

.. code-block:: python

   from discord.ext.interaction.aiohttp_interactions import AiohttpInteractionAdapter

Adapter
-------

.. currentmodule:: discord.ext.interaction.aiohttp_interactions

.. autoclass:: AiohttpInteractionAdapter
   :members:
