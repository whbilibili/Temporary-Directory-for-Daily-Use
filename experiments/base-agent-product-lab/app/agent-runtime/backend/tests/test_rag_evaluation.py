import copy
import hashlib
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from agent_server.rag import evaluate as evaluation
from agent_server.rag.bm25 import RetrievedChunk, compute_corpus_version
from agent_server.rag.hybrid import HybridResult, RetrieverRegistry
from agent_server.rag.vector import DeterministicEmbedder


@pytest.fixture
def inputs():
    config = evaluation.EvalConfig.model_validate_json(evaluation.DEFAULT_CONFIG.read_text())
    chunks = evaluation.load_corpus(config, evaluation.DEFAULT_CONFIG.parent)
    cases = evaluation.load_cases(evaluation.DEFAULT_CONFIG.parent / config.dataset,
                                  chunks, config.corpus_id)
    return config, chunks, cases


class Registry:
    def __init__(self, chunks, rankings=None, *, degraded=False, fail=False):
        self.keyword = SimpleNamespace(corpus_version=compute_corpus_version(chunks))
        self.chunks = chunks
        self.rankings = rankings or {}
        self.degraded = degraded
        self.fail = fail

    def search(self, query, top_k, *, strategy):
        if self.fail:
            raise RuntimeError("secret-key internal-path")
        identifiers = self.rankings.get(query, [])
        by_id = {row["chunk_id"]: row for row in self.chunks}
        hits = [RetrievedChunk.model_validate_json(json.dumps({**by_id[identifier], "score": 1.0}))
                for identifier in identifiers[:top_k]]
        return HybridResult(hits=tuple(hits), degraded=self.degraded)


def test_metric_math_multiple_gold_misses_and_rank_cutoff():
    metrics = evaluation.ranking_metrics(["wrong", "b", "c", "a"], ["a", "b"], 3)
    assert metrics == {"recall_at_k": 0.5, "hit_at_k": 1.0, "reciprocal_rank": 0.5}
    assert evaluation.ranking_metrics(["wrong"], ["gold"], 5) == {
        "recall_at_k": 0.0, "hit_at_k": 0.0, "reciprocal_rank": 0.0,
    }
    assert evaluation.ranking_metrics(["a", "a"], ["a", "b"], 5)["recall_at_k"] == 0.5
    assert evaluation.ranking_metrics(["wrong"], [], 5)["recall_at_k"] is None


def test_empty_denominators_and_nearest_rank_latency():
    summary = evaluation.summarize([])
    assert summary["citation_validity"] is None
    assert summary["refusal_rate"] is None
    assert summary["mrr"] is None
    assert summary["latency_ms"]["p95"] is None
    assert evaluation.latency_summary(list(range(1, 21))) == {"mean": 10.5, "p50": 10, "p95": 19}


async def test_measured_refusal_is_not_copied_from_gold_and_summaries_are_split(inputs):
    config, chunks, cases = inputs
    registry = Registry(chunks, {
        "filter condition matching criteria": ["fixture_grid", "fixture_filter"],
        "formula field computed value": ["fixture_formula"],
        "button action orbital mechanics": ["fixture_button"],
    })
    report = await evaluation.evaluate(registry, chunks, cases, corpus_id=config.corpus_id,
                                       splits=("dev",), embedding="deterministic")
    summary = report["summary"]["bm25"]["dev"]
    assert summary["cases"] == 6 and summary["answerable_cases"] == 4
    assert summary["recall_at_k"] == 0.5 and summary["mrr"] == 0.375
    assert summary["refusal_rate"] == 0.5 and summary["false_refusal_rate"] == 0.5
    assert summary["citation_validity"] == 1.0
    assert len(report["results"]) == 18
    assert report["quality_comparable"] is False
    assert len({row["corpus_version"] for row in report["results"]}) == 1
    assert set(report["summary"]["vector"]) == {"dev"}
    unrelated = next(row for row in report["results"] if row["case_id"] == "dev-06")
    assert unrelated["expected_refusal"] is True and unrelated["refused"] is False


async def test_injected_answerer_sees_no_gold_and_invalid_citation_is_refused(inputs):
    config, chunks, cases = inputs
    registry = Registry(chunks, {cases[0].query: ["fixture_links"]})
    seen = []

    async def answer(messages, hits):
        seen.append((messages, hits))
        return {"answer": "fabricated", "citation_ids": ["nonexistent"]}

    report = await evaluation.evaluate(registry, chunks, cases[:1], corpus_id=config.corpus_id,
                                       splits=("train",), answerer=answer)
    assert len(seen) == 3
    assert all(messages == [{"role": "user", "content": cases[0].query}]
               for messages, _hits in seen)
    assert all(row["refused"] and row["citation_count"] == 0 for row in report["results"])
    assert report["summary"]["hybrid"]["train"]["citation_validity"] is None


