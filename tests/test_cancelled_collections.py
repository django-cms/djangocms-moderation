from django.contrib.auth.models import User

from cms.test_utils.testcases import CMSTestCase
from cms.utils.urlutils import admin_reverse

from djangocms_versioning.constants import DRAFT
from djangocms_versioning.models import Version
from djangocms_versioning.test_utils.factories import PageVersionFactory

from djangocms_moderation import constants
from djangocms_moderation.admin_actions import post_bulk_actions
from djangocms_moderation.models import (
    ModerationCollection,
    ModerationRequest,
    Role,
    Workflow,
)

from .utils.factories import RootModerationRequestTreeNodeFactory


class CancelledCollectionTestCase(CMSTestCase):
    """
    A cancelled moderation request must stay cancelled: nobody can approve or
    reject it, approvals given before the cancellation do not count any more,
    and its version cannot be published through the collection.
    """

    def setUp(self):
        self.author = User.objects.create_superuser("author", "author@example.com", "author")
        self.reviewer1 = User.objects.create_user("reviewer1", is_staff=True)
        self.reviewer2 = User.objects.create_user("reviewer2", is_staff=True)
        self.workflow = Workflow.objects.create(name="Two steps", is_default=True)
        self.step1 = self.workflow.steps.create(
            role=Role.objects.create(name="Role 1", user=self.reviewer1), is_required=True, order=1
        )
        self.step2 = self.workflow.steps.create(
            role=Role.objects.create(name="Role 2", user=self.reviewer2), is_required=True, order=2
        )
        self.collection = ModerationCollection.objects.create(
            author=self.author, name="Collection", workflow=self.workflow, status=constants.IN_REVIEW
        )
        self.version = PageVersionFactory(created_by=self.author)
        self.moderation_request = ModerationRequest.objects.create(
            version=self.version,
            language="en",
            collection=self.collection,
            is_active=True,
            author=self.author,
        )
        self.moderation_request.actions.create(by_user=self.author, action=constants.ACTION_STARTED)
        node = RootModerationRequestTreeNodeFactory(moderation_request=self.moderation_request)

        query = f"?collection_id={self.collection.pk}&ids={node.pk}"
        self.approve_url = admin_reverse("djangocms_moderation_moderationrequest_approve") + query
        self.rework_url = admin_reverse("djangocms_moderation_moderationrequest_rework") + query
        self.publish_url = admin_reverse("djangocms_moderation_moderationrequest_publish") + query

    def _reload(self):
        self.collection.refresh_from_db()
        # Also drops the cached collection of the moderation request
        self.moderation_request = ModerationRequest.objects.get(pk=self.moderation_request.pk)

    def _approve_step1_and_cancel(self):
        self.moderation_request.update_status(constants.ACTION_APPROVED, by_user=self.reviewer1)
        self.collection.cancel(self.author)
        self._reload()

    def _assert_still_cancelled(self):
        self._reload()
        self.assertEqual(self.collection.status, constants.CANCELLED)
        self.assertFalse(self.moderation_request.is_active)
        self.assertFalse(self.moderation_request.is_approved())
        self.assertEqual(
            self.moderation_request.get_last_action().action, constants.ACTION_CANCELLED
        )
        self.assertEqual(Version.objects.get(pk=self.version.pk).state, DRAFT)

    def test_cancel_archives_approvals(self):
        self._approve_step1_and_cancel()

        self.assertFalse(
            self.moderation_request.actions.filter(
                action=constants.ACTION_APPROVED, is_archived=False
            ).exists()
        )
        self.assertQuerySetEqual(
            self.moderation_request.get_pending_required_steps(),
            [self.step1, self.step2],
            ordered=False,
        )

    def test_cancelled_request_cannot_be_approved(self):
        self._approve_step1_and_cancel()

        for reviewer in (self.reviewer1, self.reviewer2):
            with self.subTest(reviewer=reviewer.username):
                self.assertFalse(
                    self.moderation_request.user_can_take_moderation_action(reviewer)
                )
                self.client.force_login(reviewer)
                self.client.post(self.approve_url)
                self._assert_still_cancelled()

    def test_cancelled_request_cannot_be_rejected(self):
        self._approve_step1_and_cancel()

        for reviewer in (self.reviewer1, self.reviewer2):
            with self.subTest(reviewer=reviewer.username):
                self.client.force_login(reviewer)
                self.client.post(self.rework_url)
                self._assert_still_cancelled()

    def test_cancelled_request_cannot_be_published(self):
        self._approve_step1_and_cancel()

        self.client.force_login(self.reviewer2)
        self.client.post(self.approve_url)
        self.client.force_login(self.author)
        self.client.post(self.publish_url)

        self._assert_still_cancelled()

    def test_revived_request_of_cancelled_collection_cannot_be_published(self):
        # Data as it could be created before approvals were archived on
        # cancelling: an active, fully approved request in a cancelled collection
        self._approve_step1_and_cancel()
        self.moderation_request.actions.update(is_archived=False)
        self.moderation_request.is_active = True
        self.moderation_request.save()
        self.moderation_request.actions.create(
            by_user=self.reviewer2, action=constants.ACTION_APPROVED, step_approved=self.step2
        )
        self.assertTrue(self.moderation_request.is_approved())

        self.assertFalse(self.moderation_request.version_can_be_published())
        self.assertFalse(self.collection.should_be_archived())
        self.client.force_login(self.author)
        self.client.post(self.publish_url)
        post_bulk_actions(self.collection)

        self.collection.refresh_from_db()
        self.assertEqual(self.collection.status, constants.CANCELLED)
        self.assertEqual(Version.objects.get(pk=self.version.pk).state, DRAFT)

    def test_only_active_requests_in_review_can_be_actioned(self):
        self.assertTrue(self.moderation_request.user_can_take_moderation_action(self.reviewer1))

        for status in (constants.COLLECTING, constants.ARCHIVED, constants.CANCELLED):
            with self.subTest(status=status):
                self.collection.status = status
                self.collection.save()
                self._reload()
                self.assertFalse(
                    self.moderation_request.user_can_take_moderation_action(self.reviewer1)
                )

        self.collection.status = constants.IN_REVIEW
        self.collection.save()
        self._reload()
        self.moderation_request.is_active = False
        self.moderation_request.save()
        self.assertFalse(self.moderation_request.user_can_take_moderation_action(self.reviewer1))
