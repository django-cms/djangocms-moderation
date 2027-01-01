from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.urls import reverse

from cms.test_utils.testcases import CMSTestCase

from djangocms_versioning.constants import PUBLISHED
from djangocms_versioning.models import Version
from djangocms_versioning.test_utils.factories import PageVersionFactory

from djangocms_moderation import constants
from djangocms_moderation.models import (
    CollectionComment,
    ModerationCollection,
    ModerationRequest,
    ModerationRequestTreeNode,
    RequestComment,
    Role,
    Workflow,
)

from .utils.factories import (
    PlaceholderFactory,
    PollPluginFactory,
    PollVersionFactory,
)


def create_staff_user(username, *codenames):
    user = User.objects.create_user(username=username, password=username, is_staff=True)
    user.user_permissions.set(Permission.objects.filter(codename__in=codenames))
    return user


class BasePermissionTestCase(CMSTestCase):
    """
    A collection in review, its author, its reviewer and an outsider: a staff
    user who holds the model permissions but takes no part in the moderation.
    """

    outsider_permissions = ()

    @classmethod
    def setUpTestData(cls):
        comment_permissions = (
            "add_collectioncomment",
            "change_collectioncomment",
            "add_requestcomment",
            "change_requestcomment",
        )
        cls.author = create_staff_user("author", *comment_permissions)
        cls.reviewer = create_staff_user("reviewer", *comment_permissions)
        cls.outsider = create_staff_user("outsider", *cls.outsider_permissions)

        cls.workflow = Workflow.objects.create(name="Workflow", is_default=True)
        role = Role.objects.create(name="Reviewer", user=cls.reviewer)
        cls.workflow.steps.create(role=role, is_required=True, order=1)

        cls.version = PageVersionFactory(created_by=cls.author)
        cls.collection = ModerationCollection.objects.create(
            author=cls.author,
            name="Private collection",
            workflow=cls.workflow,
            status=constants.IN_REVIEW,
        )
        cls.moderation_request = ModerationRequest.objects.create(
            version=cls.version,
            collection=cls.collection,
            author=cls.author,
            language="en",
        )
        cls.node = ModerationRequestTreeNode.add_root(
            moderation_request=cls.moderation_request
        )
        cls.moderation_request.actions.create(
            by_user=cls.author, action=constants.ACTION_STARTED
        )


