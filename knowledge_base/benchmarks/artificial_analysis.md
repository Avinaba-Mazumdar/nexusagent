# Artificial Analysis LLM Leaderboard: Intelligence, Speed & Cost

Source URL: https://artificialanalysis.ai/leaderboards/models
Retrieved: 2026-12-10 (with preserved 2026-10-30 baseline rows in Section 4)
Category: Intelligence Index, cost per task, output speed, latency to first chunk / first answer token, time per task
Provenance: compiled from Artificial Analysis leaderboard and individual model pages retrieved on 2026-12-10. Values are as published; nothing was estimated or fabricated. `n/a` means the value was not surfaced in the retrieved leaderboard/model results. Note that Artificial Analysis reports **Time to First Answer Token (s)** (thinking + initial latency) and **Time per Intelligence Index Task (min)** on model pages; standalone single-request **Total Response (s)** is included where published.
Methodology (per the page): Artificial Analysis compares over 250 AI models. The Intelligence Index is the site's composite score; the methodology is described at https://artificialanalysis.ai/faq. Each model appears once per reasoning-effort setting, and the effort is part of the row name.

> [!NOTE]
> "Cost per Task" is the cost of running Artificial Analysis's evaluation tasks, not a price per 1M tokens. "Latency First Answer" (TTFT) includes any thinking time before the first visible answer token, which is why high-effort reasoning settings show latencies of minutes.

---

## 1. Observed Top Leaderboard Entries by Artificial Analysis Intelligence Index (December 2026)

