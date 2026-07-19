#!/usr/bin/env bash
# Phase 4 setup — run from /home/admin/steven
set -e
source venv/bin/activate

# google-genai was added to requirements in Phase 1; ensure installed/current
pip install -q --upgrade google-genai

# Update config.yaml llm section: anthropic -> gemini
python3 - <<'EOF'
import yaml
cfg = yaml.safe_load(open("config.yaml"))
cfg["llm"] = {
    "provider": "gemini",
    "model": "gemini-2.5-flash",
    "max_context_turns": 6,
    "timeout_s": 10,
    "system_prompt": ("You are Steven, a voice assistant. Reply in 1-3 short "
                      "spoken sentences. No markdown, no lists, no emoji."),
}
yaml.safe_dump(cfg, open("config.yaml", "w"), sort_keys=False)
print("config.yaml llm section -> gemini")
EOF

# Verify key present
grep -q GEMINI_API_KEY .env && echo ".env: GEMINI_API_KEY found" \
  || { echo "ERROR: GEMINI_API_KEY missing from .env"; exit 1; }

echo "Phase 4 setup done. Test: python test_llm.py"
