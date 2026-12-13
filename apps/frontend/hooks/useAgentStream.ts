'use client';

import * as React from 'react';
import type { AgentInvokeResponse, Citation, Grounding, PlanStep, UsageEvent, WebSource } from '@nexusagent/contracts';
import type { LogEntry, TelemetryMetrics } from '@/components/observability-panel';

import { API_BASE, notifyUnauthorized } from '@/lib/api-client';

export interface UseAgentStreamOptions {
    onLog?: (entry: LogEntry) => void;
    onMetricUpdate?: (updater: (prev: TelemetryMetrics) => TelemetryMetrics) => void;
    onQuota?: (remaining: number) => void;
    onUsage?: (event: UsageEvent) => void;
    onToolCall?: (call: { tool: string; args: Record<string, unknown> }) => void;
    onToolResult?: (result: { tool: string; chunksRetrieved: number; durationMs?: number | null }) => void;
}

export interface StreamParams {
    query: string;
    sessionId?: string | null;
}

/** Raised for HTTP failures and server-side stream errors so callers can render them. */
export class AgentStreamError extends Error {
    constructor(
        message: string,
        readonly status?: number,
        /** Seconds until quota refills, from the 429 Retry-After header. */
        readonly retryAfterSeconds?: number
    ) {
        super(message);
        this.name = 'AgentStreamError';
    }
}

/**
 * `quotaScope` is the API's X-Quota-Scope header on a 429: `user` is this person's own limit;
 * `network`, `guests` and `service` are shared limits, explained by the server's own message.
 */
export function describeHttpError(status: number, body: string, quotaScope?: string | null): string {
    let detail = body;
    let parsedDetail: string | undefined;
    try {
        const parsed = JSON.parse(body);
        if (typeof parsed?.detail === 'string') detail = parsedDetail = parsed.detail;
    } catch {
        // Plain-text body
    }
    if (status === 429) {
        if (quotaScope && quotaScope !== 'user' && parsedDetail) return parsedDetail;
        return 'Query quota exhausted. Resets every 24 hours.';
    }
    if (status === 401) return 'Your session has expired. Please sign in again.';
    return `Server returned status ${status}: ${detail}`;
}

/** The `done` payload plus the answer text, which arrives only as `token` events. */
export type AgentRunResult = AgentInvokeResponse & { response: string };

/** Parse one SSE block: `event:` name plus all `data:` lines joined with a newline, per the SSE spec. */
export function parseSseBlock(block: string): { eventType: string; data: string } {
    let eventType = 'message';
    const dataLines: string[] = [];
    for (const line of block.split('\n')) {
        if (line.startsWith('event:')) {
            eventType = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
            dataLines.push(line.slice(5).replace(/^ /, ''));
        }
    }
    return { eventType, data: dataLines.join('\n') };
}

