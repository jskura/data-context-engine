"""
Tests for Collaboration Module - Phase 17.4

Tests sharing and collaboration features:
- Share link creation
- Token validation
- Access recording
- Link revocation
- Expiration handling
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

from nl2sql_service.chat.collaboration import (
    SharePermission,
    ShareStatus,
    ShareLink,
    CollaborationManager,
    get_collaboration_manager,
)


class TestShareLink:
    """Tests for ShareLink model."""

    def test_create_share_link(self):
        """Test creating a share link."""
        link = ShareLink(conversation_id="conv_123")

        assert link.id.startswith("share_")
        assert link.conversation_id == "conv_123"
        assert link.permission == SharePermission.VIEW_ONLY
        assert link.status == ShareStatus.ACTIVE
        assert link.token  # Token generated
        assert link.token_hash  # Hash computed
        assert link.view_count == 0

    def test_share_link_token_hashing(self):
        """Test that token is hashed on creation."""
        link = ShareLink(conversation_id="conv_123")
        original_token = link.token

        # Hash should be different from token
        assert link.token_hash != original_token
        assert len(link.token_hash) == 64  # SHA-256 hex

        # Verify hash is reproducible
        computed_hash = ShareLink._hash_token(original_token)
        assert computed_hash == link.token_hash

    def test_share_link_validity_check(self):
        """Test link validity checking."""
        link = ShareLink(conversation_id="conv_123")

        assert link.is_valid() is True

        # Revoked link is invalid
        link.status = ShareStatus.REVOKED
        assert link.is_valid() is False

        # Reset and test expired
        link.status = ShareStatus.ACTIVE
        link.expires_at = datetime.utcnow() - timedelta(hours=1)
        assert link.is_valid() is False

        # Reset and test max views
        link.expires_at = None
        link.max_views = 5
        link.view_count = 5
        assert link.is_valid() is False

    def test_share_link_record_view(self):
        """Test recording views."""
        link = ShareLink(conversation_id="conv_123")

        # First view
        result = link.record_view("user_1")
        assert result is True
        assert link.view_count == 1
        assert "user_1" in link.viewers
        assert link.last_viewed is not None

        # Second view by same user (still recorded)
        result = link.record_view("user_1")
        assert result is True
        assert link.view_count == 2
        assert link.viewers.count("user_1") == 1  # Deduplicated

        # Different user
        result = link.record_view("user_2")
        assert result is True
        assert link.view_count == 3
        assert "user_2" in link.viewers

    def test_share_link_record_view_invalid(self):
        """Test that invalid links don't record views."""
        link = ShareLink(conversation_id="conv_123")
        link.status = ShareStatus.REVOKED

        result = link.record_view("user_1")
        assert result is False
        assert link.view_count == 0

    def test_share_link_revoke(self):
        """Test revoking a share link."""
        link = ShareLink(conversation_id="conv_123")
        assert link.is_valid() is True

        link.revoke()

        assert link.status == ShareStatus.REVOKED
        assert link.is_valid() is False

    def test_share_link_get_url(self):
        """Test generating share URL."""
        link = ShareLink(conversation_id="conv_123")
        link.id = "share_abc123"

        url = link.get_share_url("http://localhost:8001")

        assert "http://localhost:8001/shared/share_abc123" in url
        assert f"token={link.token}" in url

    def test_share_link_serialization(self):
        """Test to_dict and from_dict."""
        link = ShareLink(
            conversation_id="conv_123",
            permission=SharePermission.VIEW_WITH_FORK,
            max_views=100,
            created_by="user_456"
        )
        link.record_view("viewer_1")

        data = link.to_dict()

        assert data["conversation_id"] == "conv_123"
        assert data["permission"] == "view_fork"
        assert data["max_views"] == 100
        assert data["created_by"] == "user_456"
        assert data["view_count"] == 1
        assert "viewer_1" in data["viewers"]

        # Deserialize
        restored = ShareLink.from_dict(data)

        assert restored.conversation_id == link.conversation_id
        assert restored.permission == link.permission
        assert restored.max_views == link.max_views
        assert restored.view_count == link.view_count


class TestSharePermission:
    """Tests for permission levels."""

    def test_permission_values(self):
        """Test permission enum values."""
        assert SharePermission.VIEW_ONLY.value == "view_only"
        assert SharePermission.VIEW_WITH_FORK.value == "view_fork"
        assert SharePermission.FULL_ACCESS.value == "full_access"


class TestCollaborationManager:
    """Tests for CollaborationManager."""

    @pytest.fixture
    def collab_manager(self):
        """Create a fresh collaboration manager for testing."""
        manager = CollaborationManager()
        manager._initialized = True
        return manager

    def test_create_share_link(self, collab_manager):
        """Test creating a share link via manager."""
        link = collab_manager.create_share_link(
            conversation_id="conv_123",
            created_by="user_456"
        )

        assert link.conversation_id == "conv_123"
        assert link.created_by == "user_456"
        assert link.id in collab_manager._share_links
        assert link.id in collab_manager._conversation_shares["conv_123"]

    def test_create_share_link_with_expiration(self, collab_manager):
        """Test creating link with expiration."""
        link = collab_manager.create_share_link(
            conversation_id="conv_123",
            expires_in_hours=24
        )

        assert link.expires_at is not None
        expected_expires = datetime.utcnow() + timedelta(hours=24)
        # Allow 1 minute tolerance
        assert abs((link.expires_at - expected_expires).total_seconds()) < 60

    def test_create_share_link_with_max_views(self, collab_manager):
        """Test creating link with max views."""
        link = collab_manager.create_share_link(
            conversation_id="conv_123",
            max_views=10
        )

        assert link.max_views == 10

    def test_get_share_link(self, collab_manager):
        """Test getting a share link."""
        link = collab_manager.create_share_link(conversation_id="conv_123")

        retrieved = collab_manager.get_share_link(link.id)

        assert retrieved is not None
        assert retrieved.id == link.id

    def test_get_share_link_not_found(self, collab_manager):
        """Test getting non-existent link."""
        result = collab_manager.get_share_link("nonexistent")
        assert result is None

    def test_validate_share_token_valid(self, collab_manager):
        """Test validating a valid token."""
        link = collab_manager.create_share_link(conversation_id="conv_123")
        original_token = link.token

        validated = collab_manager.validate_share_token(link.id, original_token)

        assert validated is not None
        assert validated.id == link.id

    def test_validate_share_token_invalid(self, collab_manager):
        """Test validating an invalid token."""
        link = collab_manager.create_share_link(conversation_id="conv_123")

        validated = collab_manager.validate_share_token(link.id, "wrong_token")

        assert validated is None

    def test_validate_share_token_expired(self, collab_manager):
        """Test validating expired link."""
        link = collab_manager.create_share_link(
            conversation_id="conv_123",
            expires_in_hours=1
        )
        original_token = link.token

        # Manually expire
        link.expires_at = datetime.utcnow() - timedelta(hours=1)

        validated = collab_manager.validate_share_token(link.id, original_token)

        assert validated is None

    def test_record_share_access(self, collab_manager):
        """Test recording access via manager."""
        link = collab_manager.create_share_link(conversation_id="conv_123")

        result = collab_manager.record_share_access(link.id, "viewer_1")

        assert result is True
        assert link.view_count == 1

    def test_record_share_access_not_found(self, collab_manager):
        """Test recording access for non-existent link."""
        result = collab_manager.record_share_access("nonexistent", "viewer_1")
        assert result is False

    def test_revoke_share_link(self, collab_manager):
        """Test revoking via manager."""
        link = collab_manager.create_share_link(conversation_id="conv_123")

        result = collab_manager.revoke_share_link(link.id)

        assert result is True
        assert link.status == ShareStatus.REVOKED
        assert not link.is_valid()

    def test_revoke_share_link_not_found(self, collab_manager):
        """Test revoking non-existent link."""
        result = collab_manager.revoke_share_link("nonexistent")
        assert result is False

    def test_get_conversation_shares(self, collab_manager):
        """Test getting all shares for a conversation."""
        # Create multiple shares
        link1 = collab_manager.create_share_link(conversation_id="conv_123")
        link2 = collab_manager.create_share_link(conversation_id="conv_123")
        link3 = collab_manager.create_share_link(conversation_id="conv_456")  # Different conv

        shares = collab_manager.get_conversation_shares("conv_123")

        assert len(shares) == 2
        share_ids = [s.id for s in shares]
        assert link1.id in share_ids
        assert link2.id in share_ids
        assert link3.id not in share_ids

    def test_get_active_shares(self, collab_manager):
        """Test getting only active shares."""
        link1 = collab_manager.create_share_link(conversation_id="conv_123")
        link2 = collab_manager.create_share_link(conversation_id="conv_123")

        # Revoke one
        link2.revoke()

        active = collab_manager.get_active_shares("conv_123")

        assert len(active) == 1
        assert active[0].id == link1.id

    def test_cleanup_expired_links(self, collab_manager):
        """Test cleaning up expired links."""
        link1 = collab_manager.create_share_link(
            conversation_id="conv_123",
            expires_in_hours=1
        )
        link2 = collab_manager.create_share_link(conversation_id="conv_123")

        # Manually expire link1
        link1.expires_at = datetime.utcnow() - timedelta(hours=1)

        count = collab_manager.cleanup_expired_links()

        assert count == 1
        assert link1.status == ShareStatus.EXPIRED
        assert link2.status == ShareStatus.ACTIVE


class TestCollaborationManagerSingleton:
    """Tests for singleton pattern."""

    def test_get_collaboration_manager_returns_same_instance(self):
        """Test that get_collaboration_manager returns singleton."""
        manager1 = get_collaboration_manager()
        manager2 = get_collaboration_manager()

        assert manager1 is manager2


class TestShareLinkWithDifferentPermissions:
    """Tests for different permission levels."""

    def test_view_only_permission(self):
        """Test view-only permission."""
        link = ShareLink(
            conversation_id="conv_123",
            permission=SharePermission.VIEW_ONLY
        )

        assert link.permission == SharePermission.VIEW_ONLY
        assert link.permission.value == "view_only"

    def test_view_fork_permission(self):
        """Test view-with-fork permission."""
        link = ShareLink(
            conversation_id="conv_123",
            permission=SharePermission.VIEW_WITH_FORK
        )

        assert link.permission == SharePermission.VIEW_WITH_FORK
        assert link.permission.value == "view_fork"

    def test_full_access_permission(self):
        """Test full-access permission."""
        link = ShareLink(
            conversation_id="conv_123",
            permission=SharePermission.FULL_ACCESS
        )

        assert link.permission == SharePermission.FULL_ACCESS
        assert link.permission.value == "full_access"


class TestShareLinkEdgeCases:
    """Tests for edge cases."""

    def test_max_views_boundary(self):
        """Test max views at boundary."""
        link = ShareLink(
            conversation_id="conv_123",
            max_views=2
        )

        # First view - valid
        assert link.is_valid() is True
        link.record_view("user_1")

        # Second view - still valid (at limit)
        assert link.is_valid() is True
        link.record_view("user_2")

        # Third view - now invalid (exceeds limit)
        assert link.is_valid() is False

    def test_anonymous_view(self):
        """Test view without user ID."""
        link = ShareLink(conversation_id="conv_123")

        result = link.record_view()  # No user ID

        assert result is True
        assert link.view_count == 1
        assert len(link.viewers) == 0  # No user recorded

    def test_expiration_at_boundary(self):
        """Test expiration at exact boundary."""
        link = ShareLink(conversation_id="conv_123")
        # Set to 1 second in the past to avoid race condition
        link.expires_at = datetime.utcnow() - timedelta(seconds=1)

        # Should be invalid (> check)
        assert link.is_valid() is False