async def test_generation_failure_returns_true_sources_without_fake_success(inputs):
    config, chunks, cases = inputs
    registry = Registry(chunks, {cases[0].query: ["fixture_links"]})

    async def fail(messages, hits):
        raise RuntimeError("secret-key internal-path")

    report = await evaluation.evaluate(registry, chunks, cases[:1], corpus_id=config.corpus_id,
                                       splits=("train",), answerer=fail)
    assert all(row["refused"] and row["valid_citation_count"] == 1 for row in report["results"])
    assert "secret-key" not in json.dumps(report)


async def test_degradation_and_retrieval_errors_remain_visible(inputs):
    config, chunks, cases = inputs
    report = await evaluation.evaluate(
        Registry(chunks, {cases[0].query: ["fixture_links"]}, degraded=True), chunks, cases[:1],
        corpus_id=config.corpus_id, splits=("train",), embedding="cached",
    )
    assert report["quality_comparable"] is False
    assert report["summary"]["hybrid"]["train"]["degraded_cases"] == 1
    failed = await evaluation.evaluate(Registry(chunks, fail=True), chunks, cases[:1],
                                       corpus_id=config.corpus_id, splits=("train",))
    assert all(row["error_codes"] == ["retrieval_failed"] for row in failed["results"])
    assert "secret-key" not in json.dumps(failed)


@pytest.mark.parametrize("mutation", ["missing_gold", "wrong_corpus", "duplicate_id", "query_leak"])
def test_dataset_integrity_rejects_invalid_bindings(inputs, mutation):
    config, chunks, cases = inputs
    rows = [case.model_dump() for case in cases]
    if mutation == "missing_gold":
        rows[0]["gold_chunk_ids"] = ["not_present"]
    if mutation == "wrong_corpus":
        rows[0]["corpus_id"] = "other_version"
    if mutation == "duplicate_id":
        rows[1]["case_id"] = rows[0]["case_id"]
    if mutation == "query_leak":
        rows[6]["query"] = "  " + rows[0]["query"].upper() + "  "
    altered = [evaluation.EvalCase(**row) for row in rows]
    with pytest.raises(ValueError):
        evaluation.validate_cases(altered, chunks, config.corpus_id)


@pytest.mark.parametrize("change", [
    {"gold_chunk_ids": []}, {"gold_chunk_ids": ["fixture_links", "fixture_links"]},
    {"query": "   "}, {"expected_refusal": True}, {"split": "unknown"}, {"extra": "forbidden"},
])
def test_case_contract_is_strict(inputs, change):
    _config, _chunks, cases = inputs
    with pytest.raises(ValueError):
        evaluation.EvalCase(**{**cases[0].model_dump(), **change})


async def test_version_drift_and_altered_retrieved_body_fail_run(inputs):
    config, chunks, cases = inputs

    class ChangedRegistry(Registry):
        def search(self, query, top_k, *, strategy):
            result = super().search(query, top_k, strategy=strategy)
            self.keyword.corpus_version = "wrong_version"
            return result

    with pytest.raises(ValueError, match="integrity"):
        await evaluation.evaluate(ChangedRegistry(chunks), chunks, cases[:1],
                                  corpus_id=config.corpus_id, splits=("train",))

    altered = copy.deepcopy(chunks)
    altered[0]["text"] = "tampered content with unchanged identifier"
    with pytest.raises(ValueError, match="integrity"):
        await evaluation.evaluate(Registry(altered, {cases[0].query: ["fixture_links"]}),
                                  chunks, cases[:1], corpus_id=config.corpus_id, splits=("train",))


async def test_mismatched_registry_and_empty_requested_split_are_rejected(inputs):
    config, chunks, cases = inputs
    registry = Registry(chunks)
    registry.keyword.corpus_version = "stale"
    with pytest.raises(ValueError, match="version"):
        await evaluation.evaluate(registry, chunks, cases, corpus_id=config.corpus_id)
    with pytest.raises(ValueError, match="no cases"):
        await evaluation.evaluate(Registry(chunks), chunks, cases[:1], corpus_id=config.corpus_id)


