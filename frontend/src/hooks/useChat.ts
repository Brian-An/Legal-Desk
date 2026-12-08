"use client";

import { useCallback } from "react";
import { v4 as uuidv4 } from "uuid";
import { api } from "@/lib/api";
import { useChatStore } from "@/store/chatStore";

export function useChat() {
  const conversation = useChatStore((state) =>
    state.conversations.find(({ id }) => id === state.activeConversationId),
  );
  const isLoading = useChatStore((state) =>
    state.activeConversationId !== null && state.pendingConversationIds.includes(state.activeConversationId),
  );

  const sendMessage = useCallback(async (query: string, failedMessageId?: string) => {
    const state = useChatStore.getState();
    const id = state.activeConversationId ?? state.createConversation();
    const current = useChatStore.getState().conversations.find((item) => item.id === id);
    if (!current || state.pendingConversationIds.includes(id)) return;

    state.setPending(id, true);
    if (failedMessageId) {
      state.removeMessage(id, failedMessageId);
    } else {
      state.addMessage(id, { id: uuidv4(), role: "user", content: query, timestamp: Date.now() });
    }

    try {
      const response = await api.chat({ query, session_id: current.session_id });

      state.addMessage(id, {
        id: uuidv4(),
        role: "assistant",
        content: response.answer,
        timestamp: Date.now(),
        sources: response.sources,
        answer_paragraphs: response.answer_paragraphs,
        evidence_status: response.evidence_status,
        confidence_score: response.confidence_score,
        flags: response.flags,
        disclaimer: response.disclaimer,
        provision: response.provision,
      });
    } catch {
      state.addMessage(id, {
        id: uuidv4(),
        role: "assistant",
        content: "The research request failed. Try again.",
        timestamp: Date.now(),
        failed: true,
      });
    } finally {
      state.setPending(id, false);
    }
  }, []);

  return { sendMessage, conversation, isLoading };
}
