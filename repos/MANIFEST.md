# Integrated External Playbook & Consulting Repositories

These open-source Markdown repositories are registered in VBI's **Tools, Skills & Repos Hub** (`repos/`) and distilled into `knowledge_library/playbooks/` for offline RAG retrieval:

1. **`getagentseal/founder-playbook`** (820 stars) — `https://github.com/getagentseal/founder-playbook`  
   Distilled into `knowledge_library/playbooks/01_repo_founder_playbook_decision_trees.md` (`diagnose` 5-failure-mode router + 15 distilled business book modules).
2. **`DogInfantry/claude-skill-management-consultant-B1`** (176 stars) — `https://github.com/DogInfantry/claude-skill-management-consultant-B1`  
   Distilled into `knowledge_library/playbooks/02_repo_mbb_cheat_sheets_patterns_gtm.md` (MBB 90-sec Case-Type Cheat Sheets, Canonical Pattern Library, Cross-Industry Transfer, MECE Frameworks).
3. **`goabego/ai-gtm-playbook`** (71 stars) — `https://github.com/goabego/ai-gtm-playbook`  
   Distilled into `knowledge_library/playbooks/02_repo_mbb_cheat_sheets_patterns_gtm.md` (Bullseye 25 Modern GTM Channels).
4. **`avinash201199/founders-kit`** (2,341 stars) — `https://github.com/avinash201199/founders-kit`  
   Curated startup playbooks, legal, equity & pitch reference stack.
5. **`anthropics/skills`** (`repos/anthropics-skills`) — `https://github.com/anthropics/skills`  
   Official skills library (`pptx`, `canvas-design`, `theme-factory`, `brand-guidelines`, `doc-coauthoring`, `frontend-design`, `mcp-builder`). Distilled into `skills/powerpoint-visual-mastery/SKILL.md` and `knowledge_library/playbooks/03_repo_pptx_design_and_mlx_image_gen.md`.
6. **`filipstrand/mflux`** (`repos/mflux-repo`) — `https://github.com/filipstrand/mflux`  
   Native Apple Silicon MLX diffusion engine powering VBI's offline image generation (`z-image-turbo` 4-bit MLX in `.venv_image`, `presentations/image_gen.py`, `scripts/vbi_image_worker.py`).
7. **`GongRzhe/Office-PowerPoint-MCP-Server`** (`repos/office-powerpoint-mcp-server`) — `https://github.com/GongRzhe/Office-PowerPoint-MCP-Server`  
   Reference PowerPoint MCP server architecture & slide/chart/table tooling patterns.

## Re-Clone Locally (if setting up fresh machine)
```bash
mkdir -p repos && cd repos
git clone --depth 1 https://github.com/getagentseal/founder-playbook.git
git clone --depth 1 https://github.com/DogInfantry/claude-skill-management-consultant-B1.git
git clone --depth 1 https://github.com/goabego/ai-gtm-playbook.git
git clone --depth 1 https://github.com/avinash201199/founders-kit.git
git clone --depth 1 https://github.com/anthropics/skills.git anthropics-skills
git clone --depth 1 https://github.com/filipstrand/mflux.git mflux-repo
git clone --depth 1 https://github.com/GongRzhe/Office-PowerPoint-MCP-Server.git office-powerpoint-mcp-server
```
