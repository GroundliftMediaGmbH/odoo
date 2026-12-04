"""Shared deployment safety policy for install, upgrade and runtime."""
RELEASE_REVISION = "19.0.1.5.4"
RELEASE_PARAMETER = "gl_cleverreach_newsletter.safety_revision"
CANONICAL_PARAMETER = "gl_cleverreach_newsletter.canonical_config_id"
TEST_GROUP_NAME = "Julius_Test"
TYPE_SWITCHES = {
    "biweekly": "biweekly_enabled",
    "weekly_this_week": "weekly_enabled",
    "new_events": "spontaneous_enabled",
    "single_event": "single_event_enabled",
}
