"use client"

import * as React from "react"

let useGraphState = true
const listeners = new Set<() => void>()

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

function getSnapshot() {
  return useGraphState
}

export function setUseGraph(next: boolean) {
  useGraphState = next
  listeners.forEach((listener) => listener())
}

export function toggleUseGraph() {
  setUseGraph(!useGraphState)
}

export function useGraphMode() {
  const useGraph = React.useSyncExternalStore(
    subscribe,
    getSnapshot,
    getSnapshot
  )
  return { useGraph, toggleUseGraph }
}