"""Timed transcript and scene summary metadata for SMC manifests."""
import json
import math
from pathlib import Path


def validate_metadata(value, duration):
    if not isinstance(value, dict) or set(value) - {"dialogue", "summary"}:
        raise ValueError("metadata must contain dialogue and/or summary")
    for key, fields, text_field in (
        ("dialogue", ("s", "e"), "w"),
        ("summary", ("t_start", "t_end"), "topic"),
    ):
        entries = value.get(key, [])
        if not isinstance(entries, list):
            raise ValueError(f"{key} must be a list")
        previous = -1.0
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError(f"{key} entry must be an object")
            start, end = (entry.get(field) for field in fields)
            if (any(type(t) not in (int, float) or not math.isfinite(t)
                    for t in (start, end)) or not 0 <= start < end <= duration
                    or start < previous):
                raise ValueError(f"{key} timestamps must be ordered and within the clip")
            if not isinstance(entry.get(text_field), str) or not entry[text_field].strip():
                raise ValueError(f"{key}.{text_field} must be nonempty text")
            previous = start


def load_metadata(path, duration):
    value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    validate_metadata(value, duration)
    return value


def transcribe_local(wav, model_path, duration):
    """Run faster-whisper from an existing local model directory on CPU."""
    from faster_whisper import WhisperModel
    if not Path(model_path).is_dir():
        raise ValueError("Whisper model must be an existing local directory")
    model = WhisperModel(str(model_path), device="cpu", compute_type="int8",
                         local_files_only=True)
    segments, _ = model.transcribe(str(wav), word_timestamps=True)
    words = []
    for segment in segments:
        for word in segment.words or []:
            start = max(0.0, float(word.start))
            end = min(float(duration), float(word.end))
            if word.word.strip() and end > start:
                words.append({"w": word.word.strip(), "s": start, "e": end})
    result = {"dialogue": words}
    validate_metadata(result, duration)
    return result
def summarize_local(slides, frame_count, fps, model_path):
    """Describe slide images with an optional locally installed Qwen2-VL model."""
    if not Path(model_path).is_dir():
        raise ValueError("Qwen model must be an existing local directory")
    import torch
    from PIL import Image
    from transformers import AutoProcessor, Qwen2VLForConditionalGeneration
    processor = AutoProcessor.from_pretrained(model_path, local_files_only=True)
    model = Qwen2VLForConditionalGeneration.from_pretrained(
        model_path, local_files_only=True, torch_dtype="auto").eval()
    result = []
    for index, (frame, path) in enumerate(slides):
        end = slides[index + 1][0] if index + 1 < len(slides) else frame_count
        with Image.open(path) as image:
            messages = [{"role": "user", "content": [
                {"type": "image", "image": image.convert("RGB")},
                {"type": "text", "text": "Give the main topic of this lecture slide in one short phrase. Output only the phrase."}
            ]}]
            prompt = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            inputs = processor(text=[prompt], images=[messages[0]["content"][0]["image"]],
                               return_tensors="pt")
            with torch.inference_mode():
                generated = model.generate(**inputs, max_new_tokens=48, do_sample=False)
            tokens = generated[:, inputs.input_ids.shape[1]:]
            topic = processor.batch_decode(tokens, skip_special_tokens=True,
                                           clean_up_tokenization_spaces=True)[0].strip()
        if topic:
            result.append({"t_start": frame / fps, "t_end": end / fps, "topic": topic})
    return {"summary": result}
