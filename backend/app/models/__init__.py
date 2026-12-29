"""Import every model so metadata is complete for Alembic and tests."""
from app.models.admin import (  # noqa: F401
    ApiKey, ApiKeyUsage, DataRequest, DataRequestEvent, Deployment, FulfilRun, PasswordResetToken, RevokedSession,
    SystemEvent, SystemIssue, ThrottleHit, UserInvitation, UserReport,
)
from app.models.ai import AIRequest  # noqa: F401
from app.models.evidence import Observation, ObservationRevision  # noqa: F401
from app.models.ops import JobRun  # noqa: F401
from app.models.products import AuditEvent, LoginAttempt, ProductRun, ProductRunInput, User  # noqa: F401
from app.models.reference import Basket, Commodity, Country, Indicator, Market, Module, Rec, RecMembership  # noqa: F401
from app.models.sources import (  # noqa: F401
    Dataset, IngestionRun, QuarantineItem, SourceFamily, SourceNoticeReview, SourceRelease,
)
from app.models.workflow import (  # noqa: F401
    ActionItem, Brief, BriefClearance, BriefSignoff, BriefVersion, DecisionQuestion, DecisionRecord, EvidencePack, Publication,
    ReviewAssignment, ReviewComment, ReviewItem, VerificationRequest, WatchAlert,
)
