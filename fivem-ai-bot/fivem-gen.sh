#!/bin/bash
# fivem-gen.sh - Two-pass FiveM скрипт генератор със self-review
#
# Използване:
#   ./fivem-gen.sh "Build me a police notification system"
#   ./fivem-gen.sh "Build me a robbery alert for /robalert command"
#
# Изискваия:
#   - Ollama инсталиран и пуснат
#   - fivem-bot моделът build-нат (`./setup.sh`)

set -e

USER_PROMPT="$*"

if [ -z "$USER_PROMPT" ]; then
    echo "Използване: ./fivem-gen.sh \"описание на скрипта\""
    exit 1
fi

echo "════════════════════════════════════════"
echo "FiveM Script Generator - Self-Review Mode"
echo "════════════════════════════════════════"
echo ""
echo "Задача: $USER_PROMPT"
echo ""

# ═══════════════════════════════════════════
# PASS 1: Генериране на първоначален код
# ═══════════════════════════════════════════
echo "▸ PASS 1/3: Генериране на код..."
echo ""

DRAFT=$(ollama run fivem-bot "$USER_PROMPT" 2>/dev/null)

echo "$DRAFT" > /tmp/fivem_draft.txt
echo "✓ Draft готов (${#DRAFT} символа)"
echo ""

# ═══════════════════════════════════════════
# PASS 2: Self-review срещу checklist
# ═══════════════════════════════════════════
echo "▸ PASS 2/3: Проверка за грешки..."
echo ""

REVIEW_PROMPT=$(cat <<EOF
You are reviewing FiveM Lua code for bugs. Check the code below against EACH item. For each item, write YES (passes) or NO (fails) with one sentence why.

CODE TO REVIEW:
$DRAFT

CHECKLIST:
1. Is the command with TriggerServerEvent in client.lua (not server.lua)?
2. Are client-only natives (PlayerPedId, GetStreetNameAtCoord, GetStreetNameFromHashKey, AddBlipForCoord) ONLY in client.lua?
3. Does server use TriggerClientEvent('ox_lib:notify', src, {...}) instead of lib.notify?
4. Is lib.notify called with a TABLE (not positional args)?
5. Is there only ONE RegisterCommand for each command name (not duplicated on client and server)?
6. Is the cooldowns table keyed by citizenid (not source)?
7. Is there a playerDropped event handler that cleans the cooldowns table?
8. If Config value is in milliseconds, does code use GetGameTimer() (not os.time())?
9. Is the resource name 'qb-core' (lowercase with dash), not 'QBCore'?
10. Does dependencies list contain ONLY resources actually used in code? (No unused ox_inventory, ox_target, oxmysql)
11. Is the database (oxmysql) actually needed? If no INSERT/SELECT queries exist, oxmysql should NOT be in dependencies.
12. Does every server RegisterNetEvent start with 'local src = source'?

For each number 1-12, respond with format:
1. YES/NO - brief reason
2. YES/NO - brief reason
...etc

At the end, list which numbers failed as: FAILED: 1, 3, 7
Or if all pass: FAILED: NONE
EOF
)

REVIEW=$(ollama run fivem-bot "$REVIEW_PROMPT" 2>/dev/null)

echo "$REVIEW" > /tmp/fivem_review.txt
echo "$REVIEW"
echo ""

# Извлечи failed items
FAILED=$(echo "$REVIEW" | grep -oE "FAILED: [^$]*" | tail -1)

if echo "$FAILED" | grep -q "NONE"; then
    echo "════════════════════════════════════════"
    echo "✓ Всички проверки минаха успешно!"
    echo "════════════════════════════════════════"
    echo ""
    echo "$DRAFT"
    exit 0
fi

# ═══════════════════════════════════════════
# PASS 3: Fix на намерените грешки
# ═══════════════════════════════════════════
echo ""
echo "▸ PASS 3/3: Поправяне на грешки..."
echo ""
echo "Намерени проблеми: $FAILED"
echo ""

FIX_PROMPT=$(cat <<EOF
The following FiveM Lua code has bugs identified by self-review.

ORIGINAL CODE:
$DRAFT

REVIEW FINDINGS:
$REVIEW

TASK: Fix ONLY the issues that were marked NO in the review. Do NOT rewrite from scratch. Preserve structure and naming where possible. Return the complete corrected code for all files (fxmanifest.lua, config.lua, client.lua, server.lua, and schema.sql if database is needed).

Use Example A (no database) from your system prompt if the feature is ephemeral (notifications, alerts, cooldowns). Use Example B (with database) only if data must persist across server restarts.

Output the complete fixed files in the format:
-- === fxmanifest.lua ===
<code>
-- === config.lua ===
<code>
-- === client.lua ===
<code>
-- === server.lua ===
<code>
EOF
)

FINAL=$(ollama run fivem-bot "$FIX_PROMPT" 2>/dev/null)

echo "$FINAL" > /tmp/fivem_final.txt
echo "════════════════════════════════════════"
echo "✓ Финален код (след self-review):"
echo "════════════════════════════════════════"
echo ""
echo "$FINAL"
echo ""
echo "════════════════════════════════════════"
echo "Файлове запазени:"
echo "  /tmp/fivem_draft.txt  - първоначален draft"
echo "  /tmp/fivem_review.txt - review report"
echo "  /tmp/fivem_final.txt  - финална версия"
echo "════════════════════════════════════════"
