"""Paired uncertainty estimates for exact-citation retrieval comparisons."""

from random import Random
from typing import TypedDict

Interval = tuple[float, float]


class ScoredQuestion(TypedDict):
    id: str
    recall_at_k: float | None
    first_relevant_rank: int | None
    source_series: str | None


def _percentile_interval(samples: list[float]) -> Interval:
    samples.sort()
    last = len(samples) - 1
    return samples[round(last * 0.025)], samples[round(last * 0.975)]


def bootstrap_comparison(
    runs: list[list[ScoredQuestion]], *, draws: int = 10_000, seed: int = 25,
) -> list[tuple[Interval | None, Interval | None, Interval | None, Interval | None]]:
    """Return recall, MRR, and their paired change from the first run.

    Sample primary source series with replacement to keep correlated questions
    and historical editions together. Within a draw, each answerable question
    gets equal weight, as in the corresponding point estimate.
    """
    baseline = {q["id"]: q["source_series"] for q in runs[0] if q["recall_at_k"] is not None}
    if None in baseline.values():
        raise ValueError("Answerable questions must have a primary source series")
    series_positions = {group: i for i, group in enumerate(sorted(group for group in set(baseline.values()) if group))}
    series_count = len(series_positions)

    def totals(questions: list[ScoredQuestion]) -> list[tuple[int, float, float]]:
        answerable = {q["id"]: q["source_series"] for q in questions if q["recall_at_k"] is not None}
        if answerable != baseline:
            raise ValueError("Benchmark variants must score the same answerable questions and source series")

        counts = [0] * series_count
        recalls = [0.0] * series_count
        reciprocals = [0.0] * series_count
        for question in questions:
            if (recall := question["recall_at_k"]) is not None:
                group = question["source_series"]
                assert group is not None
                index = series_positions[group]
                rank = question["first_relevant_rank"]
                counts[index] += 1
                recalls[index] += recall
                reciprocals[index] += 1 / rank if rank else 0.0
        return list(zip(counts, recalls, reciprocals, strict=True))

    by_run = [totals(questions) for questions in runs]
    if series_count < 2:
        return [(None, None, None, None) for _ in runs]

    random = Random(seed)
    samples = [[] for _ in runs]
    for _ in range(draws):
        drawn = random.choices(range(series_count), k=series_count)
        count = sum(by_run[0][index][0] for index in drawn)
        estimates = [
            (
                sum(groups[index][1] for index in drawn) / count,
                sum(groups[index][2] for index in drawn) / count,
            )
            for groups in by_run
        ]
        recall, mrr = estimates[0]
        for (variant_recall, variant_mrr), variant_samples in zip(estimates, samples, strict=True):
            variant_samples.append((variant_recall, variant_mrr, variant_recall - recall, variant_mrr - mrr))

    return [
        (
            _percentile_interval([score[0] for score in result]),
            _percentile_interval([score[1] for score in result]),
            _percentile_interval([score[2] for score in result]),
            _percentile_interval([score[3] for score in result]),
        )
        for result in samples
    ]
