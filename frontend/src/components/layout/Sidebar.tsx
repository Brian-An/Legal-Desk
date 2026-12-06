"use client";

import { useRef, useState } from "react";
import { Menu, PanelLeftClose, PanelLeftOpen, Pin, SquarePen, X } from "lucide-react";
import { useChatStore } from "@/store/chatStore";
import { useUIStore } from "@/store/uiStore";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { FieldModeToggle } from "@/components/common/FieldModeToggle";
import { APP_NAME } from "@/lib/constants";
import { groupConversations } from "@/lib/utils";
import { ChatActions } from "./ChatActions";
import { ChatDialog } from "./ChatDialog";
import { OverlayDialog } from "./OverlayDialog";

export function MobileHistoryButton() {
  const mobileHistoryOpen = useUIStore((s) => s.mobileHistoryOpen);
  const setMobileHistoryOpen = useUIStore((s) => s.setMobileHistoryOpen);

  return (
    <button
      type="button"
      className="icon-button mobile-history-button"
      aria-label="Open chats"
      aria-haspopup="dialog"
      aria-expanded={mobileHistoryOpen}
      onClick={() => setMobileHistoryOpen(true)}
    >
      <Menu size={21} aria-hidden="true" />
    </button>
  );
}

export function Sidebar({ onNewChat }: { onNewChat: () => void }) {
  const sidebarOpen = useUIStore((s) => s.sidebarOpen);
  const setSidebarOpen = useUIStore((s) => s.setSidebarOpen);
  const mobileHistoryOpen = useUIStore((s) => s.mobileHistoryOpen);
  const setMobileHistoryOpen = useUIStore((s) => s.setMobileHistoryOpen);
  const closeSourcePanel = useUIStore((s) => s.closeSourcePanel);
  const setActiveConversation = useChatStore((s) => s.setActiveConversation);
  const isDesktop = useMediaQuery("(min-width: 1024px)");

  const startNewChat = () => {
    closeSourcePanel();
    setActiveConversation(null);
    onNewChat();
  };

  return (
    <>
      <aside className={sidebarOpen ? "sidebar desktop-sidebar" : "sidebar sidebar-rail desktop-sidebar"} aria-label="Chats">
        {sidebarOpen ? (
          <SidebarContent onNewChat={startNewChat} onClose={() => setSidebarOpen(false)} />
        ) : (
          <>
            <button type="button" className="icon-button" aria-label="Expand chats" onClick={() => setSidebarOpen(true)}>
              <PanelLeftOpen size={20} aria-hidden="true" />
            </button>
            <button type="button" className="icon-button" aria-label="New chat" onClick={startNewChat}>
              <SquarePen size={19} aria-hidden="true" />
            </button>
          </>
        )}
      </aside>
      {mobileHistoryOpen && !isDesktop && (
        <OverlayDialog className="history-drawer" label="Chats" onClose={() => setMobileHistoryOpen(false)}>
          <div className="sidebar">
            <SidebarContent mobile onNewChat={startNewChat} onClose={() => setMobileHistoryOpen(false)} />
          </div>
        </OverlayDialog>
      )}
    </>
  );
}

function SidebarContent({
  mobile = false,
  onNewChat,
  onClose,
}: {
  mobile?: boolean;
  onNewChat: () => void;
  onClose: () => void;
}) {
  const conversations = useChatStore((s) => s.conversations);
  const activeId = useChatStore((s) => s.activeConversationId);
  const setActiveConversation = useChatStore((s) => s.setActiveConversation);
  const renameConversation = useChatStore((s) => s.renameConversation);
  const togglePin = useChatStore((s) => s.toggleConversationPin);
  const deleteConversation = useChatStore((s) => s.deleteConversation);
  const closeSourcePanel = useUIStore((s) => s.closeSourcePanel);
  const fieldMode = useUIStore((s) => s.fieldMode);
  const [dialog, setDialog] = useState<{ id: string; kind: "rename" | "delete" } | null>(null);
  const newChatButton = useRef<HTMLButtonElement>(null);
  const chatToEdit = dialog && conversations.find(({ id }) => id === dialog.id);
  const { pinned, recent } = groupConversations(conversations);
  const groups = [
    { label: "Pinned", items: pinned },
    { label: "Your chats", items: recent },
  ];
  const CloseIcon = mobile ? X : PanelLeftClose;

  return (
    <>
      <div className="sidebar-brand">
        <p>{APP_NAME}</p>
        <button
          type="button"
          className="icon-button sidebar-close"
          aria-label={mobile ? "Close chats" : "Collapse chats"}
          onClick={onClose}
        >
          <CloseIcon size={18} aria-hidden="true" />
        </button>
      </div>
      <div className="sidebar-actions">
        <button
          ref={newChatButton}
          type="button"
          className="new-chat"
          onClick={() => {
            onNewChat();
            if (mobile) onClose();
          }}
        >
          <SquarePen size={17} aria-hidden="true" /> New chat
        </button>
      </div>
      <nav className="conversation-history" aria-label="Chat history" hidden={fieldMode}>
        {groups.map(({ label, items }) => items.length > 0 && (
          <div className="history-group" key={label}>
            <h2>{label}</h2>
            <ul>
              {items.map((conversation) => {
                const triggerId = `${mobile ? "drawer" : "sidebar"}-actions-${conversation.id}`;
                return (
                  <li key={conversation.id} className="history-row" data-active={conversation.id === activeId}>
                    <button
                      type="button"
                      className="history-select"
                      title={conversation.title}
                      aria-current={conversation.id === activeId ? "true" : undefined}
                      onClick={() => {
                        closeSourcePanel();
                        setActiveConversation(conversation.id);
                        if (mobile) onClose();
                      }}
                    >
                      {conversation.pinned && <Pin size={14} aria-hidden="true" />}
                      <span>{conversation.title}</span>
                    </button>
                    <ChatActions
                      triggerId={triggerId}
                      title={conversation.title}
                      pinned={conversation.pinned}
                      onRename={() => setDialog({ id: conversation.id, kind: "rename" })}
                      onPin={() => {
                        togglePin(conversation.id);
                        requestAnimationFrame(() => document.getElementById(triggerId)?.focus({ preventScroll: true }));
                      }}
                      onDelete={() => setDialog({ id: conversation.id, kind: "delete" })}
                    />
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
      <div className="sidebar-footer"><FieldModeToggle /></div>
      {dialog && chatToEdit && (
        <ChatDialog
          kind={dialog.kind}
          title={chatToEdit.title}
          onClose={() => setDialog(null)}
          onConfirm={(title) => {
            if (dialog.kind === "rename") {
              renameConversation(dialog.id, title);
            } else {
              if (dialog.id === activeId) closeSourcePanel();
              deleteConversation(dialog.id);
              requestAnimationFrame(() => newChatButton.current?.focus({ preventScroll: true }));
            }
            setDialog(null);
          }}
        />
      )}
    </>
  );
}
