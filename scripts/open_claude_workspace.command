#!/bin/zsh
cd /Users/anantraj/Desktop/NECCC/V-Business-Intelligence
clear
echo "================================================================"
echo "  CLAUDE CODE + FREELMAPI WORKSPACE (V Business Intelligence)"
echo "================================================================"
echo "  FreeLLMAPI Desktop/Router : http://127.0.0.1:31415 (10.1B/mo)"
echo "  VBI Workstation           : http://127.0.0.1:8001"
echo "  Trained MLX Weights       : models/mlx/vbi-yt-blogs-1.5b-4bit"
echo "  YouTube + Blog Scraper    : scripts/claude_yt_blog_scraper.py"
echo "  MLX LoRA Trainer          : scripts/claude_lora_trainer.py"
echo "================================================================"
echo ""
echo "Tip: Sign in at http://127.0.0.1:31415 to add free provider keys,"
echo "then run: npx freellmapi setup-claude --url http://127.0.0.1:31415 --api-key <KEY>"
echo ""
exec claude
