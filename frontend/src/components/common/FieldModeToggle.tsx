"use client";

import { Eye } from "lucide-react";
import { useUIStore } from "@/store/uiStore";

export function FieldModeToggle() {
  const fieldMode = useUIStore((s) => s.fieldMode);
  const toggleFieldMode = useUIStore((s) => s.toggleFieldMode);

  return (
    <button type="button" className="field-mode-toggle" aria-pressed={fieldMode} onClick={toggleFieldMode}>
      <Eye size={17} aria-hidden="true" />
      <span>Field mode</span>
      <span className="field-switch" aria-hidden="true" />
    </button>
  );
}
