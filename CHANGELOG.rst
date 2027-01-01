=========
Changelog
=========

2.5.3 (2027-01-01)
==================

* fix: The lists of collection comments, request comments and a collection's
  moderation requests could be made to include those of other users'
  collections by repeating the filter parameter in the URL: the permission
  check only looked at the last value, while the list showed the entries for
  all of them. A repeated filter parameter is now refused, and the lists are
  limited to the collection or moderation request the permission check was
  made for (reported by RXCommit).


2.5.2 (2026-12-30)
==================

* fix: Allow deleting versions and their related moderation requests, form
  submissions and comments when ``DJANGOCMS_VERSIONING_ALLOW_DELETING_VERSIONS``
  is enabled and the user has the corresponding delete permissions (#423).
  Fix rendering form submissions on the deletion confirmation page.
* fix: Only participants of a moderation (the collection author and its
  reviewers) can add comments, and only under their own name. Comments can
  only be changed by their author.
* fix: The approve and rework confirmation pages are only shown to participants
  of the moderation.
* fix: Adding content to a moderation collection requires change permission
  for that content. The contents of other users' collections are no longer
  listed when adding items.
* fix: "Remove selected" only removes moderation requests of the collection
  it is called for; a collection author can no longer remove the requests of
  other users' collections. The change, delete and history views of single
  moderation request tree nodes are disabled.
* fix: The list of a collection's moderation requests is only shown to
  participants of the moderation and to superusers.
* fix: Nested content is only added to a moderation collection along with its
  page if the collection's author has change permission for it.
* fix: Moderation requests can only be approved or sent for rework while they
  are active and their collection is in review. Approving a request of a
  cancelled collection re-activated it with the approvals given before the
  cancellation, so that content changed in between could be published without
  a full review. Cancelling a collection now also discards the approvals
  given so far, and versions cannot be published or unpublished through a
  cancelled collection (reported by Vasilii Rozhnikov).


2.5.1 (2026-10-10)
==================

* fix: use the correct plural translation for "collection" by @fholfelder in https://github.com/django-cms/djangocms-moderation/pull/408
* fix: Apply security hardening fixes by @fsbraun in https://github.com/django-cms/djangocms-moderation/pull/395
* fix: email admin url contained wrong param by @fsbraun in https://github.com/django-cms/djangocms-moderation/pull/410
* fix: Send multipart email notifications (#412) by @florianschieder in https://github.com/django-cms/djangocms-moderation/pull/413

**New Contributors**
* @florianschieder made their first contribution in https://github.com/django-cms/djangocms-moderation/pull/413

2.5.0 (2026-08-28)
==================

* feat: The moderation request tree now follows the ``CMS_TREE_BACKEND``
  setting. django CMS 5.0.10 and 5.1.1 introduced ``cms.utils.mptree``, a
  dependency free implementation of the ``MP_Node`` API; setting
  ``CMS_TREE_BACKEND = "mptree"`` makes ``ModerationRequestTreeNode`` use it
  instead of ``django-treebeard``, just like the page tree. Older django CMS
  versions keep using treebeard.
* feat: ``ModerationRequestTreeNode`` gained a ``parent`` foreign key, which the
  CMS core tree backend treats as the source of truth. Migration ``0021``
  backfills it from the existing materialised paths, so switching backends needs
  no further data migration. Under treebeard the model keeps the field in step
  itself, and ``ModerationRequestTreeNode.fix_tree()`` re-derives it.
* feat: The moderation requests changelist no longer builds on treebeard's
  ``TreeAdmin``. It is a plain ``ModelAdmin`` ordered by ``path``, indenting
  each row by its depth, which renders the same nesting without treebeard's
  admin templates, templatetags and JavaScript. The tree is presentational
  there, so the drag & drop reordering the JavaScript offered -- inert on this
  changelist, which is always filtered by collection -- is gone with it.
* feat: Add an opt-in moderated **unpublish** flow. With
  ``CMS_MODERATION_ENABLE_UNPUBLISHING = True``, published content can be
  routed through the same review workflow to be unpublished, and the direct
  unpublish link is removed from moderated content (#165). Disabled by default
  (#161)
* feat: Finalising an unpublish collection additionally enforces
  djangocms-versioning's own unpublish checks: the collection author needs the
  versioning permission to unpublish the content model, and, with
  ``DJANGOCMS_VERSIONING_LOCK_VERSIONS`` enabled, a draft locked by someone
  else blocks it. Moderation approval alone is not sufficient. Requests that
  fail these checks are now reported with the reason instead of being counted
  as successfully unpublished. Note that publishing a collection does not apply
  the equivalent versioning permission check
* fix: removed the hardcoded "en" language when generating the moderation link
  and pass the admins language
* feat: The "Submit for moderation" / "Submit for unpublishing" links in the
  version changelist are now rendered as icon buttons (Bootstrap Icons
  ``send-check`` and ``send-dash``, bundled as inline SVG), matching the other
  admin actions. The wording is kept as the button's tooltip (#242)

2.4.0 (2026-07-06)
==================
* feat: When approving moderation requests in bulk, the user now gets clear
  per-reason feedback for requests that were not approved (no permission,
  already approved, already actioned by you or your team, or rejected) instead
  of a silent "0 requests approved" message by @fsbraun in https://github.com/django-cms/djangocms-moderation/pull/158
* feat: Add Arabic (ar), Bengali (bn), Finnish (fi), Hindi (hi), Indonesian (id),
  Korean (ko), Russian (ru), Albanian (sq), Vietnamese (vi), Simplified Chinese
  (zh_CN) and Traditional Chinese (zh_TW) translations
* fix: Collection and request comments are no longer disclosed in the admin
  changelist/changeform to staff users who are not participants of the
  collection. The comment admins now enforce the
  ``user_can_view_comments`` gate (author or assigned moderator) instead of
  relying only on Django's model-level ``view`` permission, closing an
  authorization asymmetry between the read and write paths (reported by Ta Duc Thien)
* fix: Support django-treebeard >= 4.8, whose rewritten admin tree changed the
  ``result_tree`` template tag signature. The moderation request changelist now
  works with both treebeard < 4.8 and >= 4.8 by @fsbraun in https://github.com/django-cms/djangocms-moderation/pull/336
* fix: Workflows without required steps errored out by @fsbraun in https://github.com/django-cms/djangocms-moderation/pull/372


**Full Changelog**: https://github.com/django-cms/djangocms-moderation/compare/2.3.0...2.4.0

2.3.0 (2026-06-13)
==================

* feat: django CMS 5.1 support; drop django CMS 4.0 support
* docs: Restructure the documentation along the Diátaxis framework: new
  step-by-step tutorial with screenshots, how-to guides (installation,
  moderating custom models, notifications, compliance numbers, state
  repair), full settings and ``cms_config`` reference, and reworked
  explanation pages
* feat: django CMS 5.1 support; drop django CMS 4.0 support
* fix: Replace deprecated ``PlaceholderField`` with ``PlaceholderRelationField``
  on ``ConfirmationPage`` (includes a data migration that re-links existing
  confirmation page placeholders)

2.2.3 (2025-08-06)
==================

* fix: Add missing migrations and test for migration completeness by @fsbraun in https://github.com/django-cms/djangocms-moderation/pull/313
* fix: Make version dynamic in pyproject.toml by @fsbraun in https://github.com/django-cms/djangocms-moderation/pull/314
* build: Add a description for pypi by @marksweb in https://github.com/django-cms/djangocms-moderation/pull/302

2.2.2 (2024-11-07)
==================
* fix: Add data-popup attr to a tag in burger menu item  (#291)
* fix: Replace SortableAdminMixin by SortableAdminBase for WorkflowAdmin (#279)
* fix: Restore "In Collection" button in the toolbar (#286)
* fix: Update README.rst and add overview of settings
* fix: Update check framework to not allow publishing for moderated models (#282)

2.2.1 (2024-07-02)
==================
* feat: Add multi select and add to moderation in admin for moderated_models

2.2.0 (2024-05-16)
==================
* Python 3.8, 3.9 support removed
* Python 3.10, 3.11 and 3.12 support added
* Django 2.2 support removed
* Django 4.2 support added
* fix: Treebeard support improved by inheriting a treebeard template

2.1.6 (2022-09-07)
==================
* fix: Language max_length too short for certain language codes

2.1.5 (2022-07-11)
==================
* fix: Broken markup in the ModerationCollection changelist view, and missing attributes in the burger menu

2.1.4 (2022-07-08)
==================
* fix: Broken markup and js scripts in the ModerationRequest changelist views

2.1.3 (2022-06-24)
==================
* fix: Retain classes which define whether a link should open in a modal or not

2.1.2 (2022-06-24)
==================
* fix: Alter burger menu js to prioritise injected static url

2.1.1 (2022-06-24)
==================
* fix: Updated moderation_request_change_list to pass static url for svg asset in burger menu

2.1.0 (2022-06-23)
==================
* feat: Added burgermenu for ModerationRequestTreeAdmin icons
* fix: Avoid errors thrown when nested plugins are M2M fields
* fix: Add to collection should automatically add deeply nested draft versioned objects #205
* fix: Refactor flawed add to collection XSS redirect sanitisation added in 1.0.26

2.0.0 (2022-01-18)
===================
* Python 3.8, 3.9 support added
* Django 3.0, 3.1 and 3.2 support added
* Python 3.5 and 3.6 support removed
* Django 1.11 support removed

1.0.28 (2021-10-18)
===================
* Configuration options added to the cms_config to allow a third party to add fields and actions to the Moderation Request Changelist admin view.
* Flake8 code formatting error fixes

1.0.27 (2021-03-10)
===================
* Wrapped the publish view logic in a transaction to prevent inconsistent ModerationRequest states in the future.
* Added a new management command: "moderation_fix_states" to repair any ModerationRequests left in an inconsistent state where the the is_active state is True, the ModerationRequest version object is published, and the collection is Archived.
