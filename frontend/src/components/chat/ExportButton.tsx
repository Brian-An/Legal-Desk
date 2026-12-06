"use client";

import { useState } from "react";
import { Copy, Check } from "lucide-react";
import type { Message } from "@/lib/types";
import { formatForReport } from "@/lib/utils";

interface ExportButtonProps {
  message: Message;
}

export function ExportButton({ message }: ExportButtonProps) {
  const [copyStatus, setCopyStatus] = useState<"idle" | "copied" | "failed">("idle");
  const copied = copyStatus === "copied";

  const handleCopy = async () => {
    const text = formatForReport(message);
    try {
      await navigator.clipboard.writeText(text);
      setCopyStatus("copied");
    } catch {
      setCopyStatus("failed");
    }
    setTimeout(() => setCopyStatus("idle"), 2500);
  };

  return (
    <button type="button" onClick={handleCopy} className="utility-button" data-copied={copied}>
      {copied ? <Check size={15} aria-hidden="true" /> : <Copy size={15} aria-hidden="true" />}
      {copied ? "Copied" : copyStatus === "failed" ? "Copy failed" : "Copy for report"}
    </button>
  );
}