class CollectionCommentPermissionTestCase(BasePermissionTestCase):
    outsider_permissions = ("add_collectioncomment", "change_collectioncomment")

    def setUp(self):
        self.add_url = "{}?_changelist_filters=collection__id__exact%3D{}".format(
            reverse("admin:djangocms_moderation_collectioncomment_add"),
            self.collection.pk,
        )

    def _post_data(self, **kwargs):
        data = {
            "collection": self.collection.pk,
            "message": "A comment",
            "author": self.client.session["_auth_user_id"],
        }
        data.update(kwargs)
        return data

    def test_outsider_cannot_open_add_form(self):
        self.client.force_login(self.outsider)

        response = self.client.get(self.add_url)

        self.assertEqual(response.status_code, 403)

    def test_outsider_cannot_add_comment(self):
        self.client.force_login(self.outsider)

        response = self.client.post(self.add_url, self._post_data())

        self.assertEqual(response.status_code, 403)
        self.assertFalse(CollectionComment.objects.exists())

    def test_add_view_requires_existing_collection(self):
        self.client.force_login(self.reviewer)
        url = reverse("admin:djangocms_moderation_collectioncomment_add")

        for filters in ("", "?_changelist_filters=collection__id__exact%3D0",
                        "?_changelist_filters=collection__id__exact%3Daaa"):
            with self.subTest(filters=filters):
                self.assertEqual(self.client.get(url + filters).status_code, 404)

    def test_participants_can_add_comment(self):
        for user in (self.author, self.reviewer):
            with self.subTest(user=user.username):
                self.client.force_login(user)

                self.assertEqual(self.client.get(self.add_url).status_code, 200)
                response = self.client.post(self.add_url, self._post_data())

                self.assertEqual(response.status_code, 302)
                comment = CollectionComment.objects.latest("pk")
                self.assertEqual(comment.author, user)
                self.assertEqual(comment.collection, self.collection)

    def test_posted_author_is_ignored(self):
        self.client.force_login(self.reviewer)

        response = self.client.post(
            self.add_url, self._post_data(author=self.author.pk)
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(CollectionComment.objects.get().author, self.reviewer)

    def test_posted_collection_is_ignored(self):
        other_collection = ModerationCollection.objects.create(
            author=self.outsider, name="Other collection", workflow=self.workflow
        )
        self.client.force_login(self.reviewer)

        response = self.client.post(
            self.add_url, self._post_data(collection=other_collection.pk)
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(CollectionComment.objects.get().collection, self.collection)

    def test_comment_cannot_be_moved_or_reattributed_on_change(self):
        other_collection = ModerationCollection.objects.create(
            author=self.outsider, name="Other collection", workflow=self.workflow
        )
        comment = CollectionComment.objects.create(
            collection=self.collection, author=self.reviewer, message="Original"
        )
        self.client.force_login(self.reviewer)
        url = "{}?_changelist_filters=collection__id__exact%3D{}".format(
            reverse(
                "admin:djangocms_moderation_collectioncomment_change", args=(comment.pk,)
            ),
            self.collection.pk,
        )

        response = self.client.post(
            url,
            {
                "collection": other_collection.pk,
                "message": "Edited",
                "author": self.author.pk,
            },
        )

        self.assertEqual(response.status_code, 302)
        comment.refresh_from_db()
        self.assertEqual(comment.message, "Edited")
        self.assertEqual(comment.author, self.reviewer)
        self.assertEqual(comment.collection, self.collection)

    def test_participant_cannot_change_somebody_elses_comment(self):
        comment = CollectionComment.objects.create(
            collection=self.collection, author=self.author, message="Original"
        )
        self.client.force_login(self.reviewer)
        url = "{}?_changelist_filters=collection__id__exact%3D{}".format(
            reverse(
                "admin:djangocms_moderation_collectioncomment_change", args=(comment.pk,)
            ),
            self.collection.pk,
        )

        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post(
            url, self._post_data(message="Edited", author=self.author.pk)
        )

        self.assertEqual(response.status_code, 403)
        comment.refresh_from_db()
        self.assertEqual(comment.message, "Original")


class RequestCommentPermissionTestCase(BasePermissionTestCase):
    outsider_permissions = ("add_requestcomment", "change_requestcomment")

    def setUp(self):
        self.add_url = "{}?_changelist_filters=moderation_request__id__exact%3D{}".format(
            reverse("admin:djangocms_moderation_requestcomment_add"),
            self.moderation_request.pk,
        )

    def _post_data(self, **kwargs):
        data = {
            "moderation_request": self.moderation_request.pk,
            "message": "A comment",
            "author": self.client.session["_auth_user_id"],
        }
        data.update(kwargs)
        return data

    def test_outsider_cannot_open_add_form(self):
        self.client.force_login(self.outsider)

        response = self.client.get(self.add_url)

        self.assertEqual(response.status_code, 403)

    def test_outsider_cannot_add_comment(self):
        self.client.force_login(self.outsider)

        response = self.client.post(self.add_url, self._post_data())

        self.assertEqual(response.status_code, 403)
        self.assertFalse(RequestComment.objects.exists())

    def test_add_view_requires_existing_moderation_request(self):
        self.client.force_login(self.reviewer)
        url = reverse("admin:djangocms_moderation_requestcomment_add")

        for filters in ("", "?_changelist_filters=moderation_request__id__exact%3D0",
                        "?_changelist_filters=moderation_request__id__exact%3Daaa"):
            with self.subTest(filters=filters):
                self.assertEqual(self.client.get(url + filters).status_code, 404)

    def test_participants_can_add_comment(self):
        for user in (self.author, self.reviewer):
            with self.subTest(user=user.username):
                self.client.force_login(user)

                self.assertEqual(self.client.get(self.add_url).status_code, 200)
                response = self.client.post(self.add_url, self._post_data())

                self.assertEqual(response.status_code, 302)
                comment = RequestComment.objects.latest("pk")
                self.assertEqual(comment.author, user)
                self.assertEqual(comment.moderation_request, self.moderation_request)

    def test_posted_author_and_moderation_request_are_ignored(self):
        other_request = ModerationRequest.objects.create(
            version=PageVersionFactory(created_by=self.outsider),
            collection=ModerationCollection.objects.create(
                author=self.outsider, name="Other collection", workflow=self.workflow
            ),
            author=self.outsider,
            language="en",
        )
        self.client.force_login(self.reviewer)

        response = self.client.post(
            self.add_url,
            self._post_data(author=self.author.pk, moderation_request=other_request.pk),
        )

        self.assertEqual(response.status_code, 302)
        comment = RequestComment.objects.get()
        self.assertEqual(comment.author, self.reviewer)
        self.assertEqual(comment.moderation_request, self.moderation_request)

    def test_participant_cannot_change_somebody_elses_comment(self):
        comment = RequestComment.objects.create(
            moderation_request=self.moderation_request,
            author=self.author,
            message="Original",
        )
        self.client.force_login(self.reviewer)
        url = "{}?_changelist_filters=moderation_request__id__exact%3D{}".format(
            reverse(
                "admin:djangocms_moderation_requestcomment_change", args=(comment.pk,)
            ),
            self.moderation_request.pk,
        )

        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post(
            url, self._post_data(message="Edited", author=self.author.pk)
        )

        self.assertEqual(response.status_code, 403)
        comment.refresh_from_db()
        self.assertEqual(comment.message, "Original")


class ConfirmationPagePermissionTestCase(BasePermissionTestCase):
    def _url(self, name):
        return "{}?ids={}&collection_id={}".format(
            reverse(f"admin:djangocms_moderation_moderationrequest_{name}"),
            self.node.pk,
            self.collection.pk,
        )

    def test_outsider_cannot_see_confirmation_pages(self):
        self.client.force_login(self.outsider)

        for name in ("approve", "rework", "resubmit", "publish"):
            with self.subTest(view=name):
                self.assertEqual(self.client.get(self._url(name)).status_code, 403)
                self.assertEqual(self.client.post(self._url(name)).status_code, 403)

        self.assertFalse(
            self.moderation_request.actions.exclude(
                action=constants.ACTION_STARTED
            ).exists()
        )

    def test_participants_can_see_approve_and_rework_confirmation_pages(self):
        for user in (self.author, self.reviewer):
            self.client.force_login(user)
            for name in ("approve", "rework"):
                with self.subTest(user=user.username, view=name):
                    response = self.client.get(self._url(name))

                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(
                        response.context["queryset"], [self.moderation_request]
                    )

    def test_reviewer_can_still_approve(self):
        self.client.force_login(self.reviewer)

        response = self.client.post(self._url("approve"))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.moderation_request.is_approved())


class AddItemsToCollectionPermissionTestCase(BasePermissionTestCase):
    outsider_permissions = ("add_moderationcollection",)

    def setUp(self):
        self.url = reverse("admin:cms_moderation_items_to_collection")

    def _unlocked_draft(self, user):
        version = PageVersionFactory(created_by=user)
        # Whether or not DJANGOCMS_VERSIONING_LOCK_VERSIONS is set, the
        # version lock must not be the only thing protecting a draft.
        version.locked_by = None
        version.save()
        return version

    def _add(self, user, version, collection, action=constants.COLLECTION_PUBLISH):
        self.client.force_login(user)
        return self.client.post(
            f"{self.url}?version_ids={version.pk}&action={action}",
            {"collection": collection.pk, "versions": [version.pk], "action": action},
        )

    def test_cannot_add_content_without_change_permission(self):
        version = self._unlocked_draft(self.author)
        collection = ModerationCollection.objects.create(
            author=self.outsider, name="Outsider's collection", workflow=self.workflow
        )

        response = self._add(self.outsider, version, collection)

        self.assertEqual(response.status_code, 200)
        self.assertIn("versions", response.context["form"].errors)
        self.assertFalse(collection.moderation_requests.exists())
        # The draft is still free to be worked on by those allowed to change
        # it (the author is a staff user without page permissions, which newer
        # djangocms-versioning releases check here, too)
        version.check_modify(self.get_superuser())

    def test_can_add_content_with_change_permission(self):
        version = self._unlocked_draft(self.author)
        editor = self.get_superuser()
        collection = ModerationCollection.objects.create(
            author=editor, name="Editor's collection", workflow=self.workflow
        )

        self._add(editor, version, collection)

        self.assertEqual(
            list(collection.moderation_requests.values_list("version", flat=True)),
            [version.pk],
        )

    @patch("djangocms_moderation.conf.ENABLE_UNPUBLISHING", True)
    def test_cannot_add_published_content_without_change_permission(self):
        version = PageVersionFactory(created_by=self.author, state=PUBLISHED)
        collection = ModerationCollection.objects.create(
            author=self.outsider,
            name="Outsider's collection",
            workflow=self.workflow,
            action=constants.COLLECTION_UNPUBLISH,
        )

        response = self._add(
            self.outsider, version, collection, action=constants.COLLECTION_UNPUBLISH
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("versions", response.context["form"].errors)
        self.assertFalse(collection.moderation_requests.exists())

    def test_contents_of_somebody_elses_collection_are_not_listed(self):
        url = f"{self.url}?collection_id={self.collection.pk}"

        for user in (self.outsider, self.reviewer):
            with self.subTest(user=user.username):
                self.client.force_login(user)

                response = self.client.get(url)

                self.assertEqual(response.status_code, 200)
                self.assertEqual(list(response.context["moderation_requests"]), [])

    def test_contents_of_own_collection_are_listed(self):
        self.client.force_login(self.author)

        response = self.client.get(f"{self.url}?collection_id={self.collection.pk}")

        self.assertEqual(
            list(response.context["moderation_requests"]), [self.moderation_request]
        )


class TreeNodePermissionTestCase(BasePermissionTestCase):
    """
    The outsider holds every tree node permission and authors a collection of
    their own, just like any other author. That must not give them a say over
    the requests of somebody else's collection.
    """

    outsider_permissions = (
        "view_moderationrequesttreenode",
        "change_moderationrequesttreenode",
        "delete_moderationrequesttreenode",
    )

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.author.user_permissions.add(
            *Permission.objects.filter(codename__in=cls.outsider_permissions)
        )
        cls.own_collection = ModerationCollection.objects.create(
            author=cls.outsider, name="Outsider's collection", workflow=cls.workflow
        )
        cls.own_moderation_request = ModerationRequest.objects.create(
            version=PageVersionFactory(created_by=cls.outsider),
            collection=cls.own_collection,
            author=cls.outsider,
            language="en",
        )
        cls.own_node = ModerationRequestTreeNode.add_root(
            moderation_request=cls.own_moderation_request
        )

    def _delete_selected_url(self, collection, *nodes):
        return "{}?ids={}&collection_id={}".format(
            reverse("admin:djangocms_moderation_moderationrequesttreenode_delete"),
            ",".join(str(node.pk) for node in nodes),
            collection.pk,
        )

    def test_cannot_remove_requests_of_somebody_elses_collection(self):
        self.client.force_login(self.outsider)

        response = self.client.post(
            self._delete_selected_url(self.collection, self.node)
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(
            ModerationRequest.objects.filter(pk=self.moderation_request.pk).exists()
        )

    def test_cannot_remove_foreign_requests_through_own_collection(self):
        self.client.force_login(self.outsider)
        url = self._delete_selected_url(self.own_collection, self.node)

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(response.context["queryset"], [])

        response = self.client.post(url)

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            ModerationRequest.objects.filter(pk=self.moderation_request.pk).exists()
        )
        self.assertTrue(
            ModerationRequestTreeNode.objects.filter(pk=self.node.pk).exists()
        )

    def test_only_own_requests_are_removed_from_a_mixed_selection(self):
        self.client.force_login(self.outsider)

        response = self.client.post(
            self._delete_selected_url(self.own_collection, self.own_node, self.node)
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            ModerationRequest.objects.filter(pk=self.own_moderation_request.pk).exists()
        )
        self.assertTrue(
            ModerationRequest.objects.filter(pk=self.moderation_request.pk).exists()
        )

    def test_author_can_still_remove_own_requests(self):
        self.client.force_login(self.author)

        response = self.client.post(
            self._delete_selected_url(self.collection, self.node)
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            ModerationRequest.objects.filter(pk=self.moderation_request.pk).exists()
        )

    def test_remove_selected_requires_existing_collection(self):
        self.client.force_login(self.outsider)
        url = reverse("admin:djangocms_moderation_moderationrequesttreenode_delete")

        for query in ("", "&collection_id=", "&collection_id=x", "&collection_id=0"):
            with self.subTest(query=query):
                response = self.client.post(f"{url}?ids={self.node.pk}{query}")

                self.assertEqual(response.status_code, 404)

    def test_single_tree_node_views_are_disabled(self):
        """Not even the author gets to change, delete or inspect a node."""
        info = "djangocms_moderation", "moderationrequesttreenode"
        urls = [
            reverse("admin:{}_{}_change".format(*info), args=(self.node.pk,)),
            reverse("admin:{}_{}_delete".format(*info), args=(self.node.pk,)),
            reverse("admin:{}_{}_history".format(*info), args=(self.node.pk,)),
        ]

        for user in (self.outsider, self.author):
            self.client.force_login(user)
            for url in urls:
                with self.subTest(user=user.username, url=url):
                    self.assertEqual(self.client.get(url).status_code, 403)
                    self.assertEqual(
                        self.client.post(
                            url,
                            {
                                "post": "yes",
                                "moderation_request": self.own_moderation_request.pk,
                            },
                        ).status_code,
                        403,
                    )

        self.node.refresh_from_db()
        self.assertEqual(self.node.moderation_request, self.moderation_request)


class RequestListPermissionTestCase(BasePermissionTestCase):
    outsider_permissions = (
        "view_moderationrequesttreenode",
        "change_moderationrequesttreenode",
        "delete_moderationrequesttreenode",
    )

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        permissions = Permission.objects.filter(codename__in=cls.outsider_permissions)
        cls.author.user_permissions.add(*permissions)
        cls.reviewer.user_permissions.add(*permissions)

    def setUp(self):
        self.url = "{}?moderation_request__collection__id={}".format(
            reverse("admin:djangocms_moderation_moderationrequesttreenode_changelist"),
            self.collection.pk,
        )

    def test_outsider_cannot_list_requests_of_a_collection(self):
        self.client.force_login(self.outsider)

        self.assertEqual(self.client.get(self.url).status_code, 403)
        # ... nor run a bulk action on them
        response = self.client.post(
            self.url, {"action": "remove_selected", "_selected_action": [self.node.pk]}
        )
        self.assertEqual(response.status_code, 403)

    def test_participants_and_superusers_can_list_requests(self):
        for user in (self.author, self.reviewer, self.get_superuser()):
            self.client.force_login(user)
            with self.subTest(user=user.username):
                response = self.client.get(self.url)

                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    [node.pk for node in response.context["cl"].result_list],
                    [self.node.pk],
                )

    def test_malformed_ids_are_ignored(self):
        """Not everything ``str.isdigit`` accepts is a number to ``int``."""
        ids = f"²,x,,{self.node.pk}"
        self.client.force_login(self.author)

        for name in (
            "moderationrequest_approve",
            "moderationrequest_rework",
            "moderationrequesttreenode_delete",
        ):
            with self.subTest(view=name):
                response = self.client.get(
                    "{}?ids={}&collection_id={}".format(
                        reverse(f"admin:djangocms_moderation_{name}"),
                        ids,
                        self.collection.pk,
                    )
                )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    list(response.context["queryset"]), [self.moderation_request]
                )