| Observed Rank | Model (effort) | Creator | Context | Intelligence Index | Cost per Task (USD) | Median Output Speed (tok/s) | Latency: First Chunk / First Answer (s) | Time per Task / Total |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Claude Fable 5.2 (Max) | Anthropic | 1M | 65 | $26.54 | 111 | 171.16–233.78 | n/a |
| 2 (tied) | GPT-6.2 Astra (Max) | OpenAI | 1M | 62 | $4.00 | 40 (37–40) | 194.95 | ~17.3 min/task |
| 2 (tied) | Gemini 4 Neon (Xhigh) | Google | 1M | 62 | $6.44 | 105 (103–106) | 52.73 | 22.4–25.3 min/task |
| Top 5 | Claude Fable 5.2 (Xhigh) | Anthropic | 1M | 62 | ~$14.83 | n/a | n/a | n/a |
| Top 5 | Claude Fable 5.2 (High) | Anthropic | 1M | 62 | ~$9.08 | n/a | n/a | n/a |
| Top 5 | GPT-6.2 Astra (Xhigh) | OpenAI | 1M | 62 | $2.52 | n/a | ~53.6 | n/a |
| 4 | Gemini 4 Carbon (High) | Google | 1M | 60 (59 at launch) | $7.76 | 76 (53–94.6) | 70.26–88.33 | 27.0–38.7 min/task |
| Top 10 | GPT-6.2 Astra (High) | OpenAI | 1M | 60 | $2.07 | n/a | ~25.4 | n/a |
| Top 10 | Gemini 4 Neon (High) | Google | 1M | 60 | $3.74 | 106–110 | 51–53 | 15.4 min/task |
| Top 10 | Claude Opus 5.5 (Max) | Anthropic | 1M | 59 | $10.04 | 112–118 | 310–320 | ~25.9 min/task |
| Top 15 | Claude Opus 5.5 (Xhigh) | Anthropic | 1M | 58 | $6.05 | 110–118 | n/a | n/a |
| Top 15 | Gemini 4 Carbon (Medium) | Google | 1M | 58 | $6.59 | ~53 | 20–23 | 22–27+ min/task |
| Top 15 | GPT-6.2 Astra (Medium) | OpenAI | 1M | 57 | $1.62 | n/a | ~4.3 | n/a |
| Top 15 | GPT-6.2 Sol (Max) | OpenAI | 1M | 57 | $1.01 | 58 | 126.12 | n/a |
| Top 20 | Claude Fable 5.2 (Medium) | Anthropic | 1M | 56 | ~$3.80 | n/a | n/a | n/a |
| Top 20 | GPT-6.2 Sol (Xhigh) | OpenAI | 1M | 56 | $0.65 | n/a | n/a | n/a |
| Top 20 | Muse Wonder Full (Max) | Meta | 1M | 56 (50–56) | n/a (subscription only) | n/a | n/a | n/a |
| Top 20 | Claude Sonnet 5.5 (Max) | Anthropic | 1M | 55–56 | $7.67–$10.02 | ~143 | ~242.75 | ~33.2 min/task |
| Top 25 | Gemini 4 Neon (Medium) | Google | 1M | 55 | $1.90 | n/a | n/a | 8.4 min/task |
| Top 25 | GPT-6.2 Sol (High) | OpenAI | 1M | 55 | $0.56 | n/a | n/a | n/a |
| Top 25 | Claude Fable 5.2 (Low) | Anthropic | 1M | 54 | ~$3.10 | n/a | n/a | n/a |
| Top 25 | Gemini 4 Carbon (Low) | Google | 1M | 54 | $7.19 | 47–55 | 12.40–13.9 | ~22.3 min/task |
| Top 25 | Gemini 4 Hydrogen (Xhigh) | Google | 1M | 54 | ~$3.16 | 179–185 (model-wide) | ~40.5 | 13.7–14.2 min/task |
| Top 30 | Claude Sonnet 5.5 (Xhigh) | Anthropic | 1M | 52 | n/a | n/a | n/a | n/a |
| Top 30 | Claude Opus 5.5 (High) | Anthropic | 1M | 52 | $3.46 | 110–118 | n/a | n/a |
| Top 30 | GPT-6.2 Sol (Medium) | OpenAI | 1M | 52 | $0.41 | n/a | n/a | n/a |
| Top 30 | Muse Wonder (Max) | Meta | 1M | 52 (44 earlier) | ~$6.95 | ~85 (85–117) | 26.89–29.24 | 81.77 s total / ~17–19.7 min/task |
| Top 30 | Gemini 4 Argon (High) | Google | 1M | 51 (51–52.6) | $7.06–$7.68 | ~62 | ~43.28 | n/a |
| Top 30 | Gemini 4 Hydrogen (High) | Google | 1M | 51 | ~$1.87 | 179–185 (model-wide) | ~16.7 | ~7.9 min/task |
| Top 30 | GPT-6.1 Terra (Max) | OpenAI | 1.05M | 51 | $0.96 | ~63 | ~177.63 | 15.8–15.9 min/task |

---

## 2. Additional Tracked Models & Effort Variants (December 2026)

