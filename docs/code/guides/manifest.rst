Manifest format
===============

The ``okf-base.yaml`` manifest declares the conventions of the documentary base.

Structure
---------

.. code-block:: yaml

   okf_version: "0.2"

   base:
     name: My Base
     roots:
       - path: docs/
     reserved_files:
       index: index.md
       log: log.md
     link_resolution:
       external_refs:
         - Wikipedia

   profile:
     defaults:
       required: [type, title]
       optional: [tags]
     types:
       concept:
         optional: [status]
         status_values: [draft, validated, archived]
       reference: {}
     date_fields: [created, updated]

   hygiene:
     broken_links: warn
     split_candidates: warn
     reserved_files: error
     unknown_fields: off
     okf_v02_shapes: warn
     legacy_forms: off
     stale_content: off

Sections
--------

**base** (required)
   Base roots, reserved files, external references.

**profile** (optional)
   Concept types with their required/optional fields. Any property may
   declare a controlled vocabulary via a ``<prop>_values`` key (e.g.
   ``status_values`` for a ``status`` property); this only constrains the
   value when the property is present, independently of whether it is
   required or optional.

   An optional ``defaults`` block takes the same keys as a type (except
   ``aliases``) and applies to every concept. A declared type adds to it:
   ``required`` and ``optional`` are combined, and a type's
   ``<prop>_values`` replaces the default list for that property. A field
   the defaults require cannot be made optional by a type. A concept whose
   ``type`` is not declared still raises ``F101``, and is checked against the
   defaults alone. A base where every page shares one header can declare
   ``defaults`` and no ``types`` at all: any ``type`` is then accepted.

**hygiene** (optional)
   Control levels for each rule family: ``off`` | ``warn`` | ``error``.
