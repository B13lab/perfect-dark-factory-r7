@echo off
set CLAUDE_CONFIG_DIR=C:\df\r7\cfg\strategist-claude
set ENABLE_CLAUDEAI_MCP_SERVERS=false
set CLAUDE_CODE_DISABLE_BUNDLED_SKILLS=1
set CLAUDE_CODE_DISABLE_CLAUDE_MDS=1
set CLAUDE_CODE_DISABLE_AUTO_MEMORY=1
set CLAUDE_CODE_AUTO_COMPACT_WINDOW=400000
call "C:\Users\B13\AppData\Roaming\npm\claude.cmd" --disable-slash-commands %*
