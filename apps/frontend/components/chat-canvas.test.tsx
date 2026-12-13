import * as React from 'react';
import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vite-plus/test';
import type { ChatConversation, ChatMessageRecord } from '@nexusagent/contracts';
import { apiClient } from '@/lib/api-client';
import { useChatHistory } from '@/hooks/useChatHistory';
import { ChatCanvas } from './chat-canvas';

vi.mock('@/lib/api-client', () => ({ apiClient: vi.fn() }));

function reloadedAnswer(uncited: boolean, grounding: 'grounded' | 'weak' | 'none' = 'grounded'): ChatMessageRecord {
    return {
        id: 'm-1',
        conversationId: 'c-1',
        role: 'assistant',
        content: 'An answer from history',
        createdAt: '2026-01-01T00:00:00Z',
        reflectionSummary: { grounding, citations: [], webSources: [], uncited }
    } as unknown as ChatMessageRecord;
}

const conversation = {
    id: 'c-1',
    userId: 'u1',
    title: 'Chat',
    createdAt: '2026-01-01T00:00:00Z',
    updatedAt: '2026-01-01T00:00:00Z',
    messageCount: 1,
    lastSnippet: ''
} as ChatConversation;

async function renderReloaded(uncited: boolean, grounding: 'grounded' | 'weak' | 'none' = 'grounded') {
    vi.mocked(apiClient).mockResolvedValue({
        conversation,
        messages: [reloadedAnswer(uncited, grounding)]
    } as never);
    const { result } = renderHook(() => useChatHistory({ id: 'u1', isGuest: true }));
    act(() => result.current.handleSelectConversationItem(conversation));
    await waitFor(() => expect(result.current.messages).toHaveLength(1));
    render(
        <ChatCanvas
            mobileActiveTab="chat"
            user={null}
            quotaRemaining={5}
            quotaResetsAt={null}
            messages={result.current.messages}
            isStreaming={false}
            streamedResponse=""
            citations={[]}
            currentNode={null}
            streamingMsgId={null}
            liveStatus=""
            sessionNotice={null}
            onSignIn={vi.fn()}
            scrollContainerRef={React.createRef<HTMLDivElement>()}
            onScroll={vi.fn()}
            onNewChat={vi.fn()}
            onRetry={vi.fn()}
            onCitationClick={vi.fn()}
            onHireMeClick={vi.fn()}
            onSelectPrompt={vi.fn()}
        >
            {null}
        </ChatCanvas>
    );
}

describe('ChatCanvas - uncited warning on a reloaded chat (R6)', () => {
    // useChatHistory shows the localStorage copy of a conversation first, so a transcript cached by an
    // earlier test would be rendered instead of this test's mocked answer.
    beforeEach(() => localStorage.clear());

    it('shows the warning when the saved answer was uncited', async () => {
        await renderReloaded(true);
        expect(screen.getByText('An answer from history')).toBeInTheDocument();
        expect(screen.getByTestId('uncited-warning')).toBeInTheDocument();
    });

    it('shows no warning when the saved answer cited its sources', async () => {
        await renderReloaded(false);
        expect(screen.getByText('An answer from history')).toBeInTheDocument();
        expect(screen.queryByTestId('uncited-warning')).not.toBeInTheDocument();
        expect(screen.queryByTestId('weak-grounding-note')).not.toBeInTheDocument();
    });

    it('shows a weak-match note when the saved answer is not strongly supported', async () => {
        await renderReloaded(false, 'weak');
        expect(screen.getByTestId('weak-grounding-note')).toBeInTheDocument();
    });

    it('renders feedback buttons and sends rating and reason when clicked', () => {
        const onFeedback = vi.fn();
        render(
            <ChatCanvas
                mobileActiveTab="chat"
                user={null}
                quotaRemaining={5}
                quotaResetsAt={null}
                messages={[
                    {
                        id: 'a-1',
                        role: 'assistant',
                        content: 'Gemini 4 Neon scores 92.5 [S1].',
                        query: 'What is Gemini 4 Neon score?',
                        feedback: { rating: 'down' }
                    }
                ]}
                isStreaming={false}
                streamedResponse=""
                citations={[]}
                currentNode={null}
                streamingMsgId={null}
                liveStatus=""
                sessionNotice={null}
                onSignIn={vi.fn()}
                scrollContainerRef={React.createRef<HTMLDivElement>()}
                onScroll={vi.fn()}
                onNewChat={vi.fn()}
                onRetry={vi.fn()}
                onFeedback={onFeedback}
                onCitationClick={vi.fn()}
                onHireMeClick={vi.fn()}
                onSelectPrompt={vi.fn()}
            >
                {null}
            </ChatCanvas>
        );

        fireEvent.click(screen.getByRole('button', { name: 'Helpful answer' }));
        expect(onFeedback).toHaveBeenCalledWith(expect.objectContaining({ id: 'a-1' }), 'up');

        fireEvent.click(screen.getByRole('button', { name: 'Wrong number' }));
        expect(onFeedback).toHaveBeenCalledWith(expect.objectContaining({ id: 'a-1' }), 'down', 'wrong_number');
    });
});
