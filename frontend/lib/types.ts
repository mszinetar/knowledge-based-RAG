import type { UIDataTypes, UIMessage } from "ai"

export type ChatUIMessage = UIMessage<
  { createdAt?: number; reasoningDurations?: number[] },
  UIDataTypes
>

export type ChatMessagePart = ChatUIMessage["parts"][number]
export type TextMessagePart = Extract<ChatMessagePart, { type: "text" }>
export type ReasoningMessagePart = Extract<ChatMessagePart, { type: "reasoning" }>
export type SourceUrlPart = Extract<ChatMessagePart, { type: "source-url" }>