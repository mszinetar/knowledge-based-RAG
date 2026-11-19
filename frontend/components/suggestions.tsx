"use client"

import * as React from "react"

import { Button } from "@/components/ui/button"

const FEATURED_SUGGESTION = {
  label: "What can I ask?",
  prompt: "What can I ask?",
}

const OTHER_SUGGESTIONS = [
  {
    label: "React ORM & database",
    prompt:
      "What ORM and database should I use for a framework that is based on React?",
  },
  {
    label: "Python API stack",
    prompt: "What should I use to build a Python API?",
  },
  {
    label: "TypeScript technologies",
    prompt: "Which technologies in the knowledge base use TypeScript?",
  },
  {
    label: "FastAPI & SQLAlchemy",
    prompt: "How do FastAPI, SQLAlchemy, and PostgreSQL fit together?",
  },
]

function pickRandom<T>(items: T[], limit: number): T[] {
  const copy = [...items]
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[copy[i], copy[j]] = [copy[j], copy[i]]
  }
  return copy.slice(0, limit)
}

export function Suggestions({
  onSelect,
  count = OTHER_SUGGESTIONS.length + 1,
}: {
  onSelect: (prompt: string) => void
  count?: number
}) {
  const randomSlots = Math.max(0, count - 1)

  const [picked, setPicked] = React.useState(() =>
    OTHER_SUGGESTIONS.slice(0, randomSlots)
  )

  React.useEffect(() => {
    setPicked(pickRandom(OTHER_SUGGESTIONS, randomSlots))
  }, [randomSlots])

  return (
    <div className="flex flex-wrap justify-center gap-2">
      {count > 0 && (
        <Button
          variant="outline"
          size="sm"
          className="border-[#2551DA]/20 bg-[#EDF3FF] font-medium text-[#2551DA] hover:bg-[#DCE7FF] hover:text-[#2551DA]"
          onClick={() => onSelect(FEATURED_SUGGESTION.prompt)}
        >
          {FEATURED_SUGGESTION.label}
        </Button>
      )}
      {picked.map((suggestion) => (
        <Button
          key={suggestion.label}
          variant="outline"
          size="sm"
          onClick={() => onSelect(suggestion.prompt)}
        >
          {suggestion.label}
        </Button>
      ))}
    </div>
  )
}