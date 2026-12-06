import { create } from "zustand";
import { v4 as uuidv4 } from "uuid";
import type { Conversation, Message } from "@/lib/types";
import { CHAT_TITLE_LIMIT, STORAGE_KEY } from "@/lib/constants";
import { deriveTitle } from "@/lib/utils";

interface ChatState {
  conversations: Conversation[];
  activeConversationId: string | null;
  pendingConversationIds: string[];

  createConversation: () => string;
  setActiveConversation: (id: string | null) => void;
  renameConversation: (id: string, title: string) => void;
  toggleConversationPin: (id: string) => void;
  deleteConversation: (id: string) => void;
  addMessage: (conversationId: string, message: Message) => void;
  removeMessage: (conversationId: string, messageId: string) => void;
  setPending: (id: string, pending: boolean) => void;
  loadFromStorage: () => void;
}

export const useChatStore = create<ChatState>((set) => ({
  conversations: [],
  activeConversationId: null,
  pendingConversationIds: [],

  createConversation: () => {
    const id = uuidv4();
    const now = Date.now();
    const conversation: Conversation = {
      id,
      title: "New chat",
      messages: [],
      session_id: uuidv4(),
      created_at: now,
      updated_at: now,
    };
    set((state) => ({
      conversations: [conversation, ...state.conversations],
      activeConversationId: id,
    }));
    return id;
  },

  setActiveConversation: (id) => {
    set({ activeConversationId: id });
  },

  renameConversation: (id, value) => {
    const title = value.trim().slice(0, CHAT_TITLE_LIMIT);
    if (!title) return;
    set((state) => ({
      conversations: state.conversations.map((conversation) =>
        conversation.id === id ? { ...conversation, title, titleEdited: true } : conversation
      ),
    }));
  },

  toggleConversationPin: (id) => set((state) => ({
    conversations: state.conversations.map((conversation) =>
      conversation.id === id ? { ...conversation, pinned: !conversation.pinned } : conversation
    ),
  })),

  deleteConversation: (id) => {
    set((state) => {
      const filtered = state.conversations.filter((c) => c.id !== id);
      return {
        conversations: filtered,
        activeConversationId:
          state.activeConversationId === id
            ? filtered.find((conversation) => conversation.messages.length > 0)?.id ?? null
            : state.activeConversationId,
      };
    });
  },

  addMessage: (conversationId, message) => {
    set((state) => ({
      conversations: state.conversations.map((conv) => {
        if (conv.id !== conversationId) return conv;
        const messages = [...conv.messages, message];
        // Derive title from first user message
        const title =
          !conv.titleEdited && conv.messages.length === 0 && message.role === "user"
            ? deriveTitle(message.content)
            : conv.title;
        return { ...conv, messages, title, updated_at: Date.now() };
      }),
    }));
  },

  removeMessage: (conversationId, messageId) => set((state) => ({
    conversations: state.conversations.map((conversation) =>
      conversation.id === conversationId
        ? { ...conversation, messages: conversation.messages.filter(({ id }) => id !== messageId) }
        : conversation
    ),
  })),

  setPending: (id, pending) => set((state) => ({
    pendingConversationIds: pending
      ? [...state.pendingConversationIds, id]
      : state.pendingConversationIds.filter((pendingId) => pendingId !== id),
  })),

  loadFromStorage: () => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const data = JSON.parse(raw) as {
          conversations: Conversation[];
          activeConversationId: string | null;
        };
        set({
          conversations: data.conversations,
          activeConversationId: data.activeConversationId,
        });
      }
    } catch {
      // Corrupt data — start fresh
    }
  },
}));

useChatStore.subscribe((state, previous) => {
  if (state.conversations === previous.conversations && state.activeConversationId === previous.activeConversationId) return;
  try {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        conversations: state.conversations,
        activeConversationId: state.activeConversationId,
      }),
    );
  } catch {
    // localStorage full or unavailable
  }
});