| Model (effort) | Creator | Context | Intelligence Index | Cost per Task (USD) | Median Output Speed (tok/s) | Latency: First Chunk / First Answer (s) | Time per Task |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Claude Sonnet 5.5 (High) | Anthropic | 1M | 50 | $1.12 | n/a | n/a | n/a |
| Claude Opus 5.5 (Medium) | Anthropic | 1M | 48 | $2.45 | 110–118 | n/a | n/a |
| Gemini 4 Argon (Medium) | Google | 1M | 48 | n/a | n/a | n/a | n/a |
| MiniMax M4 (Max) | MiniMax | 1M | 47 | $1.74 | ~99 (117–149 runs) | n/a / ~88.68 | ~24.8 min |
| Kimi K3.1 Pro (Default / Max) | Moonshot AI | 1M | 47 | $3.68 | 34 (32–35.9) | ~4.99 / 151.33 | 35.4–37.5 min |
| GPT-6.2 Astra (Low) | OpenAI | 1M | 46 | $0.66 | n/a | ~3.7 | ~2.3 min |
| Grok 4.7 (Xhigh) | xAI | n/a | 46 | n/a | n/a | n/a | n/a |
| GPT-6.1 Terra (Xhigh) | OpenAI | 1.05M | 45 | $0.40 | 50–68 | n/a | n/a |
| Gemini 4 Neon (Low) | Google | 1M | 44 | $0.88 | n/a | n/a | 3.4–3.8 min |
| Qwen 4 Max (Default) | Alibaba | 984K | 43 | $3.27 | 91–96 | 3.87 / 64.89–66.91 | 18.3–19.3 min |
| GPT-6.1 Terra (High) | OpenAI | 1.05M | 43 | $0.26 | 50–68 | n/a | n/a |
| MiniMax M4 (Xhigh) | MiniMax | 1M | 42 | $1.81 | ~86–90 | n/a / 81.29 | n/a |
| GLM 5.4 (Max) | Z.ai | 1M | 42 | $5.08 | ~94–100 | 2.38 / 37.40 | ~14.0 min |
| MiniMax M4 (Medium) | MiniMax | 1M | 41 | $1.43 | 84 | 1.27 / 13.83 | ~23.9 min |
| GPT-6.2 Sol (Low) | OpenAI | 1M | 41 | $0.18 | n/a | n/a | n/a |
| Gemini 4 Hydrogen (Medium) | Google | 1M | 41 | ~$0.80 | 179–185 | n/a | n/a |
| Claude Sonnet 5.5 (Medium) | Anthropic | 1M | 41 | $0.59 | n/a | n/a | n/a |
| Muse Wonder (High) | Meta | 1M | ~41 | ~$4.56 | n/a | n/a | ~12.8 min |
| MiniMax M4 (High) | MiniMax | 1M | 40 | $1.57 | ~99 | 1.22–1.35 / 81.29–81.43 | ~25.9 min |
| MiniMax M4 (Low) | MiniMax | 1M | 40 | $1.32 | ~99 | n/a / 14.05 | 21.2–21.7 min |
| Amazon Ergo (Default) | Amazon | 1M | 38 | $1.67 | ~337–342 | n/a / 14.54 | 6.9 min |
| GPT-6.1 Terra (Medium) | OpenAI | 1.05M | 38 | $0.17 | 50–68 | n/a | n/a |
| Claude Haiku 5.5 (Max) | Anthropic | 1M | 37 (43 in update) | ~$0.41 | ~257 | n/a | 14.6 min |
| GLM 5.4 (High) | Z.ai | 1M | 36 | $3.30 | ~86–88 | n/a / ~13.10 | 10.5–10.9 min |
| Claude Haiku 5.5 (Xhigh) | Anthropic | 1M | 35 | ~$0.25 | n/a | n/a | n/a |
| Claude Opus 5.5 (Low) | Anthropic | 1M | 35 | ~$0.98 | 110–118 | ~4.8 | ~2.9 min |
| DeepSeek V4.1 Flash 1017 (Max) | DeepSeek | 1M | 32 | $0.60 | ~220 | ~0.91 / ~28.29 | 10.5 min |
| Claude Sonnet 5.5 (Low) | Anthropic | 1M | 31 | ~$0.51 | n/a | ~2.95 | ~2.5 min |
| GLM 5.4 (Low) | Z.ai | 1M | 31 | $2.71 | ~78 | n/a / ~6.65 | 9.3–9.6 min |
| Claude Haiku 5.5 (High) | Anthropic | 1M | 30 | ~$0.16 | n/a | n/a | n/a |
| GPT-6.1 Terra (Non-reasoning) | OpenAI | 1.05M | 30 | $0.23 | 50–68 | n/a | n/a |
| MiMo V2.6 Pro (Default) | Xiaomi | 1M | 30 | $0.19–$0.26 | ~53–54 | 5.24–5.7 / 43.6–48.56 | 37.6–38.1 min |
| MiniMax M3.1 Flash (Default) | MiniMax | 1M | 29 | ~$0.49 | ~129–139 | ~1.45 / 44.84–52.70 | 16.6–17.9 min |
| DeepSeek V4.1 Flash 1017 (High) | DeepSeek | 1M | 29 | $0.46 | ~226 | ~0.92 / ~14.79 | 8.2 min |
| GPT-6.1 Terra (Low) | OpenAI | 1.05M | 29 | $0.0713 | 50–68 | n/a | n/a |
| GLM 5.3 Flash (Max) | Z.ai | 1M | 28 | $0.58 | ~51–59 | ~2.56 / 77.01–80.97 | 37.9 min |
| Gemini 4 Hydrogen (Low) | Google | 1M | 27 | ~$0.37 | 179–185 | n/a | ~1.3 min |
| MiMo V2.6 Flash (Default) | Xiaomi | 1M | 27 | ~$0.13 | ~36–37 | ~3.82 / 23.51–37.89 | 59.9–61.0 min |
| Claude Haiku 5.5 (Medium) | Anthropic | 1M | 25 | ~$0.0918 | n/a | n/a | n/a |
| Claude Haiku 5.5 (Low) | Anthropic | 1M | 19 | ~$0.0438 | n/a | n/a | ~2.2 min |
| DeepSeek V4.1 Flash 1017 (Non-reasoning) | DeepSeek | 1M | 19 | $0.43 | ~211 | 0.85–0.87 / 0.85–0.91 | 5.2 min |

