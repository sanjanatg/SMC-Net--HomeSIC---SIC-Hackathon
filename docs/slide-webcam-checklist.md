# Slide-and-webcam recording checklist

## Prepare the clip

- [ ] Record 30–60 seconds at 16:9, ideally 1280×720 or higher.
- [ ] Place one fixed webcam box in a blank corner of the slides. Aim for roughly 20–25% of the frame area and keep its position constant.
- [ ] Leave that corner blank on every slide. Note its background color and measure the ROI after resizing to 1280×720.
- [ ] Include 2–3 clear slide transitions, a small equation or number, and a brief natural hand gesture.
- [ ] Keep narration audible and avoid covering slide text with captions, controls or notifications.
- [ ] Use a recording you have permission to evaluate. Keep the source and slide deck for reference.

## Encode and inspect

- [ ] Note the slide start frames on the normalized 30 fps timeline. Review automatic detections for missed bullet reveals.
- [ ] Check the first and last frames of each slide, the webcam edges and any occluded text.
- [ ] Encode with manual boundaries, then compare with automatic detection if useful.

```powershell
python -m smc encode lecture.mp4 -o lecture.smc --roi 960,504,288,162 --slide-frames 0,450,900
python -m smc decode lecture.smc -o hold.mp4
python -m smc benchmark lecture.mp4 lecture.smc -o outputs/benchmark
```

Replace the example ROI and frame numbers with measured values. For RIFE, supply the local runtime and v4 model as described in [motion evaluation](motion-evaluation.md).

## Review the results

- [ ] Compare readable text, equations and slide transitions against the source.
- [ ] Review speaker motion, gestures and audio alignment in hold and RIFE outputs.
- [ ] Record total package bytes and logical audio, slide and anchor bytes separately.
- [ ] Record FFmpeg settings, encode and reconstruction time, device memory and actual baseline sizes.
- [ ] Keep a held-out clip for final evaluation. Tune CRF or bitrate if comparing at matched sizes.
