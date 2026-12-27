Components
==========

.. currentmodule:: discord.ext.interaction

Components are the buttons, menus and layouts of a message.
They are passed as a list to ``components=``, for example of :meth:`InteractionContext.send`.

Receiving components
--------------------


.. autofunction:: detect_component

.. autoclass:: DetectComponent()


Buttons
-------

.. autoclass:: Button

.. autoclass:: ActionRow


Select menus
------------

.. autoclass:: Selection

.. autoclass:: SelectOption

.. autoclass:: UserSelection
   :members:
   :inherited-members: BaseSelection, Components

.. autoclass:: RoleSelection
   :members:
   :inherited-members: BaseSelection, Components

.. autoclass:: MentionableSelection
   :members:
   :inherited-members: BaseSelection, Components

.. autoclass:: ChannelSelection
   :members:
   :inherited-members: BaseSelection, Components

.. autoclass:: SelectDefaultValue

.. autoclass:: BaseSelection()


Overflow menus
--------------

.. autoclass:: OverflowMenu

.. autoclass:: OverflowMenuGroup

.. autoclass:: MenuActionItem


Layout and media
----------------

These components belong to Components V2. A message that has one of them cannot have ``content`` or embeds.

.. autoclass:: TextDisplay

.. autoclass:: Section

.. autoclass:: Thumbnail

.. autoclass:: MediaGallery

.. autoclass:: MediaGalleryItem

.. autoclass:: File
   :members:

.. autoclass:: Separator

.. autoclass:: Container
   :members:
   :exclude-members: accent_colour

.. autoclass:: Collapsible

.. autoclass:: CollapsibleItem

.. autoclass:: UnfurledMediaItem


Working with received components
--------------------------------


.. autofunction:: walk_components
.. autofunction:: component_children

.. autoclass:: Components()
   :members:
   :exclude-members: from_payload, to_all_dict

.. autoclass:: UnknownComponent
   :members:
