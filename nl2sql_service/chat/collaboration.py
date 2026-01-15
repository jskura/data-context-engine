"""
Collaboration Module - Sharing and collaboration features for Talk to My Data

Phase 17.4: Enables sharing conversations via secure links.

Features:
- Generate shareable links for conversations
- Access shared conversations with optional expiration
- Track share analytics
"""

import uuid
import secrets
import hashlib
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field


class SharePermission(str, Enum):
    """Permission level for shared conversations."""
    VIEW_ONLY = "view_only"           # Can only view messages
    VIEW_WITH_FORK = "view_fork"      # Can view and fork
    FULL_ACCESS = "full_access"       # Can continue conversation (owner only)


class ShareStatus(str, Enum):
    """Status of a share link."""
    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"


@dataclass
class ShareLink:
    """
    A shareable link for a conversation.

    Enables sharing conversations via secure, optionally expiring links.
    """
    id: str = field(default_factory=lambda: f"share_{uuid.uuid4().hex[:12]}")
    conversation_id: str = ""

    # Security
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    token_hash: str = ""  # Store hash, not token

    # Permissions
    permission: SharePermission = SharePermission.VIEW_ONLY

    # Expiration
    expires_at: Optional[datetime] = None
    max_views: Optional[int] = None

    # Metadata
    created_by: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    status: ShareStatus = ShareStatus.ACTIVE

    # Analytics
    view_count: int = 0
    last_viewed: Optional[datetime] = None
    viewers: List[str] = field(default_factory=list)

    def __post_init__(self):
        """Hash the token after creation."""
        if self.token and not self.token_hash:
            self.token_hash = self._hash_token(self.token)

    @staticmethod
    def _hash_token(token: str) -> str:
        """Hash token for secure storage."""
        return hashlib.sha256(token.encode()).hexdigest()

    def is_valid(self) -> bool:
        """Check if link is still valid."""
        if self.status != ShareStatus.ACTIVE:
            return False

        if self.expires_at and datetime.utcnow() > self.expires_at:
            return False

        if self.max_views and self.view_count >= self.max_views:
            return False

        return True

    def record_view(self, viewer_id: Optional[str] = None) -> bool:
        """
        Record a view of this share link.

        Returns True if view was recorded, False if link is invalid.
        """
        if not self.is_valid():
            return False

        self.view_count += 1
        self.last_viewed = datetime.utcnow()

        if viewer_id and viewer_id not in self.viewers:
            self.viewers.append(viewer_id)

        return True

    def revoke(self) -> None:
        """Revoke this share link."""
        self.status = ShareStatus.REVOKED

    def get_share_url(self, base_url: str) -> str:
        """Generate the full share URL."""
        return f"{base_url}/shared/{self.id}?token={self.token}"

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dictionary for storage."""
        return {
            "id": self.id,
            "conversation_id": self.conversation_id,
            "token_hash": self.token_hash,
            "permission": self.permission.value,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "max_views": self.max_views,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat(),
            "status": self.status.value,
            "view_count": self.view_count,
            "last_viewed": self.last_viewed.isoformat() if self.last_viewed else None,
            "viewers": self.viewers,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ShareLink":
        """Deserialize from dictionary."""
        return cls(
            id=data["id"],
            conversation_id=data["conversation_id"],
            token_hash=data["token_hash"],
            permission=SharePermission(data["permission"]),
            expires_at=datetime.fromisoformat(data["expires_at"]) if data.get("expires_at") else None,
            max_views=data.get("max_views"),
            created_by=data.get("created_by"),
            created_at=datetime.fromisoformat(data["created_at"]),
            status=ShareStatus(data["status"]),
            view_count=data.get("view_count", 0),
            last_viewed=datetime.fromisoformat(data["last_viewed"]) if data.get("last_viewed") else None,
            viewers=data.get("viewers", []),
        )


class CollaborationManager:
    """
    Manages sharing and collaboration for conversations.

    Provides secure sharing with expiration, analytics, and permission management.
    """

    def __init__(self):
        self._share_links: Dict[str, ShareLink] = {}
        self._conversation_shares: Dict[str, List[str]] = {}  # conv_id -> [share_ids]
        self._initialized = False

    async def initialize(self) -> bool:
        """Initialize the collaboration manager."""
        self._initialized = True
        return True

    def create_share_link(
        self,
        conversation_id: str,
        created_by: Optional[str] = None,
        permission: SharePermission = SharePermission.VIEW_ONLY,
        expires_in_hours: Optional[int] = None,
        max_views: Optional[int] = None
    ) -> ShareLink:
        """
        Create a new share link for a conversation.

        Args:
            conversation_id: ID of conversation to share
            created_by: User ID of creator
            permission: Access level for viewers
            expires_in_hours: Hours until link expires (None = never)
            max_views: Maximum number of views (None = unlimited)

        Returns:
            ShareLink with token (only returned once!)
        """
        expires_at = None
        if expires_in_hours:
            expires_at = datetime.utcnow() + timedelta(hours=expires_in_hours)

        link = ShareLink(
            conversation_id=conversation_id,
            created_by=created_by,
            permission=permission,
            expires_at=expires_at,
            max_views=max_views,
        )

        # Store the link (without original token - only hash)
        self._share_links[link.id] = link

        # Track by conversation
        if conversation_id not in self._conversation_shares:
            self._conversation_shares[conversation_id] = []
        self._conversation_shares[conversation_id].append(link.id)

        return link

    def get_share_link(self, share_id: str) -> Optional[ShareLink]:
        """Get a share link by ID."""
        return self._share_links.get(share_id)

    def validate_share_token(self, share_id: str, token: str) -> Optional[ShareLink]:
        """
        Validate a share token and return the link if valid.

        Args:
            share_id: Share link ID
            token: Token to validate

        Returns:
            ShareLink if valid, None otherwise
        """
        link = self._share_links.get(share_id)
        if not link:
            return None

        # Verify token hash
        token_hash = ShareLink._hash_token(token)
        if token_hash != link.token_hash:
            return None

        # Check validity
        if not link.is_valid():
            return None

        return link

    def record_share_access(
        self,
        share_id: str,
        viewer_id: Optional[str] = None
    ) -> bool:
        """
        Record access to a share link.

        Args:
            share_id: Share link ID
            viewer_id: Optional ID of viewer

        Returns:
            True if access recorded, False if link invalid
        """
        link = self._share_links.get(share_id)
        if not link:
            return False

        return link.record_view(viewer_id)

    def revoke_share_link(self, share_id: str, revoked_by: Optional[str] = None) -> bool:
        """
        Revoke a share link.

        Args:
            share_id: Share link ID to revoke
            revoked_by: User ID of revoker (for audit)

        Returns:
            True if revoked, False if not found
        """
        link = self._share_links.get(share_id)
        if not link:
            return False

        link.revoke()
        return True

    def get_conversation_shares(self, conversation_id: str) -> List[ShareLink]:
        """Get all share links for a conversation."""
        share_ids = self._conversation_shares.get(conversation_id, [])
        return [
            self._share_links[sid]
            for sid in share_ids
            if sid in self._share_links
        ]

    def get_active_shares(self, conversation_id: str) -> List[ShareLink]:
        """Get only active share links for a conversation."""
        return [
            link for link in self.get_conversation_shares(conversation_id)
            if link.is_valid()
        ]

    def cleanup_expired_links(self) -> int:
        """
        Clean up expired links.

        Returns:
            Number of links cleaned up
        """
        count = 0
        for link in self._share_links.values():
            if link.expires_at and datetime.utcnow() > link.expires_at:
                if link.status == ShareStatus.ACTIVE:
                    link.status = ShareStatus.EXPIRED
                    count += 1
        return count


# Singleton instance
_collaboration_manager: Optional[CollaborationManager] = None


def get_collaboration_manager() -> CollaborationManager:
    """Get or create collaboration manager singleton."""
    global _collaboration_manager
    if _collaboration_manager is None:
        _collaboration_manager = CollaborationManager()
    return _collaboration_manager


async def initialize_collaboration_manager() -> bool:
    """Initialize the collaboration manager."""
    manager = get_collaboration_manager()
    return await manager.initialize()
