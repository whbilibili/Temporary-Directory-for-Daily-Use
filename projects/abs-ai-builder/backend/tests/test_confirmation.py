from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select

from abs_builder.builds.confirmation import ConfirmationConflict, confirm
from abs_builder.persistence.models import build_runs, confirmations, run_events


def test_confirmation_transaction_is_idempotent_for_two_clients(build_setup):
    engine, _, owner, session, hash_, target = build_setup()

    def submit():
        return confirm(engine, session, owner, 1, hash_, target)

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(submit), pool.submit(submit)
        assert a.result() == b.result()

    with engine.connect() as connection:
        run = connection.execute(select(build_runs)).mappings().one()
        assert run["snapshot_json"]["plan"]["status"] == "confirmed"
        assert run["snapshot_json"]["target_key"] == target.key
        assert (
            connection.execute(
                select(func.count()).select_from(confirmations)
            ).scalar_one()
            == 1
        )
        assert (
            connection.execute(
                select(func.count()).select_from(run_events)
            ).scalar_one()
            == 1
        )
    engine.dispose()


def test_rejects_wrong_hash_version_and_owner(build_setup):
    engine, _, owner, session, hash_, target = build_setup()
    with pytest.raises(ConfirmationConflict, match="VERSION_CONFLICT"):
        confirm(engine, session, owner, 1, "0" * 64, target)
    with pytest.raises(ConfirmationConflict, match="VERSION_CONFLICT"):
        confirm(engine, session, owner, 2, hash_, target)
    with pytest.raises(ConfirmationConflict, match="SESSION_NOT_FOUND"):
        confirm(engine, session, "different-owner", 1, hash_, target)
    engine.dispose()
