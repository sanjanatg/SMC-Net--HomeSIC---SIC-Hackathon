# Speaker lecture test

A 30-second excerpt of Terminology Basics from HCI Lecture was tested with a fixed right-side presenter crop. Source: https://hci-lecture.org/introduction/ . The publisher licenses the material under CC BY-SA 4.0: https://creativecommons.org/licenses/by-sa/4.0/ . The source video and derived media remain local.

## Measured sizes

| Format | Bytes |
| --- | ---: |
| SMC-Net package | 926,653 |
| H.264 MP4 | 1,611,794 |
| H.265 MP4 | 976,775 |

The package was 42.5% smaller than H.264 and 5.1% smaller than H.265 for this excerpt. All baselines used the same AAC audio. H.264 used CRF 23 and H.265 used CRF 28. These settings do not establish equal perceptual quality.

## Configuration

- Source interval 00:15–00:45
- 1280×720, 30 fps, 900 frames
- ROI 780,40,500,616
- Balanced RGB drift gate, automatic slide detection
- 43 anchors, two slide plates
- WebP quality 90, AAC target 24 kbps
- Local encode time approximately 9.13 s and decode time 4.53 s

The initial narrower crop left an edge of the presenter on the slide plate. The wider crop removed the visible artifact in the inspected comparison frame. Hold reconstruction can still make movement appear jerky. This single clip is a preliminary result and does not establish semantic or lip-sync accuracy.