---

## 3. Reasoning-Effort Trade-offs (December 2026, Grouped by Model)

Each line lists effort setting: Intelligence Index / Cost per Task / Latency First Answer (where observed).

- **Claude Fable 5.2**: Max 65 / $26.54 / 171.16–233.78 s; Xhigh 62 / ~$14.83; High 62 / ~$9.08; Medium 56 / ~$3.80; Low 54 / ~$3.10.
- **GPT-6.2 Astra**: Max 62 / $4.00 / 194.95 s; Xhigh 62 / $2.52 / ~53.6 s; High 60 / $2.07 / ~25.4 s; Medium 57 / $1.62 / ~4.3 s; Low 46 / $0.66 / ~3.7 s.
- **Gemini 4 Neon**: Xhigh 62 / $6.44 / 52.73 s; High 60 / $3.74 / 51–53 s; Medium 55 / $1.90; Low 44 / $0.88.
- **Gemini 4 Carbon**: High 60 / $7.76 / 70.26–88.33 s; Medium 58 / $6.59 / 20–23 s; Low 54 / $7.19 / 12.40–13.9 s.
- **Claude Opus 5.5**: Max 59 / $10.04 / 310–320 s; Xhigh 58 / $6.05; High 52 / $3.46; Medium 48 / $2.45; Low 35 / ~$0.98 / ~4.8 s.
- **GPT-6.2 Sol**: Max 57 / $1.01 / 126.12 s; Xhigh 56 / $0.65; High 55 / $0.56; Medium 52 / $0.41; Low 41 / $0.18.
- **Claude Sonnet 5.5**: Max 55–56 / $7.67–$10.02 / ~242.75 s; Xhigh 52; High 50 / $1.12; Medium 41 / $0.59; Low 31 / ~$0.51 / ~2.95 s.
- **Gemini 4 Hydrogen**: Xhigh 54 / ~$3.16 / ~40.5 s; High 51 / ~$1.87 / ~16.7 s; Medium 41 / ~$0.80; Low 27 / ~$0.37.
- **GPT-6.1 Terra**: Max 51 / $0.96 / ~177.63 s; Xhigh 45 / $0.40; High 43 / $0.26; Medium 38 / $0.17; Non-reasoning 30 / $0.23; Low 29 / $0.0713.
- **MiniMax M4**: Max 47 / $1.74 / ~88.68 s; Xhigh 42 / $1.81 / 81.29 s; Medium 41 / $1.43 / 13.83 s; High 40 / $1.57 / 81.29–81.43 s; Low 40 / $1.32 / 14.05 s.
- **GLM 5.4**: Max 42 / $5.08 / 37.40 s; High 36 / $3.30 / ~13.10 s; Low 31 / $2.71 / ~6.65 s.
- **Claude Haiku 5.5**: Max 37 / ~$0.41; Xhigh 35 / ~$0.25; High 30 / ~$0.16; Medium 25 / ~$0.0918; Low 19 / ~$0.0438.
- **DeepSeek V4.1 Flash 1017**: Max 32 / $0.60 / ~28.29 s; High 29 / $0.46 / ~14.79 s; Non-reasoning 19 / $0.43 / 0.85–0.91 s.

