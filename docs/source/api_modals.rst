Modals
======

.. currentmodule:: discord.ext.interaction

A modal is a window with inputs. :meth:`ApplicationContext.modal` and :meth:`ComponentsContext.modal` open one.
Besides the inputs on this page, a :class:`Label` can hold every select menu of :doc:`api_components`.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Input
     - What the submitted input has
   * - :class:`TextInput`
     - ``value``, a string
   * - :class:`RadioGroup`
     - ``value``, the value of the picked option or ``None``
   * - :class:`CheckboxGroup`
     - ``values``, the values of the checked options
   * - :class:`Checkbox`
     - ``value``, ``True`` or ``False``
   * - :class:`FileUpload`
     - ``values``, the IDs of the files. The files are in :attr:`ModalSubmitContext.file_uploads`.
   * - :class:`ColorPicker`
     - ``value``, a :class:`discord.Colour` or ``None``
   * - A select menu
     - ``values``. The objects come from :meth:`ModalSubmitContext.get_resolved_values`.

Receiving modals
----------------


.. autofunction:: detect_modal

.. autoclass:: DetectModal()


Label
-----

.. autoclass:: Label


Inputs
------

.. autoclass:: TextInput

.. autoclass:: RadioGroup

.. autoclass:: RadioGroupOption

.. autoclass:: CheckboxGroup

.. autoclass:: CheckboxGroupOption

.. autoclass:: Checkbox

.. autoclass:: FileUpload

.. autoclass:: ColorPicker
