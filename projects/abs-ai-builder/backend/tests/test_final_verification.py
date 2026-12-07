import json
from uuid import uuid4

import httpx
import pytest
from test_plan_schema import sample_plan

from abs_builder.adapters.nocodb import NocoDB
from abs_builder.builds import worker
from abs_builder.builds.confirmation import confirm
from abs_builder.builds.ledger import mappings, next_step
from abs_builder.builds.projection import (
    read_events,
    resume_run,
    run_resources,
    run_snapshot,
)
from abs_builder.persistence.database import create_database_engine


class MetaContract:
    """Small in-process HTTP transport used only for exercising the worker's control flow."""

    def __init__(self):
        self.prefix = "/api/v3/meta"
        self.base = {"id": "p_test", "title": "隔离测试", "workspace_id": "w_test"}
        self.tables = {}
        self.calls = []
        self.system_display_tables = set()
        self.fail_read_once = None
        self.fail_first = None
        self.pending_error = None

    def route(self, request):
        path = request.url.path.removeprefix(self.prefix)
        if request.method == "GET":
            if self.fail_read_once and self.fail_read_once[0] == path:
                _, status = self.fail_read_once
                self.fail_read_once = None
                return httpx.Response(
                    status, headers={"x-request-id": f"fixture-read-{status}"}
                )
            if path == "/workspaces/w_test/bases":
                return httpx.Response(200, json={"list": [self.base]})
            if path == "/bases/p_test":
                return httpx.Response(200, json=self.base)
            if path == "/bases/p_test/tables":
                return httpx.Response(200, json={"list": list(self.tables.values())})
            prefix = "/bases/p_test/tables/"
            if path.startswith(prefix) and path[len(prefix) :] in self.tables:
                return httpx.Response(200, json=self.tables[path[len(prefix) :]])
        if request.method == "POST":
            self.calls.append(path)
            if self.fail_first == path:
                error = self.pending_error
                self.fail_first = None
                if error == "timeout":
                    raise httpx.ReadTimeout("fixture timeout", request=request)
                if error == "connect":
                    raise httpx.ConnectTimeout(
                        "fixture connection failed", request=request
                    )
                return httpx.Response(error)
            body = json.loads(request.content)
            if path == "/workspaces/w_test/bases":
                self.base["title"] = body["title"]
                return httpx.Response(200, json=self.base)
            if path == "/bases/p_test/tables":
                table_id = "m_" + str(len(self.tables) + 1)
                field = {"id": f"f_{table_id}_1", **body["fields"][0]}
                system = {"id": f"f_{table_id}_id", "title": "Id", "type": "ID"}
                row = {
                    "id": table_id,
                    "base_id": "p_test",
                    "workspace_id": "w_test",
                    "title": body["title"],
                    "description": body["description"],
                    "fields": [system, field],
                    "views": [
                        {"id": f"v_{table_id}", "title": "Grid", "view_type": "grid"}
                    ],
                    "display_field_id": system["id"]
                    if body["title"] in self.system_display_tables
                    else field["id"],
                }
                self.tables[table_id] = row
                return httpx.Response(200, json=row)
            if path.endswith("/fields"):
                table_id = path.split("/")[-2]
                table = self.tables[table_id]
                field = {"id": f"f_{table_id}_{len(table['fields']) + 1}", **body}
                table["fields"].append(field)
                if body["type"] == "Links":
                    options = body["options"]
                    assert options["relation_type"] == "bt"
                    field["options"] = {**options, "relation_type": "mo"}
                    target = self.tables[options["related_table_id"]]
                    target["fields"].append(
                        {
                            "id": f"f_{target['id']}_reverse_{field['id']}",
                            "title": f"{table['title']}（反向）",
                            "type": "Links",
                            "options": {
                                "related_table_id": table_id,
                                "relation_type": "om",
                            },
                        }
                    )
                return httpx.Response(200, json=field)
        return httpx.Response(404)