---

## 4. Prior Baseline Models (2026-10-30 Snapshot — Preserved)

These earlier models appeared in the 2026-10-30 Top 30 snapshot and are preserved for historical comparison:

| Oct 30 Rank | Model (effort) | Creator | Context | Intelligence Index | Cost per Task (USD) | Median Output Speed (tok/s) | Latency First Chunk (s) | Total Response (s) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 4 | GPT-6 Astra (max) | OpenAI | 1M | 57 | $6.24 | 79 | 237.39 | 243.74 |
| 5 | GPT-6 Astra (xhigh) | OpenAI | 1M | 55 | $3.66 | 64 | 128.16 | 135.99 |
| 6 | GPT-6 Astra (high) | OpenAI | 1M | 55 | $3.24 | 62 | 37.83 | 45.86 |
| 7 | GPT-6.1 Sol (max) | OpenAI | 1M | 55 | $1.27 | 81 | 277.18 | 283.35 |
| 9 | GPT-6.1 Sol (xhigh) | OpenAI | 1M | 52 | $0.76 | 67 | 106.94 | 114.42 |
| 11 | GPT-6 Astra (medium) | OpenAI | 1M | 51 | $2.73 | 58 | 3.76 | 12.32 |
| 14 | GPT-6.1 Sol (high) | OpenAI | 1M | 50 | $0.59 | 65 | 33.88 | 41.52 |
| 16 | Claude Fable 5.1 (xhigh with fallback) | Anthropic | 1M | 50 | $10.85 | 63 | 70.91 | 78.89 |
| 18 | Claude Fable 5.1 (max with fallback) | Anthropic | 1M | 49 | $12.99 | 65 | 218.04 | 225.67 |
| 20 | Claude Fable 5.1 (high with fallback) | Anthropic | 1M | 47 | $7.54 | 57 | 8.51 | 17.27 |
| 21 | GPT-6.1 Sol (medium) | OpenAI | 1M | 46 | $0.36 | 53 | 4.27 | 13.74 |
| 25 | GPT-6 Astra (low) | OpenAI | 1M | 43 | $1.42 | 58 | 1.98 | 10.61 |
| 26 | Claude Fable 5.1 (medium with fallback) | Anthropic | 1M | 43 | $5.56 | 56 | 3.90 | 12.78 |
| 29 | Claude Fable 5.1 (low with fallback) | Anthropic | 1M | 38 | $4.47 | 55 | 2.15 | 11.28 |

---

## 5. Observations From the Tables

These follow directly from the numbers above; they are not claims made by Artificial Analysis.

- **Claude Fable 5.2 (Max)** holds the highest Intelligence Index at **65** ($26.54/task), followed by **GPT-6.2 Astra (Max)** ($4.00/task) and **Gemini 4 Neon (Xhigh)** ($6.44/task) tied at **62**.
- **GPT-6.2 Sol (Max)** reaches **57** at **$1.01/task**, offering the lowest cost per task among models scoring 55+.
- **Amazon Ergo** delivers the fastest observed median output speed at **~337–342 tok/s** (Index 38, $1.67/task, 6.9 min/task), followed by **Claude Haiku 5.5** (~257 tok/s) and **DeepSeek V4.1 Flash 1017** (~211–226 tok/s).
- **MiMo V2.6 Flash** (~$0.13/task) and **MiMo V2.6 Pro** ($0.19–$0.26/task) have the lowest cost per task among the tracked challenger models, though with longer task durations (~60 min and ~38 min respectively).
