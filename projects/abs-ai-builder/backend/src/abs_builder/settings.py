from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

working_directory = Path.cwd()
project_directory = (
    working_directory.parent
    if (working_directory / "alembic.ini").is_file()
    else working_directory
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ABS_",
        env_file=(project_directory / ".env", project_directory / ".env.local"),
        env_ignore_empty=True,
        extra="ignore",
    )

    web_origin: str = "http://127.0.0.1:3000"
    operator_access_code: SecretStr | None = None
    session_secret: SecretStr | None = None
    database_path: Path = Path(".data/business.sqlite3")
    checkpoint_path: Path = Path(".data/checkpoints.sqlite3")
    validation_only: bool = False
    model_provider: str | None = None
    model_name: str | None = None
    model_api_key: SecretStr | None = None
    model_base_url: str | None = None
    nocodb_origin: str | None = None
    nocodb_token: SecretStr | None = None
    nocodb_workspace_id: str | None = None
    nocodb_base_id: str | None = None
    nocodb_target_mode: Literal["disabled", "create_base", "existing_base"] = "disabled"
    enable_nocodb_write: bool = False

    @property
    def operator_configured(self) -> bool:
        return bool(
            self.operator_access_code
            and self.session_secret
            and len(self.session_secret.get_secret_value()) >= 32
        )

    @property
    def model_configured(self) -> bool:
        return not self.validation_only and bool(
            self.model_provider and self.model_name and self.model_api_key
        )

    @property
    def nocodb_configured(self) -> bool:
        return not self.validation_only and bool(
            self.nocodb_origin
            and self.nocodb_token
            and self.nocodb_target_mode != "disabled"
            and (
                self.nocodb_base_id
                if self.nocodb_target_mode == "existing_base"
                else self.nocodb_workspace_id
            )
        )

    def resolve_path(self, path: Path) -> Path:
        return project_directory / path