def wire_contract(monkeypatch, fixture):
    transport = httpx.MockTransport(fixture.route)
    monkeypatch.setattr(
        worker, "NocoDB", lambda settings: NocoDB(settings, transport=transport)
    )
    monkeypatch.setattr(
        worker,
        "execute_confirmed_step",
        lambda _settings, _step, dispatch, *, reference: (dispatch(), dispatch()),
    )


def drive(engine, settings, owner, run_id):
    for _ in range(40):
        state = run_snapshot(engine, run_id, owner)["state"]
        if state in {"PAUSED", "FAILED", "COMPLETED"}:
            return state
        assert worker.tick(engine, settings)
    raise AssertionError("worker did not reach a stopping state")


@pytest.mark.parametrize("mode", ["create_base", "existing_base"])
def test_customer_case_round_trips_all_three_tables_and_two_relations(
    build_setup, monkeypatch, mode
):
    design = sample_plan()
    customers, followups = design["tables"]
    customers["name"] = "客户信息"
    customers["display_field_ref"] = "customer_name"
    customers["fields"].extend(
        [
            {"ref": "phone", "name": "联系电话", "type": "phone"},
            {
                "ref": "tier",
                "name": "客户等级",
                "type": "single_select",
                "config": {"options": ["一级", "二级"]},
            },
            {"ref": "owner", "name": "负责人", "type": "person"},
            {"ref": "source", "name": "客户来源", "type": "short_text"},
        ]
    )
    followups["name"] = "客户跟进记录"
    followups["fields"] = [
        {"ref": "followed_at", "name": "跟进时间", "type": "date_time"},
        {"ref": "notes", "name": "内容", "type": "long_text"},
    ]
    design["tables"].append(
        {
            "ref": "opportunities",
            "name": "销售机会",
            "description": "跟踪销售机会",
            "fields": [
                {
                    "ref": "stage",
                    "name": "机会阶段",
                    "type": "single_select",
                    "config": {"options": ["接洽", "成交"]},
                },
                {
                    "ref": "revenue",
                    "name": "预计金额",
                    "type": "decimal",
                    "config": {"precision": 2},
                },
            ],
        }
    )
    design["relations"].append(
        {
            "ref": "opportunity_customer",
            "name": "关联客户",
            "cardinality": "many_to_one",
            "source_table_ref": "opportunities",
            "target_table_ref": "customers",
        }
    )
    engine, settings, owner, session, hash_, target = build_setup(
        mode=mode, design=design
    )
    run_id = confirm(engine, session, owner, 1, hash_, target)["run_id"]
    fixture = MetaContract()
    fixture.system_display_tables.add("销售机会")
    wire_contract(monkeypatch, fixture)
    assert drive(engine, settings, owner, run_id) == "COMPLETED"
    snapshot = run_snapshot(engine, run_id, owner)
    assert snapshot["verified_counts"] == {
        "base": int(mode == "create_base"),
        "table": 3,
        "field": 9,
        "relation": 2,
    }
    base_url = "https://nocodb.test/w_test/p_test"
    links = [link["url"] for link in snapshot["access_links"]]
    assert links == (
        [base_url]
        if mode == "create_base"
        else [f"{base_url}/m_{i}" for i in (1, 2, 3)]
    )
    assert len(fixture.calls) == 11 + int(mode == "create_base")
    registered = mappings(engine, run_id)
    assert registered["followup_customer:reverse"]["derived"]
    assert registered["opportunity_customer:reverse"]["derived"]
    assert (
        registered["opportunities:system_id"]["platform_id"]
        == fixture.tables["m_3"]["display_field_id"]
    )
    assert (
        registered["stage"]["platform_id"]
        != registered["opportunities:system_id"]["platform_id"]
    )
    system_fields = [
        resource
        for resource in run_resources(engine, run_id, owner)
        if resource["kind"] == "field" and resource["derived"]
    ]
    assert {field["label"] for field in system_fields} == {
        f"{table['name']} · 系统主键" for table in design["tables"]
    }
    engine.dispose()