class NestedContentPermissionTestCase(BasePermissionTestCase):
    """
    Adding a page to a collection takes the moderated content nested in it
    along. That must not be a way around the change permission.
    """

    def setUp(self):
        self.editor = create_staff_user("editor")
        self.own_collection = ModerationCollection.objects.create(
            author=self.editor, name="Editor's collection", workflow=self.workflow
        )
        self.page_version = PageVersionFactory(created_by=self.editor)
        self.poll_version = PollVersionFactory(
            created_by=self.author,
            content__language=self.page_version.content.language,
        )
        PollPluginFactory(
            placeholder=PlaceholderFactory(source=self.page_version.content),
            poll=self.poll_version.content.poll,
        )
        # Whether or not DJANGOCMS_VERSIONING_LOCK_VERSIONS is set, the
        # version lock must not be the only thing protecting a draft.
        Version.objects.filter(
            pk__in=[self.page_version.pk, self.poll_version.pk]
        ).update(locked_by=None)

    def _add_page(self):
        return self.own_collection.add_version(
            self.page_version, include_children=True
        )

    def _versions_in_collection(self):
        return set(
            self.own_collection.moderation_requests.values_list("version", flat=True)
        )

    def test_nested_content_is_left_out_without_change_permission(self):
        _, added_items = self._add_page()

        self.assertEqual(added_items, 1)
        self.assertEqual(self._versions_in_collection(), {self.page_version.pk})

    def test_nested_content_is_added_with_change_permission(self):
        self.editor.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="moderatedpolls",
                codename="change_pollcontent",
            )
        )

        _, added_items = self._add_page()

        self.assertEqual(added_items, 2)
        self.assertEqual(
            self._versions_in_collection(),
            {self.page_version.pk, self.poll_version.pk},
        )


