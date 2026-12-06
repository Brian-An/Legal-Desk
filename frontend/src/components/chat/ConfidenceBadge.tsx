import { getConfidenceLevel } from "@/lib/utils";

export function ConfidenceBadge({ score }: { score: number }) {
  const level = getConfidenceLevel(score);
  const label = { high: "Strong source match", medium: "Moderate source match", low: "Weak source match" }[level];

  return <span className="source-match" data-level={level}>{label}</span>;
}
