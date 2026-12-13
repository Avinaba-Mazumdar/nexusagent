import * as React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vite-plus/test';
import { ObservabilityPanel } from './observability-panel';

describe('ObservabilityPanel Component', () => {
    it('renders token tiles with calculated numbers', () => {
        render(
            <ObservabilityPanel
                logs={[]}
                usage={[
                    {
                        sessionId: 's1',
                        step: 'router',
                        model: 'gemini-2.5-flash',
                        inputTokens: 50,
                        outputTokens: 10,
                        totalTokens: 60
                    },
                    {
                        sessionId: 's1',
                        step: 'answer',
                        model: 'gemini-2.5-pro',
                        inputTokens: 200,
                        outputTokens: 40,
                        totalTokens: 240
                    }
                ]}
                sessionTokens={{ input: 350, output: 70, total: 420 }}
            />
        );

        // Input tokens: 50 + 200 = 250
        expect(screen.getByText('250')).toBeInTheDocument();
        // Output tokens: 10 + 40 = 50
        expect(screen.getByText('50')).toBeInTheDocument();
        // Total tokens: 60 + 240 = 300
        expect(screen.getByText('300')).toBeInTheDocument();
        // Session total: 420
        expect(screen.getByText('420')).toBeInTheDocument();
        // Models listed
        expect(screen.getByText(/gemini-2.5-flash, gemini-2.5-pro/)).toBeInTheDocument();
    });

    it('renders tool calls with tool name, query summary, results count and duration', () => {
        render(
            <ObservabilityPanel
                logs={[]}
                toolCalls={[
                    {
                        tool: 'google_search',
                        args: { queries: ['weather Bengaluru'] },
                        durationMs: 120,
                        resultsCount: 2
                    },
                    {
                        tool: 'hybrid_rag_search',
                        args: { query: 'CursorBench comparison', limit: 5 },
                        durationMs: 45,
                        resultsCount: 5
                    }
                ]}
            />
        );

        expect(screen.getByText('google_search')).toBeInTheDocument();
        expect(screen.getByText('weather Bengaluru')).toBeInTheDocument();
        expect(screen.getByText('120ms')).toBeInTheDocument();

        expect(screen.getByText('hybrid_rag_search')).toBeInTheDocument();
        expect(screen.getByText('CursorBench comparison')).toBeInTheDocument();
        expect(screen.getByText('45ms')).toBeInTheDocument();
    });

    it('renders pipeline stages based on node history', () => {
        render(<ObservabilityPanel logs={[]} nodeHistory={['router', 'chat']} currentNode="chat" />);

        expect(screen.getByText('Router')).toBeInTheDocument();
        expect(screen.getByText('Chat')).toBeInTheDocument();
    });

    it('renders retrieval debugger ranks, cache hit, and verified correction badges', () => {
        render(
            <ObservabilityPanel
                logs={[]}
                grounding="weak"
                groundingFeedback="A cited statement includes numbers not found in the referenced passage."
                cacheHit={true}
                correctionApplied={true}
                citations={[
                    {
                        id: 'cit-1',
                        label: 'S1',
                        chunkId: 'chk-1',
                        documentId: 'doc-1',
                        filename: 'cursor_bench.md',
                        page: null,
                        headerPath: ['CursorBench 4.1'],
                        preview: '| 1 | Gemini 4 Neon Extra High | 65.4% |',
                        similarityScore: 0.032,
                        denseRank: 1,
                        sparseRank: 2,
                        denseScore: 0.91,
                        sparseScore: 0.44
                    }
                ]}
            />
        );

        expect(screen.getByText('Cache hit')).toBeInTheDocument();
        expect(screen.getByText('Verified')).toBeInTheDocument();
        expect(screen.getByText('Retrieval Ranks')).toBeInTheDocument();
        expect(screen.getByText('[S1]')).toBeInTheDocument();
        expect(screen.getByText('cursor_bench.md')).toBeInTheDocument();
        expect(screen.getByText('RRF 0.032')).toBeInTheDocument();
        expect(screen.getByText('Dense #1')).toBeInTheDocument();
        expect(screen.getByText('cos 0.91')).toBeInTheDocument();
        expect(screen.getByText('Lex #2')).toBeInTheDocument();
    });
});
