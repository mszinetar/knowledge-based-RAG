"use client"

import { Button } from "@/components/ui/button"

const suggestions = [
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

export function Suggestions({
  onSelect,
}: {
  onSelect: (prompt: string) => void
}) {
  return (
    <div className="flex flex-wrap justify-center gap-2">
      {suggestions.map((suggestion) => (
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
