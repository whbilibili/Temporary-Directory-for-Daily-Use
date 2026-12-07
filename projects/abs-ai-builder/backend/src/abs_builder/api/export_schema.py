"""Export the API contract without starting a server or accessing business data."""

import json

from abs_builder.api import create_app
from abs_builder.settings import Settings

if __name__ == "__main__":
    print(
        json.dumps(
            create_app(Settings(_env_file=None, validation_only=True)).openapi(),
            ensure_ascii=False,
        )
    )
