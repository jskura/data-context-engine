"""
Low-level REST client for Dataplex Business Glossary API.

Uses Application Default Credentials (ADC) for authentication.
Implements adaptive rate limiting with exponential backoff on 429 responses.
"""

import logging
import time
from typing import Any, Dict, List, Optional, Tuple

import google.auth
from google.auth.transport.requests import AuthorizedSession

from .models import SyncConfig

logger = logging.getLogger(__name__)


class DataplexSyncError(Exception):
    """Non-retryable error from the Dataplex API."""

    def __init__(self, message: str, status_code: int = 0, response_body: str = ""):
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class DataplexGlossaryClient:
    """REST client for Dataplex Business Glossary and EntryLinks APIs."""

    BASE_URL = "https://dataplex.googleapis.com/v1"

    def __init__(self, config: SyncConfig):
        self._config = config
        self._session = self._create_session()
        self._backoff_delay = 0.0

    def _create_session(self) -> AuthorizedSession:
        """Create ADC-authenticated HTTP session."""
        if self._config.auth_method == "service_account" and self._config.credentials_path:
            from google.oauth2 import service_account

            credentials = service_account.Credentials.from_service_account_file(
                self._config.credentials_path,
                scopes=["https://www.googleapis.com/auth/cloud-platform"],
            )
        else:
            credentials, _ = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
        return AuthorizedSession(credentials)

    # --- Core HTTP with adaptive backoff ---

    def _request(self, method: str, url: str, **kwargs) -> Any:
        """Execute HTTP request with adaptive rate limiting.

        On 429: exponential backoff up to max_backoff_seconds.
        On success after backoff: gradually reduce delay.
        """
        if self._backoff_delay > 0:
            time.sleep(self._backoff_delay)

        start = time.monotonic()
        resp = self._session.request(method, url, **kwargs)
        elapsed_ms = int((time.monotonic() - start) * 1000)

        if resp.status_code == 429:
            self._backoff_delay = min(
                max(self._backoff_delay, 0.5) * 2,
                self._config.max_backoff_seconds,
            )
            logger.warning(
                "Rate limited (429), backing off %.1fs", self._backoff_delay
            )
            time.sleep(self._backoff_delay)
            resp = self._session.request(method, url, **kwargs)

        if resp.status_code == 429:
            raise DataplexSyncError(
                "Rate limited after retry", 429, resp.text
            )

        # Reduce backoff on success
        if self._backoff_delay > 0 and resp.status_code < 400:
            self._backoff_delay = max(self._backoff_delay * 0.5, 0.0)
            if self._backoff_delay < 0.05:
                self._backoff_delay = 0.0

        logger.debug(
            "%s %s → %d (%dms)", method, url.split("/entries")[-1], resp.status_code, elapsed_ms
        )

        return resp

    # --- Entity operations ---

    def get_entry(self, entry_name: str) -> Optional[Dict[str, Any]]:
        """GET entry by full resource name. Returns None if 404."""
        url = f"{self.BASE_URL}/{entry_name}"
        resp = self._request("GET", url)
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise DataplexSyncError(
                f"GET entry failed: {resp.status_code}", resp.status_code, resp.text
            )
        return resp.json()

    def create_entry(
        self, entry_group: str, entry_id: str, entry_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """POST to create a new entry. Returns created entry."""
        url = f"{self.BASE_URL}/{entry_group}"
        resp = self._request(
            "POST", url, json=entry_body, params={"entryId": entry_id}
        )
        if resp.status_code == 409:
            # Already exists — not an error for callers using upsert
            raise DataplexSyncError("Entry already exists", 409, resp.text)
        if resp.status_code >= 400:
            raise DataplexSyncError(
                f"Create entry failed: {resp.status_code}", resp.status_code, resp.text
            )
        logger.info("POST entry created: %s (%d)", entry_id, resp.status_code)
        return resp.json()

    def update_entry(
        self, entry_name: str, update_mask: List[str], entry_body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """PATCH to update an entry with updateMask."""
        url = f"{self.BASE_URL}/{entry_name}"
        resp = self._request(
            "PATCH",
            url,
            json=entry_body,
            params={"updateMask": ",".join(update_mask)},
        )
        if resp.status_code >= 400:
            raise DataplexSyncError(
                f"Update entry failed: {resp.status_code}", resp.status_code, resp.text
            )
        logger.info("PATCH entry updated: %s (%d)", entry_name.split("/")[-1], resp.status_code)
        return resp.json()

    def upsert_entry(
        self,
        entry_name: str,
        entry_group: str,
        entry_id: str,
        entry_body: Dict[str, Any],
        update_mask: Optional[List[str]] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        """Check existence, then create or update.

        Returns:
            (action, response) where action is "created" or "updated"
        """
        existing = self.get_entry(entry_name)
        if existing:
            mask = update_mask or [
                "entrySource.displayName",
                "entrySource.description",
            ]
            result = self.update_entry(entry_name, mask, entry_body)
            return "updated", result
        else:
            try:
                result = self.create_entry(entry_group, entry_id, entry_body)
                return "created", result
            except DataplexSyncError as e:
                if e.status_code == 409:
                    # Race condition: created between our GET and POST
                    mask = update_mask or [
                        "entrySource.displayName",
                        "entrySource.description",
                    ]
                    result = self.update_entry(entry_name, mask, entry_body)
                    return "updated", result
                raise

    # --- EntryLink operations ---

    def list_entry_links(self, entry_name: str) -> List[Dict[str, Any]]:
        """GET all EntryLinks for an entry. Handles pagination."""
        url = f"{self.BASE_URL}/{entry_name}/entryLinks"
        all_links: List[Dict[str, Any]] = []
        page_token = None

        while True:
            params: Dict[str, Any] = {"pageSize": 100}
            if page_token:
                params["pageToken"] = page_token

            resp = self._request("GET", url, params=params)
            if resp.status_code == 404:
                return []
            if resp.status_code >= 400:
                raise DataplexSyncError(
                    f"List entry links failed: {resp.status_code}",
                    resp.status_code,
                    resp.text,
                )

            data = resp.json()
            all_links.extend(data.get("entryLinks", []))
            page_token = data.get("nextPageToken")
            if not page_token:
                break

        return all_links

    def create_entry_link(
        self, entry_name: str, link_id: str, link_type: str, target_entry: str
    ) -> Optional[Dict[str, Any]]:
        """POST to create an EntryLink. Returns None if 409 (already exists)."""
        url = f"{self.BASE_URL}/{entry_name}/entryLinks"
        body = {
            "entryLinkType": link_type,
            "references": [{"name": "target_entry", "resource": target_entry}],
        }
        resp = self._request(
            "POST", url, json=body, params={"entryLinkId": link_id}
        )
        if resp.status_code == 409:
            # Already exists — idempotent success
            return None
        if resp.status_code >= 400:
            raise DataplexSyncError(
                f"Create entry link failed: {resp.status_code}",
                resp.status_code,
                resp.text,
            )
        return resp.json()

    def delete_entry_link(self, link_name: str) -> bool:
        """DELETE an EntryLink by full resource name."""
        url = f"{self.BASE_URL}/{link_name}"
        resp = self._request("DELETE", url)
        if resp.status_code == 404:
            return True  # Already gone
        if resp.status_code >= 400:
            raise DataplexSyncError(
                f"Delete entry link failed: {resp.status_code}",
                resp.status_code,
                resp.text,
            )
        return True

    # --- Health check ---

    def check_connectivity(self) -> Dict[str, Any]:
        """Test API access and return status."""
        result: Dict[str, Any] = {
            "ok": False,
            "project_id": self._config.project_id,
            "location": self._config.location,
            "glossaries": {},
        }

        for editor_id, dataplex_id in self._config.glossary_mapping.items():
            glossary_entry_name = self._config.build_entry_name(
                dataplex_id, "glossary", ""
            )
            try:
                entry = self.get_entry(glossary_entry_name)
                result["glossaries"][editor_id] = {
                    "dataplex_id": dataplex_id,
                    "exists": entry is not None,
                    "entry_name": glossary_entry_name,
                }
            except DataplexSyncError as e:
                result["glossaries"][editor_id] = {
                    "dataplex_id": dataplex_id,
                    "exists": False,
                    "error": str(e),
                }
            except Exception as e:
                result["glossaries"][editor_id] = {
                    "dataplex_id": dataplex_id,
                    "exists": False,
                    "error": f"Connection error: {e}",
                }

        result["ok"] = any(
            g.get("exists") for g in result["glossaries"].values()
        )
        return result
