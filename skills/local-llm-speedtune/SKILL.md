---
name: local-llm-speedtune
description: >-
  Tune local LLM inference speed on Apple Silicon / Ollama for the VBI 14B
  model. Use when the user asks why the model is slow, how to speed up
  generation, what context length or KV-cache settings to use, or how to
  keep answers fast while preserving quality. Covers measured-at-real-depth
  tuning, not empty-context benchmarks.
---

# Local LLM Speed Tuning (Ollama / Apple Silicon)

Goal: fastest *usable* answers on this Mac — not benchmark wins on empty
contexts. Agent workloads resend the whole conversation each turn, so tune
at real context depths.

## Decision order (change one thing, measure, keep only winners)
1. **Context vs quality**: `num_ctx` is the biggest lever. Every +32k context
   costs RAM and slows prefill roughly linearly. Set it to what the task
   needs (4k-8k for chat, 16k-32k for deck/research tasks) — not the max.
2. **KV cache quantization**: `OLLAMA_KV_CACHE_TYPE=q8_0` roughly halves KV
   memory vs f16 with minimal quality loss. q4_0 is faster still but check
   retrieval quality on long docs before keeping.
3. **Flash attention**: `OLLAMA_FLASH_ATTENTION=1` — enable; reduces memory
   bandwidth pressure on long contexts.
4. **Quant choice**: Q4_K_M is the sweet spot for 14B on unified memory.
   Q5/Q6 buy small quality gains for large speed cost — rarely worth it.
5. **Model residency**: keep ONE model loaded (`ollama ps`); unload others.
   A cold 14B load costs 20-60s; a warm one answers immediately.
6. **RAG on/off**: retrieval adds embedding + prompt tokens. For casual
   questions skip it; for NEC/business questions keep it — quality justifies
   the ~1-2s.

## Anti-patterns
- Don't max context "just in case" — it is the #1 slowdown.
- Don't run two local models simultaneously on one Mac.
- Don't trust tok/s at depth-0; measure at ~8k+ prompt tokens.
- Declared context != usable context; verify a long prompt doesn't 400.

## VBI specifics
- Active model: `qwen3:14b` / `vbi-nec-coach` via `inference_router`.
- `/api/ask` supports `use_rag: false` for fast mode — prefer it for general
  chat; keep RAG for domain questions.
- If still slow after tuning: check swap pressure (`sysctl vm.swapusage`),
  close memory-heavy apps, and prefer shorter system prompts.
