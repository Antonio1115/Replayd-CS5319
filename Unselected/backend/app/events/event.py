import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class EventType:
    USER_REGISTERED = "UserRegistered"
    REVIEW_SUBMITTED = "ReviewSubmitted"
    USER_FOLLOWED = "UserFollowed"
    USER_UNFOLLOWED = "UserUnfollowed"
    ACTIVITY_CREATED = "ActivityCreated"
    PROFILE_UPDATED = "ProfileUpdated"


@dataclass(frozen=True)
class Event:
    type: str
    source: str
    payload: dict[str, Any]
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
