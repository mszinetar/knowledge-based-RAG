"use client"

import { useGraphMode } from "@/lib/graph-mode"
import { NewChatButton } from "@/components/new-chat-button"

export function SiteHeader() {
  const { useGraph, toggleUseGraph } = useGraphMode()

  return (
    <header className="flex items-center justify-between gap-2 px-6 py-3">
      <button
        type="button"
        onClick={toggleUseGraph}
        className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
          useGraph
            ? "border-[#2551DA]/25 bg-[#EDF3FF] text-[#2551DA] hover:bg-[#DCE7FF]"
            : "border-border bg-muted/60 text-muted-foreground hover:bg-muted"
        }`}
      >
        <span
          className={`h-2 w-2 rounded-full ${
            useGraph ? "bg-[#2551DA]" : "bg-muted-foreground/50"
          }`}
        />
        {useGraph ? "Graph + ChromaDB" : "ChromaDB Only"}
      </button>
      <NewChatButton />
    </header>
  )
}