def test_system_display_cannot_replace_an_explicit_display_field(
    build_setup, monkeypatch
):
    design = sample_plan()
    design["tables"][0]["display_field_ref"] = "customer_name"
    engine, settings, owner, session, hash_, target = build_setup(design=design)
    run_id = confirm(engine, session, owner, 1, hash_, target)["run_id"]
    fixture = MetaContract()
    fixture.system_display_tables.add("客户")
    wire_contract(monkeypatch, fixture)
    assert drive(engine, settings, owner, run_id) == "PAUSED"
    assert run_snapshot(engine, run_id, owner)["reason"] == "display_field_mismatch"
    assert "customers" not in mappings(engine, run_id)
    assert len(fixture.calls) == 1
    engine.dispose()


def test_rejected_write_preserves_prior_ids_and_resumes_after_permission_restored(
    queued_build, monkeypatch
):
    engine, settings, owner, run_id = queued_build
    fixture = MetaContract()
    fixture.fail_first = "/bases/p_test/tables/m_2/fields"
    fixture.pending_error = 403
    wire_contract(monkeypatch, fixture)
    assert drive(engine, settings, owner, run_id) == "PAUSED"
    before = mappings(engine, run_id)
    assert before["customers"]["platform_id"] == "m_1"
    assert (
        resume_run(engine, run_id, owner, str(uuid4()))["resume_result"] == "accepted"
    )
    assert drive(engine, settings, owner, run_id) == "COMPLETED"
    after = mappings(engine, run_id)
    assert after["customers"]["platform_id"] == before["customers"]["platform_id"]
    assert fixture.calls.count("/bases/p_test/tables") == 2


def test_connection_failure_can_retry_once_but_unknown_read_timeout_cannot(
    queued_build, monkeypatch
):
    engine, settings, owner, run_id = queued_build
    fixture = MetaContract()
    fixture.fail_first = "/bases/p_test/tables"
    fixture.pending_error = "connect"
    wire_contract(monkeypatch, fixture)
    for _ in range(5):
        assert worker.tick(engine, settings)
    assert len(fixture.tables) == 1
    fixture.fail_first = "/bases/p_test/tables"
    fixture.pending_error = "timeout"
    assert drive(engine, settings, owner, run_id) == "PAUSED"
    assert fixture.calls.count("/bases/p_test/tables") == 3
    assert (
        resume_run(engine, run_id, owner, str(uuid4()))["resume_result"]
        == "reconciliation_required"
    )
    assert not worker.tick(engine, settings)
    assert fixture.calls.count("/bases/p_test/tables") == 3


@pytest.mark.parametrize("denial_point", ["before_step", "before_dispatch"])
def test_target_read_denial_pauses_with_evidence_and_preserves_prior_ids(
    queued_build, monkeypatch, denial_point
):
    engine, settings, owner, run_id = queued_build
    fixture = MetaContract()
    wire_contract(monkeypatch, fixture)
    for _ in range(4):
        assert worker.tick(engine, settings)
    established = mappings(engine, run_id)
    writes_before_denial = list(fixture.calls)

    denial = ("/bases/p_test", 403)
    if denial_point == "before_step":
        fixture.fail_read_once = denial
    else:

        def dispatch_during_denial(_settings, _step, dispatch, *, reference):
            fixture.fail_read_once = denial
            dispatch()
            dispatch()

        with monkeypatch.context() as denied:
            denied.setattr(worker, "execute_confirmed_step", dispatch_during_denial)
            assert worker.tick(engine, settings)

    assert drive(engine, settings, owner, run_id) == "PAUSED"
    snapshot = run_snapshot(engine, run_id, owner)
    assert snapshot["reason"] == "target_revalidation_failed"
    assert snapshot["failure_receipt"] == {
        "step_key": "table:followups",
        "status": 403,
        "request_id": "fixture-read-403",
    }
    assert not snapshot["reconciliation_required"]
    assert mappings(engine, run_id) == established
    assert fixture.calls == writes_before_denial

    assert (
        resume_run(engine, run_id, owner, str(uuid4()))["resume_result"] == "accepted"
    )
    assert drive(engine, settings, owner, run_id) == "COMPLETED"
    assert (
        mappings(engine, run_id)["customers"]["platform_id"]
        == established["customers"]["platform_id"]
    )
    assert fixture.calls.count("/bases/p_test/tables") == 2