def test_snapshot_is_pinned_by_content_hash(inputs, tmp_path):
    _config, chunks, _cases = inputs
    target = tmp_path / "chunks.jsonl"
    target.write_text("\n".join(json.dumps(row) for row in chunks))
    config = evaluation.EvalConfig(
        corpus_id="snapshot-v1", corpus_kind="recorded_snapshot", dataset="cases.jsonl",
        chunks_path="chunks.jsonl", chunks_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        description="Recorded local snapshot",
    )
    assert evaluation.load_corpus(config, tmp_path) == chunks
    target.write_text(target.read_text() + "\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        evaluation.load_corpus(config, tmp_path)


async def test_translated_query_is_shared_across_strategies_and_keeps_original(inputs):
    config, chunks, cases = inputs
    selected = cases[:1]
    called = []

    async def translate(query):
        called.append(query)
        return "translated link column"

    report = await evaluation.evaluate(
        Registry(chunks, {"translated link column": ["fixture_links"]}), chunks, selected,
        corpus_id=config.corpus_id, splits=("train",), translator=translate,
    )
    assert called == [selected[0].query]
    assert report["query_mode"] == "translated"
    assert all(row["query"] == selected[0].query and row["retrieval_query"] == "translated link column"
               for row in report["results"])


async def test_real_registry_three_strategy_pipeline_is_reproducible(inputs, tmp_path):
    config, chunks, cases = inputs
    registry = RetrieverRegistry(chunks=chunks, storage_path=tmp_path / "qdrant",
                                 embedder=DeterministicEmbedder())
    try:
        first = await evaluation.evaluate(registry, chunks, cases, corpus_id=config.corpus_id,
                                           splits=("dev",), embedding="deterministic")
        second = await evaluation.evaluate(registry, chunks, cases, corpus_id=config.corpus_id,
                                            splits=("dev",), embedding="deterministic")
    finally:
        registry.close()
    assert first["dataset_sha256"] == second["dataset_sha256"]
    assert [(row["hit_ids"], row["refused"]) for row in first["results"]] == [
        (row["hit_ids"], row["refused"]) for row in second["results"]]
    assert all(row["retrieval_count"] == 1 for row in first["results"])
    assert len({row["strategy"] for row in first["results"]}) == 3
    assert any(row["expected_refusal"] and not row["refused"] for row in first["results"])


def test_cli_saves_per_case_artifact_and_defaults_to_dev(inputs, tmp_path):
    report_path = tmp_path / "report.json"
    result = subprocess.run(
        [sys.executable, "-m", "agent_server.rag.evaluate", "--output", str(report_path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(report_path.read_text())
    assert report["splits"] == ["dev"] and len(report["results"]) == 18
    assert report["corpus_kind"] == "synthetic_fixture"
    assert report["embedding"] == "deterministic"
    assert report["quality_comparable"] is False
    assert report["index_build_ms"] >= 0


def test_cli_invalid_input_exits_nonzero_without_internal_path(tmp_path):
    config = tmp_path / "bad.json"
    config.write_text("secret-key invalid JSON")
    result = subprocess.run(
        [sys.executable, "-m", "agent_server.rag.evaluate", "--config", str(config)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "secret-key" not in result.stderr and str(tmp_path) not in result.stderr


@pytest.mark.parametrize("options", [
    {"top_k": 0}, {"top_k": 11}, {"splits": ()}, {"splits": ("dev", "dev")},
    {"strategies": ()}, {"strategies": ("vector", "vector")}, {"strategies": ("made-up",)},
])
async def test_invalid_evaluation_options_fail_before_query(inputs, options):
    config, chunks, cases = inputs
    with pytest.raises(ValueError):
        await evaluation.evaluate(Registry(chunks), chunks, cases,
                                  corpus_id=config.corpus_id, **options)


async def test_invalid_translation_fails_instead_of_becoming_empty_retrieval(inputs):
    config, chunks, cases = inputs

    async def translate(query):
        return " "

    with pytest.raises(ValueError):
        await evaluation.evaluate(Registry(chunks), chunks, cases,
                                  corpus_id=config.corpus_id, translator=translate)


def test_synthetic_corpus_cannot_claim_official_provenance(inputs):
    config, chunks, _cases = inputs
    assert config.corpus_kind == "synthetic_fixture"
    assert all(row["text"].startswith("Synthetic fixture:") for row in chunks)
    assert all(row["content_hash"] == hashlib.sha256(row["text"].encode()).hexdigest()
               for row in chunks)
    assert "not official documentation" in chunks[0]["text"]