export function useAgentStream(options?: UseAgentStreamOptions) {
    const [isStreaming, setIsStreaming] = React.useState(false);
    const [plan, setPlan] = React.useState<PlanStep[]>([]);
    const [currentNode, setCurrentNode] = React.useState<string | null>(null);
    const [nodeHistory, setNodeHistory] = React.useState<string[]>([]);
    const [citations, setCitations] = React.useState<Citation[]>([]);
    const [webSources, setWebSources] = React.useState<WebSource[]>([]);
    const [streamedResponse, setStreamedResponse] = React.useState('');
    const [grounding, setGrounding] = React.useState<Grounding | null>(null);
    const [groundingFeedback, setGroundingFeedback] = React.useState<string | null>(null);
    const [cacheHit, setCacheHit] = React.useState(false);
    const [correctionApplied, setCorrectionApplied] = React.useState(false);

    const abortControllerRef = React.useRef<AbortController | null>(null);

    const cancelStream = React.useCallback(() => {
        if (abortControllerRef.current) {
            abortControllerRef.current.abort();
            abortControllerRef.current = null;
        }
        setIsStreaming(false);
    }, []);

    const startStream = React.useCallback(
        async (params: StreamParams): Promise<AgentRunResult | null> => {
            const { query, sessionId: existingSessionId } = params;

            cancelStream();

            setIsStreaming(true);
            setPlan([]);
            setCurrentNode(null);
            setNodeHistory([]);
            setCitations([]);
            setWebSources([]);
            setStreamedResponse('');
            setGrounding(null);
            setGroundingFeedback(null);
            setCacheHit(false);
            setCorrectionApplied(false);

            const controller = new AbortController();
            abortControllerRef.current = controller;
            const startTime = performance.now();
            options?.onMetricUpdate?.(() => ({ firstTokenMs: null, totalLatencyMs: null }));

            const emitLog = (stage: LogEntry['stage'], message: string) => {
                options?.onLog?.({
                    id: `log-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
                    timestamp: new Date().toLocaleTimeString(),
                    stage,
                    message
                });
            };

            emitLog('ROUTER', `Starting run for: "${query.slice(0, 60)}${query.length > 60 ? '...' : ''}"`);

            try {
                const headers: Record<string, string> = {
                    'Content-Type': 'application/json'
                };

                const response = await fetch(`${API_BASE}/api/agent/stream`, {
                    method: 'POST',
                    headers,
                    credentials: 'include',
                    body: JSON.stringify({
                        query,
                        sessionId: existingSessionId || undefined
                    }),
                    signal: controller.signal
                });

                if (!response.ok) {
                    const errText = await response.text();
                    if (response.status === 401) notifyUnauthorized();
                    const retryAfter = Number(response.headers?.get?.('Retry-After'));
                    throw new AgentStreamError(
                        describeHttpError(response.status, errText, response.headers?.get?.('X-Quota-Scope')),
                        response.status,
                        Number.isFinite(retryAfter) && retryAfter > 0 ? retryAfter : undefined
                    );
                }

                if (!response.body) {
                    throw new AgentStreamError('Response body is null');
                }

                const reader = response.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let buffer = '';
                let receivedFirstToken = false;
                let serverError: string | null = null;
                let finalDonePayload: AgentInvokeResponse | null = null;
                let answer = '';

                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;

                    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');
                    const events = buffer.split('\n\n');
                    buffer = events.pop() || '';

                    for (const eventBlock of events) {
                        if (!eventBlock.trim()) continue;

                        const { eventType, data: dataStr } = parseSseBlock(eventBlock);
                        if (!dataStr) continue;

                        try {
                            const data = JSON.parse(dataStr);

                            switch (eventType) {
                                case 'start':
                                    if (typeof data.quotaRemaining === 'number') {
                                        options?.onQuota?.(data.quotaRemaining);
                                    }
                                    emitLog('ROUTER', `Session ${data.sessionId.slice(0, 8)} started`);
                                    break;

                                case 'node_start':
                                    setCurrentNode(data.node);
                                    setNodeHistory((prev) => (prev.includes(data.node) ? prev : [...prev, data.node]));
                                    emitLog('INFERENCE', `Running step: ${data.node}`);
                                    break;

                                case 'plan':
                                    if (Array.isArray(data.plan)) {
                                        setPlan(data.plan);
                                        emitLog('ROUTER', `Planned ${data.plan.length} steps`);
                                    }
                                    break;

                                case 'usage':
                                    options?.onUsage?.(data as UsageEvent);
                                    emitLog('INFERENCE', `${data.step}: ${data.inputTokens} in / ${data.outputTokens} out (${data.model})`);
                                    break;

                                case 'tool_call': {
                                    options?.onToolCall?.({ tool: data.tool, args: data.arguments });
                                    if (data.tool === 'google_search') {
                                        const queries = data.arguments?.queries ? data.arguments.queries.join(', ') : '';
                                        emitLog('RAG', `Google Search: "${queries}"`);
                                    } else if (data.tool === 'web_search') {
                                        const query = data.arguments?.query ?? '';
                                        emitLog('RAG', `Web search: "${query}"`);
                                    } else {
                                        const scope = data.arguments?.documentScoped ? 'the selected document' : 'all sources';
                                        emitLog('RAG', `Calling ${data.tool} over ${scope} (top ${data.arguments?.limit ?? '?'})`);
                                    }
                                    break;
                                }

                                case 'tool_result':
                                    options?.onToolResult?.({
                                        tool: data.tool,
                                        chunksRetrieved: data.chunksRetrieved ?? 0,
                                        durationMs: data.durationMs
                                    });
                                    if (data.error) {
                                        emitLog('RAG', `Tool ${data.tool} failed: ${data.error}`);
                                    } else if (
                                        (data.tool === 'hybrid_rag_search' || data.tool === 'query_benchmark_metrics') &&
                                        Array.isArray(data.citations)
                                    ) {
                                        setCitations(data.citations);
                                        emitLog(
                                            'RAG',
                                            `Retrieved ${data.chunksRetrieved ?? data.citations.length} source chunks (${data.durationMs ?? '?'}ms)`
                                        );
                                        for (const w of data.injectionWarnings ?? []) {
                                            emitLog('RAG', `Warning: ${w.filename} matched an injection pattern and was withheld (${w.reason}).`);
                                        }
                                    } else if (data.tool === 'google_search') {
                                        emitLog('RAG', `Google Search found ${data.chunksRetrieved ?? 0} sources (${data.durationMs ?? '?'}ms)`);
                                    } else if (data.tool === 'web_search') {
                                        if (Array.isArray(data.webSources)) {
                                            setWebSources((prev) => {
                                                const existingUrls = new Set(prev.map((s) => s.url));
                                                const newSources = data.webSources.filter((s: { url: string }) => !existingUrls.has(s.url));
                                                return [...prev, ...newSources];
                                            });
                                            emitLog('RAG', `Web search found ${data.webSources.length} sources (${data.durationMs ?? '?'}ms)`);
                                        }
                                    }
                                    break;

                                case 'grounding':
                                    setGrounding(data.grounding);
                                    emitLog('INFERENCE', data.feedback || `Grounding: ${data.grounding}`);
                                    break;

                                case 'token':
                                    if (data.token) {
                                        answer += data.token;
                                        setStreamedResponse(answer);
                                        if (!receivedFirstToken) {
                                            receivedFirstToken = true;
                                            const firstTokenMs = Math.round(performance.now() - startTime);
                                            options?.onMetricUpdate?.((prev) => ({ ...prev, firstTokenMs }));
                                        }
                                    }
                                    break;

                                case 'done': {
                                    if (typeof data.quotaRemaining === 'number') options?.onQuota?.(data.quotaRemaining);
                                    finalDonePayload = data as AgentInvokeResponse;
                                    if (data.plan !== undefined) setPlan(data.plan);
                                    if (data.citations !== undefined) setCitations(data.citations);
                                    if (data.webSources !== undefined) setWebSources(data.webSources);
                                    if (data.grounding) setGrounding(data.grounding);
                                    if (data.groundingFeedback !== undefined) setGroundingFeedback(data.groundingFeedback ?? null);
                                    if (typeof data.cacheHit === 'boolean') setCacheHit(data.cacheHit);
                                    if (typeof data.correctionApplied === 'boolean') setCorrectionApplied(data.correctionApplied);
                                    if (data.nodeHistory) setNodeHistory(data.nodeHistory);
                                    if (data.cacheHit) emitLog('RAG', 'Served from semantic cache (0 inference tokens)');
                                    if (data.model) emitLog('INFERENCE', `Answered by ${data.model}`);
                                    const totalLatencyMs = Math.round(performance.now() - startTime);
                                    options?.onMetricUpdate?.((prev) => ({ ...prev, totalLatencyMs }));
                                    emitLog('STREAM', `Run finished in ${totalLatencyMs}ms`);
                                    break;
                                }

                                case 'error':
                                    serverError = data.error || 'Unknown SSE stream error';
                                    emitLog('ROUTER', `Stream error: ${data.error}`);
                                    break;
                            }
                        } catch (parseErr) {
                            console.error('Failed to parse SSE data packet:', parseErr, dataStr);
                        }
                    }
                }

                if (!finalDonePayload) {
                    throw new AgentStreamError(serverError || 'The stream ended before a response was produced.');
                }

                setIsStreaming(false);
                return { ...finalDonePayload, response: answer };
            } catch (err: unknown) {
                if (err instanceof Error && err.name === 'AbortError') {
                    emitLog('STREAM', 'Run cancelled');
                    return null;
                }
                setIsStreaming(false);
                throw err;
            }
        },
        [cancelStream, options]
    );

    return {
        isStreaming,
        plan,
        currentNode,
        nodeHistory,
        citations,
        webSources,
        streamedResponse,
        grounding,
        groundingFeedback,
        cacheHit,
        correctionApplied,
        startStream,
        cancelStream
    };
}
