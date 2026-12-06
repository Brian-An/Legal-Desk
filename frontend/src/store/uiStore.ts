import { create } from "zustand";
import type { SourceInfo } from "@/lib/types";

interface UIState {
  sidebarOpen: boolean;
  mobileHistoryOpen: boolean;
  activeSource: SourceInfo | null;
  activeQuery: string | null;
  activeQuote: string | null;
  fieldMode: boolean;

  setSidebarOpen: (open: boolean) => void;
  setMobileHistoryOpen: (open: boolean) => void;
  openSourcePanel: (source: SourceInfo, query?: string, quote?: string) => void;
  closeSourcePanel: () => void;
  toggleFieldMode: () => void;
}

export const useUIStore = create<UIState>((set) => ({
  sidebarOpen: true,
  mobileHistoryOpen: false,
  activeSource: null,
  activeQuery: null,
  activeQuote: null,
  fieldMode: false,

  setSidebarOpen: (open) => set({ sidebarOpen: open }),
  setMobileHistoryOpen: (open) => set({ mobileHistoryOpen: open }),
  openSourcePanel: (source, query, quote) =>
    set({ activeSource: source, activeQuery: query ?? null, activeQuote: quote ?? null }),
  closeSourcePanel: () => set({ activeSource: null, activeQuery: null, activeQuote: null }),
  toggleFieldMode: () => {
    set((state) => {
      const fieldMode = !state.fieldMode;
      document.documentElement.classList.toggle("field-mode", fieldMode);
      return { fieldMode };
    });
  },
}));
