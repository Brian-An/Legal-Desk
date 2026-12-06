"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { MobileHistoryButton } from "@/components/layout/Sidebar";
import { ChatStream } from "@/components/chat/ChatStream";
import { ChatInput } from "@/components/input/ChatInput";
import { QuickActionGrid } from "@/components/input/QuickActionGrid";
import { ExportChatButton } from "@/components/chat/ExportChatButton";
import { useChat } from "@/hooks/useChat";
import { useChatStore } from "@/store/chatStore";

export default function Home() {
  const { sendMessage, conversation, isLoading } = useChat();
  const loadFromStorage = useChatStore((s) => s.loadFromStorage);
  const hasMessages = Boolean(conversation?.messages.length);
  const [composerVersion, setComposerVersion] = useState(0);

  useEffect(() => {
    loadFromStorage();
  }, [loadFromStorage]);

  return (
    <AppShell onNewChat={() => setComposerVersion((version) => version + 1)}>
      <header className={hasMessages ? "workspace-header" : "workspace-header empty-workspace-header"}>
        <MobileHistoryButton />
        {conversation && hasMessages && <>
          <h1 className="workspace-title">{conversation.title}</h1>
          <ExportChatButton conversation={conversation} />
        </>}
      </header>

      <div className={hasMessages ? "chat-workspace" : "welcome-workspace"}>
        {conversation && hasMessages ? (
          <ChatStream
            key={conversation.id}
            messages={conversation.messages}
            isLoading={isLoading}
            onRetry={sendMessage}
          />
        ) : (
          <div className="welcome-intro">
            <h1>What are you researching?</h1>
          </div>
        )}
        <ChatInput key={composerVersion} onSend={sendMessage} isLoading={isLoading} />
        {!hasMessages && <QuickActionGrid onAction={sendMessage} />}
      </div>
    </AppShell>
  );
}
