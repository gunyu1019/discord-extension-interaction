Modals
======

.. currentmodule:: discord.ext.interaction

A modal is a dialog with input components. It is opened with :meth:`ApplicationContext.modal` or :meth:`ComponentsContext.modal`. In addition to the inputs on this page, a :class:`Label` can contain the select menus of :doc:`api_components`.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Component
     - Submitted value
   * - :class:`TextInput`
     - ``value`` (string)
   * - :class:`RadioGroup`
     - ``value`` (value of the selected option, or ``None``)
   * - :class:`CheckboxGroup`
     - ``values`` (values of the selected options)
   * - :class:`Checkbox`
     - ``value`` (``True`` or ``False``)
   * - :class:`FileUpload`
     - ``values`` (IDs of the files). The files are available as :attr:`ModalSubmitContext.file_uploads`.
   * - :class:`ColorPicker`
     - ``value`` (:class:`discord.Colour` or ``None``)
   * - Select menus
     - ``values``. The objects are available with :meth:`ModalSubmitContext.get_resolved_values`.

Handling modals
---------------


.. autofunction:: detect_modal

.. autoclass:: DetectModal()


Label
-----

.. autoclass:: Label


Input components
----------------

.. autoclass:: TextInput

.. autoclass:: RadioGroup

.. autoclass:: RadioGroupOption

.. autoclass:: CheckboxGroup

.. autoclass:: CheckboxGroupOption

.. autoclass:: Checkbox

.. autoclass:: FileUpload

.. autoclass:: ColorPicker
