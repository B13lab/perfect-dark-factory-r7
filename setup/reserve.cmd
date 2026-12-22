@echo off
set XDG_CONFIG_HOME=C:\df\r7\cfg\reserve-oc\config
set XDG_DATA_HOME=C:\df\r7\cfg\reserve-oc\data
set XDG_STATE_HOME=C:\df\r7\cfg\reserve-oc\state
set XDG_CACHE_HOME=C:\df\r7\cfg\reserve-oc\cache
set OPENCODE_DISABLE_CLAUDE_CODE=1
set OPENCODE_DISABLE_PROJECT_CONFIG=1
call "C:\Users\B13\AppData\Roaming\npm\opencode.cmd" acp %*
