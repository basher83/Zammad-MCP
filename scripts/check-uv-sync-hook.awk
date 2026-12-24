# Validate the repository's block-style pre-commit config without a YAML dependency.
# Reject unsupported repo/hook layouts rather than silently skipping entries.
BEGIN {
    want["entry:"] = "        entry: mise exec -- uv sync --no-active --locked"
    want["language:"] = "        language: system"
    want["always_run:"] = "        always_run: true"
    want["pass_filenames:"] = "        pass_filenames: false"
    want["stages:"] = "        stages: [post-checkout, post-merge, post-rewrite]"
}

# Supported header values are simple plain or quoted scalars, not tags, aliases,
# anchors, multiline strings, or quoted strings containing escape sequences.
function scalar(line, q) {
    sub(/^[^:]*:[[:space:]]*/, "", line)
    sub(/[[:space:]]+#.*$/, "", line)
    sub(/[[:space:]]+$/, "", line)
    q = substr(line, 1, 1)
    if (q == "\"" || q == "\047") {
        if (substr(line, length(line), 1) != q) return ""
        line = substr(line, 2, length(line) - 2)
    }
    if (line !~ /^[[:alnum:]_.-]/ || line ~ /[[:space:]\\]/) return ""
    return line
}

function finish_repo() {
    if (in_repo && (hook_lists != 1 || entries < 1)) bad = 1
    in_repo = in_local = in_hook = in_uv = hook_lists = entries = 0
}

/^[[:space:]]*(#.*)?$/ { next }
/^repos[[:space:]]*:/ {
    finish_repo()
    repos++
    if ($0 !~ /^repos[[:space:]]*:[[:space:]]*(#.*)?$/) bad = 1
    in_repos = 1
    next
}
/^[^[:space:]]/ {
    if ($0 !~ /^[[:alnum:]_-]+[[:space:]]*:/) bad = 1
    finish_repo()
    in_repos = 0
    next
}
!in_repos { next }

/^  -([[:space:]]|$)/ {
    finish_repo()
    in_repo = 1
    if ($0 !~ /^  - repo[[:space:]]*:/ || scalar($0) == "") { bad = 1; next }
    in_local = (scalar($0) == "local")
    next
}
/^    [^[:space:]]/ {
    in_hook = in_uv = 0
    if (!in_repo) bad = 1
    if (/^    hooks[[:space:]]*:[[:space:]]*(#.*)?$/) hook_lists++
    else if ($0 !~ /^    rev[[:space:]]*:/) bad = 1
    next
}
/^      -([[:space:]]|$)/ {
    in_hook = in_uv = 0
    if (!in_repo || hook_lists != 1 || $0 !~ /^      - id[[:space:]]*:/) { bad = 1; next }
    id = scalar($0)
    if (id !~ /^[[:alnum:]_.-]+$/) bad = 1
    entries++
    in_hook = 1
    in_uv = in_local && (id == "uv-sync")
    if (in_uv) hooks++
    next
}
/^        [^[:space:]]/ {
    if (!in_hook) bad = 1
    # A multiline flow value (e.g. args) may end at the property's indentation.
    if (/^        [\]}][[:space:]]*(#.*)?$/) { if (in_uv) bad = 1; next }
    if ($0 !~ /^        [[:alnum:]_-]+[[:space:]]*:/ || /^        id[[:space:]]*:/) { bad = 1; next }
    if (in_uv) {
        # Only the display name and the exact execution fields are permitted.
        # Extra options (e.g. args: [--help]) can silently change hook behavior.
        if ($1 == "name:") next
        if (!($1 in want)) { bad = 1; next }
        seen[$1]++
        if ($0 != want[$1]) bad = 1
    }
    next
}
/^          / { if (!in_hook || in_uv) bad = 1; next }
{ bad = 1 }

END {
    finish_repo()
    for (key in want) if (seen[key] != 1) bad = 1
    exit (repos != 1 || hooks != 1 || bad)
}
