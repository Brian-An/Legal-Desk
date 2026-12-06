"use client";

import { Sidebar } from "./Sidebar";
import { SourcePanel } from "./SourcePanel";

export function AppShell({ children, onNewChat }: { children: React.ReactNode; onNewChat: () => void }) {
  return (
    <div className="app-shell">
      <Sidebar onNewChat={onNewChat} />
      <main className="workspace">{children}</main>
      <SourcePanel />
    </div>
  );
}
