"""Profile, password, preferences, sign-in devices and account deletion."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AnswerLength, DefaultScope, ExplanationStyle, ThemePreference
from app.schemas.common import UtcDateTime
from app.schemas.user import Email, FullName, Organization, Password


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"full_name": "Priya S. Rao", "organization": "Rao Design"}]})

    full_name: FullName | None = None
    email: Email | None = None
    organization: Organization | None = None  # "" or null clears it
    theme_preference: ThemePreference | None = None

    @field_validator("full_name", "email", "theme_preference")
    @classmethod
    def not_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("This field can't be empty.")
        return value


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=200)
    new_password: Password


class NotificationSettings(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    email_reminders: bool
    remind_days_before: int
    weekly_digest: bool
    in_app_alerts: bool


class AiSettings(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    explanation_style: ExplanationStyle
    answer_length: AnswerLength
    default_scope: DefaultScope


class SettingsOut(BaseModel):
    """Grouped like the Settings page (Notifications, AI & privacy)."""

    notifications: NotificationSettings
    ai: AiSettings


class NotificationPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email_reminders: bool | None = None
    remind_days_before: int | None = None
    weekly_digest: bool | None = None
    in_app_alerts: bool | None = None

    @field_validator("remind_days_before")
    @classmethod
    def allowed_days(cls, value: int | None) -> int | None:
        if value is not None and value not in (1, 3, 7, 14):
            raise ValueError("Choose 1, 3, 7 or 14 days.")
        return value


class AiPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    explanation_style: ExplanationStyle | None = None
    answer_length: AnswerLength | None = None
    default_scope: DefaultScope | None = None


class SettingsPatch(BaseModel):
    """Auto-save sends one changed switch at a time, e.g. {"notifications": {"in_app_alerts": false}}."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"notifications": {"in_app_alerts": False}}]})
    notifications: NotificationPatch | None = None
    ai: AiPatch | None = None


class SessionOut(BaseModel):
    id: int
    device: str
    ip_address: str | None
    signed_in_at: UtcDateTime
    last_active_at: UtcDateTime | None
    expires_at: UtcDateTime
    current: bool = Field(description="True for the device making this request")


class RevokedCount(BaseModel):
    revoked: int


class AccountDeletion(BaseModel):
    """Deleting everything needs the password too — a stolen 15-minute token must not be enough."""

    model_config = ConfigDict(extra="forbid")
    confirm_email: Email
    password: str = Field(min_length=1, max_length=200)