@pytest.mark.parametrize("ack_saved", [False, True], ids=["before_ack", "after_ack"])
def test_reopened_worker_checks_durable_receipt_and_never_resends_the_write(
    queued_build, monkeypatch, ack_saved
):
    engine, settings, owner, run_id = queued_build
    fixture = MetaContract()
    wire_contract(monkeypatch, fixture)
    for _ in range(4):
        assert worker.tick(engine, settings)
    assert mappings(engine, run_id)["customers"]["platform_id"] == "m_1"

    class WorkerStopped(BaseException):
        pass

    save_receipt = worker.ledger.change_receipt

    def stop_at_ack(engine, attempt, before, after, **details):
        if (before, after) == ("SENDING", "ACK"):
            if ack_saved:
                assert save_receipt(engine, attempt, before, after, **details)
            raise WorkerStopped
        return save_receipt(engine, attempt, before, after, **details)

    with monkeypatch.context() as stopping:
        stopping.setattr(worker.ledger, "change_receipt", stop_at_ack)
        with pytest.raises(WorkerStopped):
            worker.tick(engine, settings)
    assert set(fixture.tables) == {"m_1", "m_2"}
    writes_at_stop = list(fixture.calls)
    engine.dispose()

    reopened = create_database_engine(settings.database_path)
    try:
        step, receipt = next_step(reopened, run_id)
        assert step["step_key"] == "table:followups"
        assert receipt["dispatch_state"] == ("ACK" if ack_saved else "SENDING")
        if ack_saved:
            assert receipt["api_status"] == 200
            assert receipt["api_receipt"]["id"] == "m_2"
            fixture.fail_read_once = ("/bases/p_test/tables/m_2", 503)
        assert worker.tick(reopened, settings)
        snapshot = run_snapshot(reopened, run_id, owner)
        assert snapshot["state"] == "PAUSED"
        assert fixture.calls == writes_at_stop
        assert mappings(reopened, run_id)["customers"]["platform_id"] == "m_1"
        assert "followups" not in mappings(reopened, run_id)
        assert snapshot["reconciliation_required"] is not ack_saved
        resumed = resume_run(reopened, run_id, owner, str(uuid4()))
        if ack_saved:
            assert snapshot["failure_receipt"] == {
                "step_key": "table:followups",
                "status": 503,
                "request_id": "fixture-read-503",
            }
            assert resumed["resume_result"] == "accepted"
            assert worker.tick(reopened, settings)
            assert mappings(reopened, run_id)["followups"]["platform_id"] == "m_2"
            assert fixture.calls == writes_at_stop
            assert drive(reopened, settings, owner, run_id) == "COMPLETED"
            events, _ = read_events(reopened, run_id, owner, 0)
            (pause,) = [
                event for event in events if event["event_type"] == "run_interrupted"
            ]
            assert (
                pause["public_payload_json"]["failure_receipt"]
                == snapshot["failure_receipt"]
            )
        else:
            assert snapshot["reason"] == "write_outcome_unknown"
            assert resumed["resume_result"] == "reconciliation_required"
            assert not worker.tick(reopened, settings)
        assert fixture.calls.count("/bases/p_test/tables") == 2
    finally:
        reopened.dispose()
