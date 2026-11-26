from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.permissions import ROLE_PERMISSIONS, Permission, Role


class AppSettings(BaseModel):
    host: str
    port: str
    title: str
    version: str
    debug: bool = False
    is_production: bool = False


class AuthSettings(BaseModel):
    roles: dict[Role, set[Permission]] = ROLE_PERMISSIONS


class CorsSettings(BaseModel):
    allowed_origins: list[str] = Field(default_factory=list)
    allow_credentials: bool = False
    allowed_headers: list[str] = ["Content-Type", "Authorization"]
    allowed_methods: list[str] = ["GET", "POST", "PUT", "PATCH", "DELETE"]
    expose_headers: list[str] = ["Content-Disposition"]


class DbSettings(BaseModel):
    host: str = "localhost"
    port: int = 3306
    user: str
    password: str
    database: str
    charset: str = "utf8mb4"
    ssl_verify: Optional[bool] = False
    ssl_ca: Optional[str] = None


class JwtSettings(BaseModel):
    public_key: str
    private_key: str
    access_token_secret: str
    access_token_lifetime_seconds: int = 900
    refresh_token_secret: str
    refresh_token_expire_seconds: int = 2592000

    @field_validator("public_key", "private_key", mode="before")
    @classmethod
    def unescape_newlines(cls, value):
        return value.replace("\\n", "\n")


class MailSettings(BaseModel):
    host: str
    port: int
    user: str
    password: str
    # Booking notices to the business go here; the SMTP `user` is only the sender.
    notification_email: Optional[EmailStr] = None
    # False = log emails instead of sending them (dev, Bruno, manual runs).
    enabled: bool = True

    @field_validator("port")
    @classmethod
    def validate_port(cls, value: int) -> int:
        # 465 = implicit TLS, 587 = STARTTLS. Anything else could send credentials unencrypted.
        if value not in (465, 587):
            raise ValueError("MAIL__PORT must be 465 (implicit TLS) or 587 (STARTTLS)")
        return value

    @model_validator(mode="after")
    def validate_notification_email(self):
        if self.enabled and self.notification_email is None:
            raise ValueError("MAIL__NOTIFICATION_EMAIL is required when MAIL__ENABLED is true")
        return self


class Settings(BaseSettings):
    # hide_input_in_errors: a failed validation would otherwise print the offending values,
    # which here include passwords and private keys.
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        env_nested_delimiter="__",
        hide_input_in_errors=True,
    )

    app: AppSettings
    auth: AuthSettings = Field(default_factory=AuthSettings)
    cors: CorsSettings
    db: DbSettings
    jwt: JwtSettings
    mail: MailSettings


settings = Settings()
