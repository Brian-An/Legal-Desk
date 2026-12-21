"""Calibrate a reranker abstention cutoff from a retrieval benchmark JSON report."""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from random import Random

from backend.retrieval.citations import is_lookup_only, unambiguous_citation

FALSE_ABSTENTION_LIMIT = 0.10


@dataclass(frozen=True)
class Score:
    id: str
    source_series: str | None  # Unanswerable questions have no labeled source.
    probability: float


@dataclass(frozen=True)
class Point:
    threshold: float
    answerable_flagged: int
    unanswerable_flagged: int
    answerable: int
    unanswerable: int

    @property
    def false_abstention_rate(self) -> float:
        return self.answerable_flagged / self.answerable

    @property
    def unanswerable_flagged_rate(self) -> float:
        return self.unanswerable_flagged / self.unanswerable


def split(scores: list[Score]) -> tuple[list[Score], list[Score]]:
    """Hold out half the primary source series and half the unanswerable question IDs."""
    random = Random(26)
    series = sorted({s.source_series for s in scores if s.source_series is not None})
    unanswerable = sorted(s.id for s in scores if s.source_series is None)
    held_series = set(random.sample(series, len(series) // 2))
    held_unanswerable = set(random.sample(unanswerable, len(unanswerable) // 2))

    calibration, held_out = [], []
    for score in scores:
        if score.source_series in held_series or score.id in held_unanswerable:
            held_out.append(score)
        else:
            calibration.append(score)
    return calibration, held_out


def curve(scores: list[Score]) -> list[Point]:
    answerable = [s.probability for s in scores if s.source_series is not None]
    unanswerable = [s.probability for s in scores if s.source_series is None]
    if not answerable or not unanswerable:
        raise ValueError("Both splits need answerable and unanswerable questions")
    return [
        Point(
            threshold,
            sum(score < threshold for score in answerable),
            sum(score < threshold for score in unanswerable),
            len(answerable),
            len(unanswerable),
        )
        for threshold in (percent / 100 for percent in range(101))
    ]


def operating_point(points: list[Point]) -> Point:
    """Catch as many unanswerable questions as possible, breaking ties toward fewer abstentions."""
    eligible = (p for p in points if p.false_abstention_rate <= FALSE_ABSTENTION_LIMIT)
    return min(eligible, key=lambda p: (-p.unanswerable_flagged, p.answerable_flagged, p.threshold))


def plot_curve(path: Path, held_out: list[Point], selected: Point) -> None:
    from matplotlib.figure import Figure

    fig = Figure(figsize=(6.4, 5), layout="constrained")
    ax = fig.subplots()
    ax.plot(
        [100 * p.false_abstention_rate for p in held_out],
        [100 * p.unanswerable_flagged_rate for p in held_out],
        color="#1d5da0",
        linewidth=2,
        label="Held-out threshold sweep",
    )
    ax.scatter(
        100 * selected.false_abstention_rate,
        100 * selected.unanswerable_flagged_rate,
        color="#a32d21", zorder=3, label=f"Selected threshold ({selected.threshold:.2f})",
    )
    ax.set(
        xlim=(-2, 102), ylim=(-2, 102),
        xticks=range(0, 101, 20), yticks=range(0, 101, 20),
        xlabel="Answerable questions flagged (%)", ylabel="Unanswerable questions flagged (%)",
    )
    ax.grid(alpha=0.25)
    ax.legend(loc="lower right")
    fig.savefig(path, dpi=180)


def _row(name: str, point: Point) -> str:
    return (
        f"| {name} | {point.threshold:.2f} | "
        f"{point.answerable_flagged}/{point.answerable} ({point.false_abstention_rate:.1%}) | "
        f"{point.unanswerable_flagged}/{point.unanswerable} ({point.unanswerable_flagged_rate:.1%}) |"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="JSON output of a reranked benchmark run")
    parser.add_argument("--plot", type=Path, help="save a curve image alongside the report (requires matplotlib)")
    args = parser.parse_args(argv)

    run = json.loads(args.report.read_bytes())
    config = run["config"]
    if not config["rerank_model"]:
        parser.error("The input report must use a reranker")
    scores = []
    lookup_count = empty_context_count = 0
    for row in run["questions"]:
        query = row["question"]
        citation = unambiguous_citation(query)
        if citation and is_lookup_only(query, citation):
            lookup_count += 1
            continue
        if not row["context_tokens"]:
            empty_context_count += 1
            continue
        probability = row.get("rerank_probability")
        if probability is None or not 0 <= probability <= 1:
            parser.error(f"{row['id']} has no valid reranker probability. Rerun the retrieval benchmark.")
        scores.append(Score(row["id"], row["source_series"], probability))

    calibration_scores, held_out_scores = split(scores)
    selected = operating_point(curve(calibration_scores))
    held_out_curve = curve(held_out_scores)
    held_out = held_out_curve[round(100 * selected.threshold)]

    print("# Reranker abstention on the expanded benchmark\n")
    print(f"Model `{config['rerank_model']}` on `{run['corpus']}` with {len(run['questions'])} questions, "
          f"{config['rerank_candidates']} candidates per search, and MMR lambda {config['mmr_lambda']}.")
    print(f"Embedding model `{config['embedding_model']}`, "
          f"context budget {config['context_token_limit']:,} tokens, "
          f"and index fingerprint `{config['index_fingerprint']}`.")
    print(f"Scored {len(scores)} generation-eligible questions, excluding "
          f"{lookup_count} citation-only lookups and {empty_context_count} questions with empty contexts.")
    print("The score is the highest reranker probability among the retained hits across retrieval scopes.")
    print("A question is flagged when its score is strictly below the threshold.\n")
    print("The deterministic split uses seed 26 and holds out half the primary source series "
          "and half the unanswerable question IDs, rounding down.")
    print("Questions with the same primary source series, including historical editions, stay in one split.")
    print("The calibration split selects from thresholds 0.00 to 1.00 in steps of 0.01, "
          f"maximizing unanswerable questions flagged within a {FALSE_ABSTENTION_LIMIT:.0%} "
          "cap on answerable questions flagged.")
    print("Ties favor fewer answerable questions flagged, then the lower threshold.\n")
    print("| Split | Threshold | Answerable flagged | Unanswerable flagged |")
    print("| --- | ---: | ---: | ---: |")
    print(_row("Calibration", selected))
    print(_row("Held out", held_out))
    if args.plot:
        plot_curve(args.plot, held_out_curve, held_out)
        print(f"\n![Held-out curve of unanswerable versus answerable questions flagged]({args.plot.name})")
    print("\nRates are specific to this model, corpus, and retrieval configuration.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
