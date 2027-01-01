# Higher-capacity model recommendations

## Decision

Start with the existing local pipeline and measure it on a genuine slide-and-webcam lecture. For the next experiment, compare Qwen2.5-VL-7B and Qwen3-VL-8B on representative slide changes. Use the API option only when sending selected frames to a provider is acceptable. Keep the codec and hold decoder usable without either option.

The current implementation has local Whisper Small, CLIP ViT-B/32 and Qwen2-VL-2B hooks. Qwen produces optional slide-topic metadata. RGB or CLIP similarity selects speaker anchors. The proposed higher-capacity models, API adapter, OCR and semantic event-driven selection are **not implemented or benchmarked**. The existing Qwen loader is specific to Qwen2-VL and cannot directly load Qwen2.5-VL or Qwen3-VL.

## Local models

| Component | Candidate and role | Approximate resource budget | Expected change |
| --- | --- | --- | --- |
| Vision baseline | [Qwen2-VL-2B-Instruct](https://huggingface.co/Qwen/Qwen2-VL-2B-Instruct) describes a representative image | About 4–5 GB FP16/BF16 weights; allow 6–10 GB GPU memory for short image inference, or 12–16 GB system RAM for CPU | Already smoke-tested on CPU. Suitable for baseline descriptions |
| Vision upgrade | [Qwen2.5-VL-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct) interprets slide layouts, text and diagrams | Roughly 14–16 GB half-precision weights; budget 20–24 GB VRAM, or 8–12 GB for a supported 4-bit setup | Candidate for better descriptions and grounding. Validate small text and equations manually |
| Vision upgrade | [Qwen3-VL-8B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) is a second vision-language candidate | Roughly 16–18 GB half-precision weights; budget 20–24 GB or more VRAM, or 8–12 GB for a supported 4-bit setup | Compare visual reasoning and OCR on the same slides. Larger prompts and image resolution can increase memory substantially |
| Speech | [Whisper Large-v3](https://huggingface.co/Systran/faster-whisper-large-v3) through faster-whisper | Start with 6–10 GB VRAM for GPU inference; CPU INT8 is an alternative with longer runtime and sufficient RAM | Potentially better technical-term and multilingual transcription. Measure word error rate and term recall |
| Faster speech | [Whisper Turbo](https://github.com/openai/whisper#available-models-and-languages) | Plan for several GB of GPU memory; measure with the chosen CTranslate2 conversion and precision | Faster decoder than Large-v3, with possible accuracy trade-offs. Translation quality may be weaker |
| Image matching | [CLIP ViT-L/14](https://huggingface.co/openai/clip-vit-large-patch14) replaces the B/32 embedding model | Roughly 0.8 GB FP16 weights; budget 2–5 GB VRAM for small batches | May distinguish more visual changes, with higher compute cost. Recalibrate cosine thresholds |
| Text extraction | [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) extracts visible slide text | Start with CPU and 4–8 GB RAM for lightweight OCR; larger document models need more | Ground slide changes in recognized text. Evaluate equations, small fonts and false changes separately |

These are engineering estimates for inference, not vendor guarantees. Weight memory is approximately parameter count multiplied by bytes per parameter, before runtime overhead. Image tokens, context length, KV cache, batching, precision and backend all affect peak memory. Quantization requires a compatible backend and can reduce accuracy. CPU inference needs additional system RAM for loading and execution. Measure actual peak memory before committing to hardware. The current code runs the local models on CPU and has no general GPU or quantization configuration for these upgrades.

For a 6 GB GPU, retain the baseline or test quantized models individually after implementing and validating a compatible loader. For unquantized 7B/8B vision experiments, start with a 24 GB GPU and 32–64 GB system RAM. Run model passes sequentially. Allow roughly 20–40 GB free disk for several weight sets, caches and outputs, and more for multiple precision variants.

## API option

An opt-in vision adapter could use [GPT-5.4](https://developers.openai.com/api/docs/models/gpt-5.4) via the [Responses image input guide](https://developers.openai.com/api/docs/guides/images-vision). It accepts images and text and returns text. This model does not directly accept video or audio in the documented interface. Send representative slide frames and optional transcript excerpts, and keep speech recognition local. A smaller API model can be evaluated if cost matters.

The provider handles inference hardware. The application needs an API key, network access and an account with billing. Obtain permission before uploading lecture frames or transcripts. A local-only mode should remain available. The existing CLI does not yet implement this adapter.

The GPT-5.4 model page lists standard input at $2.50 and output at $15 per million tokens. Prices and limits may change. Check the linked page before estimating a run. Image processing contributes to input token usage. Actual output billing can include reasoning tokens.

For illustration, assume 20 requests averaging 1,500 billed input tokens and 300 billed output tokens each. Estimated cost is 30,000 × $2.50 / 1,000,000 + 6,000 × $15 / 1,000,000 = **$0.165**. This is a hypothetical budget, not a measured quote. Higher image detail, reasoning, retries and longer transcripts can increase it. Record actual usage per request.

## Expected performance and how to verify it

The desired gain is more reliable recognition of slide changes, technical terms and meaningful events. A larger model alone does not reduce package size or guarantee smoother playback. Captions may be inaccurate, and computing embeddings for every frame can dominate runtime.

The [local verification](local-model-verification.md) measured 16.61 s for fixed encoding, 128.91 s for CLIP B/32 and 29.31 s for RGB plus Whisper on one 30-second talking-head clip. CLIP produced the same measured reconstruction as fixed anchors. Qwen2-VL-2B took 23.58 s for one frame including loading. These results cannot predict the speed or quality of the proposed models.

Use the following as **experimental targets**, not promised improvements:

| Metric | Suggested target versus baseline | Measurement |
| --- | --- | --- |
| Technical-term recall | +5 percentage points | Manually transcribed reference and term list |
| Slide text accuracy | +5 percentage points | Character accuracy against annotated slide text |
| Missed meaningful transitions | 20% fewer | Annotated slide and bullet changes, with false positives reported |
| Package size | No increase at matched quality, or quantify the trade-off | Total bytes plus separate audio, slide, anchor and metadata bytes |
| Encode/decode latency | Report any increase; set a budget before testing | Wall time, frames per second and peak RAM/VRAM |
| Perceptual continuity | Fewer visible boundary glitches | Blind review of identical clips plus boundary error and A/V sync |

For example, a baseline missing 10 of 50 labeled transitions would need to miss at most 8 to meet the 20% relative reduction target. Report absolute counts and uncertainty alongside percentages. Use multiple lectures and repeat timing runs after warm-up. Compare fixed, cut-only and adaptive selection at matched byte budgets, with the same audio and image settings. Include H.264 and H.265 quality and bitrate baselines.

## Integration sequence

1. Collect consented slide-and-webcam clips with reference transcripts, slide text and transition timestamps.
2. Run the current baseline and log bytes, timing, peak memory and visual errors.
3. Add a model adapter for one larger local VLM or the opt-in API. Sample only representative frames near candidate changes and record the model version, prompt and runtime.
4. Store proposed events with timestamps and supporting frame references. Check against OCR and visual differences before allowing an event to trigger an anchor. Preserve cuts and source audio.
5. Compare fixed, cut-only and event-aware selection on held-out clips. Review false positives and missed events before changing defaults.
6. Add a simple visual inspector showing the source frame, proposed event, selected anchor and reconstructed frame. Make optional model usage and cost visible.

## References

- [Qwen2.5-VL-7B model card](https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct)
- [Qwen3-VL-8B model card](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct)
- [Whisper models and hardware guidance](https://github.com/openai/whisper#available-models-and-languages)
- [faster-whisper runtime and benchmarks](https://github.com/SYSTRAN/faster-whisper)
- [CLIP ViT-L/14 model card](https://huggingface.co/openai/clip-vit-large-patch14)
- [PaddleOCR project](https://github.com/PaddlePaddle/PaddleOCR)
- [GPT-5.4 model and pricing](https://developers.openai.com/api/docs/models/gpt-5.4)
- [OpenAI image input documentation](https://developers.openai.com/api/docs/guides/images-vision)
