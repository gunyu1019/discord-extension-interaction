HTTP interactions
=================

.. currentmodule:: discord.ext.interaction

A bot usually receives interactions through its connection to the gateway.
With this class, a web server of `aiohttp <https://docs.aiohttp.org/en/stable/>`__ receives them instead.

Installation
------------

The class needs the ``http`` extra, and it is not part of ``discord.ext.interaction`` itself but imported from its own module.

.. code-block:: bash

   python -m pip install -U "discord-extension-interaction[http]"

.. code-block:: python

   from discord.ext.interaction.aiohttp_interactions import AiohttpInteractionAdapter

Adapter
-------

.. currentmodule:: discord.ext.interaction.aiohttp_interactions

.. autoclass:: AiohttpInteractionAdapter
   :members:
