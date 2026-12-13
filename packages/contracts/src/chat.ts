import type {
    ChatConversationDetailWire,
    ChatConversationWire,
    ChatHistoryResponseWire,
    ChatMessageWire,
    MessageFeedbackRequestWire,
    MessageFeedbackResponseWire
} from './generated';

export type ChatConversation = ChatConversationWire;
export type ChatMessageRecord = ChatMessageWire;
export type ChatHistoryResponse = ChatHistoryResponseWire;
export type ChatConversationDetailResponse = ChatConversationDetailWire;
export type MessageFeedbackRequest = MessageFeedbackRequestWire;
export type MessageFeedbackResponse = MessageFeedbackResponseWire;
