#!/usr/bin/env python3
"""Generate reproducible prior-predictive ranges for ABS metric validation.

The output is a simulation benchmark, not observed ABS history.  It intentionally
uses wide priors because no source tables or event logs are available here.
"""

from __future__ import annotations

import json

import numpy as np


SEED = 20250903
DRAWS = 200_000
REGISTERED_ANCHOR = 1_100
ORG_ANCHOR = 1_300


def q(values: np.ndarray) -> dict[str, float]:
    p10, p25, p50, p75, p90 = np.quantile(values, [0.10, 0.25, 0.50, 0.75, 0.90])
    return {
        "p10": round(float(p10), 3),
        "p25": round(float(p25), 3),
        "p50": round(float(p50), 3),
        "p75": round(float(p75), 3),
        "p90": round(float(p90), 3),
    }


def main() -> None:
    rng = np.random.default_rng(SEED)

    # Adoption chain. These are explicit, deliberately wide expert priors and
    # must be replaced/updated with observed counts when available.
    creator_rate = rng.beta(4, 28, DRAWS)
    creators = rng.binomial(REGISTERED_ANCHOR, creator_rate)
    extra_apps_per_creator = rng.lognormal(np.log(0.45), 0.40, DRAWS)
    total_apps = creators + rng.poisson(creators * extra_apps_per_creator)
    production_share = rng.beta(12, 5, DRAWS)
    production_apps = rng.binomial(total_apps, production_share)
    monthly_effective_share = rng.beta(7, 6, DRAWS)
    monthly_effective_apps = rng.binomial(production_apps, monthly_effective_share)

    activation_rate = rng.beta(10, 10, DRAWS)
    m1_retention_rate = rng.beta(14, 8, DRAWS)

    db_active_probability = rng.beta(14, 4, DRAWS)
    active_db_instances = rng.binomial(10, db_active_probability)

    api_app_share = rng.beta(7, 10, DRAWS)
    active_api_apps = rng.binomial(monthly_effective_apps, api_app_share)

    # Bots-to-ABS adoption model.  Coverage is a bounded proportion, therefore
    # Beta-Binomial is more appropriate than a Gaussian approximation.  The
    # count of distinct workflows per called ABS app is over-dispersed, so the
    # extra-workflow intensity uses a Lognormal-Poisson mixture (Gamma/Poisson-
    # like heavy tail) instead of a fixed multiplier.
    bots_share_of_api_apps = rng.beta(9, 5, DRAWS)
    bots_called_abs_apps = rng.binomial(active_api_apps, bots_share_of_api_apps)
    extra_workflows_per_called_app = rng.lognormal(np.log(0.55), 0.32, DRAWS)
    active_abs_linked_bots_workflows = bots_called_abs_apps + rng.poisson(
        bots_called_abs_apps * extra_workflows_per_called_app
    )

    # A conservative case-based value model. It is not a platform ROI model.
    case_lambda = rng.lognormal(np.log(12), 0.35, DRAWS)
    verified_self_service_cases = rng.poisson(case_lambda)
    saved_pd_per_case = rng.lognormal(np.log(3.5), 0.35, DRAWS)
    verified_saved_dev_pd = verified_self_service_cases * saved_pd_per_case
    delivery_cycle_reduction = rng.beta(12, 6, DRAWS)

    api_success_rate = rng.beta(990, 10, DRAWS)
    webhook_success_rate = rng.beta(975, 25, DRAWS)
    workflow_success_rate = rng.beta(965, 35, DRAWS)
    db_sync_success_rate = rng.beta(980, 20, DRAWS)

    # One reproducible posterior-median-like monthly scenario. It exists only
    # to test downstream formulas and narrative consistency; it is never
    # evidence. Values are frozen so all companion documents share one fixture.
    months = ["2025-07", "2025-08", "2025-09", "2025-10", "2025-11", "2025-12"]
    cumulative_registered = np.array([1104, 1109, 1117, 1120, 1121, 1123])
    new_apps = np.array([17, 19, 17, 21, 13, 21])
    activated_apps = np.array([7, 9, 9, 11, 5, 11])
    monthly_effective = np.array([67, 70, 74, 75, 76, 79])
    active_db_path = np.array([9, 9, 7, 9, 9, 9])
    # The representative path uses posterior-median rates with a constrained
    # growth curve.  This preserves the hard relationship:
    # Bots-called apps <= API-active apps <= MAEA.
    api_share_path = np.array([0.35, 0.36, 0.38, 0.40, 0.42, 0.44])
    active_api_path = np.rint(monthly_effective * api_share_path).astype(int)
    bots_share_of_api_path = np.array([0.70, 0.72, 0.74, 0.76, 0.78, 0.80])
    bots_called_app_path = np.rint(active_api_path * bots_share_of_api_path).astype(int)
    workflows_per_called_app_path = np.array([1.50, 1.50, 1.52, 1.57, 1.60, 1.61])
    bots_workflow_path = np.rint(
        bots_called_app_path * workflows_per_called_app_path
    ).astype(int)
    m1_retained = np.array([4, 5, 7, 8, 4])
    self_service_cases_path = np.array([1, 4, 4, 1, 1, 1])
    saved_pd_path = np.array([2.0, 14.1, 13.4, 3.1, 3.2, 4.0])

    monthly_scenario = []
    for idx, month in enumerate(months):
        monthly_scenario.append(
            {
                "month": month,
                "cumulative_registered": int(cumulative_registered[idx]),
                "new_apps": int(new_apps[idx]),
                "activated_apps_7d": int(activated_apps[idx]),
                "activation_rate": round(float(activated_apps[idx] / new_apps[idx]), 3)
                if new_apps[idx]
                else None,
                "monthly_effective_apps": int(monthly_effective[idx]),
                "m1_retained_numerator": int(m1_retained[idx]) if idx < 5 else None,
                "m1_retained_denominator": int(activated_apps[idx]) if idx < 5 else None,
                "active_db_instances": int(active_db_path[idx]),
                "active_api_apps": int(active_api_path[idx]),
                "bots_called_abs_apps": int(bots_called_app_path[idx]),
                "active_abs_linked_bots_workflows": int(bots_workflow_path[idx]),
                "self_service_cases": int(self_service_cases_path[idx]),
                "verified_saved_dev_pd": float(saved_pd_path[idx]),
            }
        )

    output = {
        "metadata": {
            "seed": SEED,
            "draws": DRAWS,
            "registered_anchor": REGISTERED_ANCHOR,
            "org_anchor": ORG_ANCHOR,
            "warning": "simulation_only_not_observed_history",
        },
        "ranges": {
            "creator_rate": q(creator_rate),
            "estimated_production_apps": q(production_apps),
            "monthly_effective_apps": q(monthly_effective_apps),
            "seven_day_activation_rate": q(activation_rate),
            "m1_retention_rate": q(m1_retention_rate),
            "active_db_instances_of_10": q(active_db_instances),
            "active_api_apps": q(active_api_apps),
            "bots_called_abs_apps": q(bots_called_abs_apps),
            "active_abs_linked_bots_workflows": q(active_abs_linked_bots_workflows),
            "verified_self_service_cases_h2": q(verified_self_service_cases),
            "verified_saved_dev_pd_h2": q(verified_saved_dev_pd),
            "delivery_cycle_reduction": q(delivery_cycle_reduction),
            "api_success_rate": q(api_success_rate),
            "webhook_success_rate": q(webhook_success_rate),
            "workflow_success_rate": q(workflow_success_rate),
            "db_sync_success_rate": q(db_sync_success_rate),
        },
        "synthetic_monthly_scenario": monthly_scenario,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