class RepeatedFilterParameterTestCase(BasePermissionTestCase):
    """
    Django's admin filters on all values of a repeated query parameter. Adding
    the id of a collection of one's own must not open up somebody else's.
    """

    outsider_permissions = (
        "view_collectioncomment",
        "view_requestcomment",
        "view_moderationrequest",
        "change_moderationrequest",
        "view_moderationrequesttreenode",
        "change_moderationrequesttreenode",
    )

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # The outsider takes part in a moderation of their own
        cls.own_collection = ModerationCollection.objects.create(
            author=cls.outsider,
            name="Own collection",
            workflow=cls.workflow,
            status=constants.IN_REVIEW,
        )
        cls.own_moderation_request = ModerationRequest.objects.create(
            version=PageVersionFactory(created_by=cls.outsider),
            collection=cls.own_collection,
            author=cls.outsider,
            language="en",
        )
        cls.own_node = ModerationRequestTreeNode.add_root(
            moderation_request=cls.own_moderation_request
        )
        cls.collection_comment = CollectionComment.objects.create(
            collection=cls.collection, author=cls.author, message="Private collection comment"
        )
        cls.own_collection_comment = CollectionComment.objects.create(
            collection=cls.own_collection, author=cls.outsider, message="Own collection comment"
        )
        cls.request_comment = RequestComment.objects.create(
            moderation_request=cls.moderation_request, author=cls.author, message="Private request comment"
        )
        cls.own_request_comment = RequestComment.objects.create(
            moderation_request=cls.own_moderation_request, author=cls.outsider, message="Own request comment"
        )
        # (url name, filter, somebody else's id, own id, own object listed)
        cls.changelists = (
            (
                "admin:djangocms_moderation_collectioncomment_changelist",
                "collection__id__exact",
                cls.collection.pk,
                cls.own_collection.pk,
                cls.own_collection_comment,
            ),
            (
                "admin:djangocms_moderation_requestcomment_changelist",
                "moderation_request__id__exact",
                cls.moderation_request.pk,
                cls.own_moderation_request.pk,
                cls.own_request_comment,
            ),
            (
                "admin:djangocms_moderation_moderationrequesttreenode_changelist",
                "moderation_request__collection__id",
                cls.collection.pk,
                cls.own_collection.pk,
                cls.own_node,
            ),
            (
                "admin:djangocms_moderation_moderationrequest_changelist",
                "moderation_request__collection__id",
                cls.collection.pk,
                cls.own_collection.pk,
                cls.own_node,
            ),
        )

    def setUp(self):
        self.client.force_login(self.outsider)

    def test_single_filter_value_still_works(self):
        for url_name, key, other_pk, own_pk, own_object in self.changelists:
            with self.subTest(url_name=url_name):
                url = reverse(url_name)

                self.assertEqual(self.client.get(f"{url}?{key}={other_pk}").status_code, 403)
                response = self.client.get(f"{url}?{key}={own_pk}")

                self.assertEqual(response.status_code, 200)
                self.assertEqual(list(response.context["cl"].result_list), [own_object])

    def test_repeated_filter_is_refused(self):
        for url_name, key, other_pk, own_pk, _ in self.changelists:
            url = reverse(url_name)
            for first, last in ((other_pk, own_pk), (own_pk, other_pk), (own_pk, own_pk)):
                with self.subTest(url_name=url_name, first=first, last=last):
                    response = self.client.get(f"{url}?{key}={first}&{key}={last}")

                    self.assertEqual(response.status_code, 403)

    def test_changelist_is_limited_to_the_checked_object(self):
        """Whatever Django makes of the filters: only the checked object's rows are listed."""
        for url_name, key, other_pk, own_pk, own_object in self.changelists:
            with self.subTest(url_name=url_name):
                url = reverse(url_name)
                # Simulates a filter value getting past the permission check
                with patch(
                    "djangocms_moderation.admin._get_single_filter_value",
                    return_value=str(own_pk),
                ):
                    response = self.client.get(f"{url}?{key}={other_pk}&{key}={own_pk}")

                self.assertEqual(response.status_code, 200)
                self.assertEqual(list(response.context["cl"].result_list), [own_object])
