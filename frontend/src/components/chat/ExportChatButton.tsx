"use client";

import { useState } from "react";
import { ClipboardCopy, Check, Download } from "lucide-react";
import type { Conversation } from "@/lib/types";
import { formatConversationForReport } from "@/lib/utils";

interface ExportChatButtonProps {
  conversation: Conversation | undefined;
}

export function ExportChatButton({ conversation }: ExportChatButtonProps) {
  const [copyStatus, setCopyStatus] = useState<"idle" | "copied" | "failed">("idle");
  const copied = copyStatus === "copied";

  if (!conversation || conversation.messages.length === 0) return null;

  const getReportText = () => formatConversationForReport(conversation);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(getReportText());
      setCopyStatus("copied");
    } catch {
      setCopyStatus("failed");
    }
    setTimeout(() => setCopyStatus("idle"), 2500);
  };

  const handleDownload = () => {
    const text = getReportText();
    const blob = new Blob([text], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const date = new Date().toISOString().split("T")[0];
    const slug = conversation.title
      .replace(/[^a-zA-Z0-9]+/g, "_")
      .replace(/^_|_$/g, "")
      .substring(0, 40)
      .toLowerCase();
    a.download = `report_${slug}_${date}.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const copyLabel = copied ? "Copied" : copyStatus === "failed" ? "Copy failed" : "Copy chat";
  return (
    <div className="utility-actions">
      <button
        type="button"
        onClick={handleCopy}
        className="utility-button"
        data-copied={copied}
        aria-label={copyLabel}
        title={copyLabel}
      >
        {copied ? <Check size={17} aria-hidden="true" /> : <ClipboardCopy size={17} aria-hidden="true" />}
        <span>{copyLabel}</span>
      </button>
      <button
        type="button"
        onClick={handleDownload}
        className="utility-button"
        aria-label="Download chat as text"
        title="Download chat as text"
      >
        <Download size={17} aria-hidden="true" />
        <span>Download</span>
      </button>
    </div>
  );
}
