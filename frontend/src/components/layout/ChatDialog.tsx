"use client";

import { useState } from "react";
import { CHAT_TITLE_LIMIT } from "@/lib/constants";
import { OverlayDialog } from "./OverlayDialog";

interface ChatDialogProps {
  kind: "rename" | "delete";
  title: string;
  onClose: () => void;
  onConfirm: (title: string) => void;
}

export function ChatDialog({ kind, title, onClose, onConfirm }: ChatDialogProps) {
  const [value, setValue] = useState(title);
  const isRename = kind === "rename";
  const label = isRename ? "Rename chat" : "Delete chat";

  return (
    <OverlayDialog className="chat-dialog" label={label} onClose={onClose}>
      <form onSubmit={(event) => {
        event.preventDefault();
        if (isRename && !value.trim()) return;
        onConfirm(value.trim());
      }}>
        <h2>{label}</h2>
        {isRename ? (
          <label className="chat-title-field">
            Chat name
            <input
              value={value}
              maxLength={CHAT_TITLE_LIMIT}
              onChange={(event) => setValue(event.target.value)}
              onFocus={(event) => event.currentTarget.select()}
              required
            />
          </label>
        ) : (
          <p>Delete “{title}” from your chat history?</p>
        )}
        <div className="chat-dialog-actions">
          <button type="button" className="utility-button" onClick={onClose}>Cancel</button>
          <button type="submit" className={isRename ? "chat-dialog-primary" : "chat-dialog-delete"} disabled={isRename && !value.trim()}>
            {isRename ? "Save" : "Delete"}
          </button>
        </div>
      </form>
    </OverlayDialog>
  );
}
