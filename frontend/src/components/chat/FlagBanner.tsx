import { AlertTriangle, Clock, MapPin, ShieldAlert } from "lucide-react";
import type { ResponseFlags } from "@/lib/types";

const FLAGS = [
  { key: "USE_OF_FORCE_CAUTION", icon: ShieldAlert, text: "Use of force topic. Check your department’s policy." },
  { key: "LOW_CONFIDENCE", icon: AlertTriangle, text: "Source support is limited. Verify the answer before relying on it." },
  { key: "OUTDATED_POSSIBLE", icon: Clock, text: "A source may be outdated. Check current law." },
  { key: "JURISDICTION_NOTE", icon: MapPin, text: "A source covers a specific jurisdiction. Check which rules apply." },
] as const;

export function FlagBanner({ flags }: { flags: ResponseFlags }) {
  const active = FLAGS.filter(({ key }) => flags[key]);
  if (!active.length) return null;

  return (
    <ul className="answer-flags" aria-label="Answer cautions">
      {active.map(({ key, icon: Icon, text }) => (
        <li key={key}><Icon size={16} aria-hidden="true" /> {text}</li>
      ))}
    </ul>
  );
}
