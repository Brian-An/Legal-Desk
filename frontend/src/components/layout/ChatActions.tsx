"use client";

import { useEffect, useRef, useState } from "react";
import { Ellipsis, Pencil, Pin, PinOff, Trash2 } from "lucide-react";

interface ChatActionsProps {
  triggerId: string;
  title: string;
  pinned?: boolean;
  onRename: () => void;
  onPin: () => void;
  onDelete: () => void;
}

export function ChatActions({ triggerId, title, pinned, onRename, onPin, onDelete }: ChatActionsProps) {
  const trigger = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const menuId = `${triggerId}-menu`;

  useEffect(() => {
    const button = trigger.current;
    const popover = menu.current;
    if (!open || !button || !popover) return;

    const dismiss = () => {
      if (popover.matches(":popover-open")) popover.hidePopover();
    };
    const list = button.closest(".conversation-history");
    list?.addEventListener("scroll", dismiss);
    window.addEventListener("resize", dismiss);
    return () => {
      list?.removeEventListener("scroll", dismiss);
      window.removeEventListener("resize", dismiss);
    };
  }, [open]);

  const runAction = (action: () => void) => {
    menu.current?.hidePopover();
    trigger.current?.focus({ preventScroll: true });
    action();
  };

  const PinIcon = pinned ? PinOff : Pin;
  return (
    <>
      <button
        ref={trigger}
        id={triggerId}
        type="button"
        className="icon-button chat-actions-trigger"
        aria-label={`Actions for ${title}`}
        aria-haspopup="menu"
        aria-expanded={open}
        popoverTarget={menuId}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" && !open) {
            event.preventDefault();
            menu.current?.showPopover();
          }
        }}
      >
        <Ellipsis size={18} aria-hidden="true" />
      </button>
      <div
        ref={menu}
        id={menuId}
        popover="auto"
        className="chat-actions-menu"
        role="menu"
        aria-label={`Actions for ${title}`}
        onToggle={(event) => {
          const isOpen = event.newState === "open";
          setOpen(isOpen);
          if (!isOpen || !trigger.current) return;

          const popover = event.currentTarget;
          const anchor = trigger.current.getBoundingClientRect();
          const { width, height } = popover.getBoundingClientRect();
          const inset = 8;
          popover.style.left = `${Math.max(inset, Math.min(anchor.right - width, window.innerWidth - width - inset))}px`;
          popover.style.top = `${anchor.bottom + height + inset <= window.innerHeight
            ? anchor.bottom + 4
            : Math.max(inset, anchor.top - height - 4)}px`;
          popover.querySelector("button")?.focus({ preventScroll: true });
        }}
        onKeyDown={(event) => {
          if (event.key === "Tab") {
            event.currentTarget.hidePopover();
            return;
          }
          const items = Array.from(event.currentTarget.querySelectorAll("button"));
          const current = items.indexOf(document.activeElement as HTMLButtonElement);
          const last = items.length - 1;
          const next = {
            ArrowDown: (current + 1) % items.length,
            ArrowUp: current <= 0 ? last : current - 1,
            Home: 0,
            End: last,
          }[event.key];
          if (next !== undefined) {
            event.preventDefault();
            items[next]?.focus();
          }
        }}
      >
        <button type="button" role="menuitem" tabIndex={-1} onClick={() => runAction(onRename)}>
          <Pencil size={16} aria-hidden="true" /> Rename
        </button>
        <button type="button" role="menuitem" tabIndex={-1} onClick={() => runAction(onPin)}>
          <PinIcon size={16} aria-hidden="true" /> {pinned ? "Unpin chat" : "Pin chat"}
        </button>
        <hr />
        <button type="button" role="menuitem" tabIndex={-1} className="chat-delete-action" onClick={() => runAction(onDelete)}>
          <Trash2 size={16} aria-hidden="true" /> Delete
        </button>
      </div>
    </>
  );
}
