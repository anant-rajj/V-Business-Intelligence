---
name: visual-image-generation
description: Offline Apple Silicon MLX image generation for VBI slides, covers, Quick Access, and Web GUI using z-image-turbo 4-bit.
---

# VBI Visual Image Generation (Offline MLX)

VBI includes a lightweight, 100% offline local image-generation engine running on Apple Silicon MLX (`z-image-turbo` 4-bit quantized, ~5.9 GB on disk, 8-step fast inference, isolated in `.venv_image`).

## Memory Coordination Rule (24 GB Unified RAM)
- Ollama (`vbi-coach-qwen:latest`, ~9.3 GB) and MLX image generation MUST NOT stay resident at the same time.
- `presentations/image_gen.py` automatically unloads Ollama before spawning `scripts/vbi_image_worker.py` in `.venv_image`, generates all requested images in a single batch, and exits so 100% of Metal RAM is freed immediately.

## Where Images Work in VBI
1. **Presentation Engine (`presentations/intelligence/orchestrator.py`)**: Automatically generates up to 3 bespoke visuals per deck (Hero Cover + up to 2 non-chart/non-table storytelling slides that specify `image_prompt`).
2. **Web GUI (`ui/index.html` + `ui/static/app.js`)**:
   - Chat/Agent: Ask `"generate an image of ..."` or use Agent tool `generate_image`.
   - Visual Studio tab: Dedicated **AI Visual Studio** card (`POST /api/images/generate`).
3. **VBI Quick Access (`POST /api/v1/quick-access/run`)**: Any image request from `⌘⇧K` Quick Access saves the PNG to `~/Documents/VBI/Images/YYYY/MM/` and returns the path + markdown preview.

## Prompt Engineering Rules for Slide Visuals
- Always describe **composition, subject, lighting, mood, and material texture** (e.g., `"Minimalist editorial photograph of a solar-powered rural microgrid in Himachal Pradesh at golden hour, warm natural light, shallow depth of field"`).
- **NEVER request text, letters, numbers, or labels inside generated images** — PowerPoint renders crisp editable typography natively; AI images should carry atmosphere, architecture, product context, or human/environment storytelling.
- Match aspect ratio to layout: `768x576` for split hero covers, `768x512` for content slide right-half visuals.
