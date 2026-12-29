# Git Bash on Windows fixes, sourced by every script and hook. No-op on Linux/macOS/WSL.
# 1) Keep "/subscriptions/..." and sandbox paths like /work as they are (Git Bash would rewrite them into
#    "C:/Program Files/Git/...").
export MSYS_NO_PATHCONV=1
# 2) A pip-installed Azure CLI is a Python script. bash starts it as `python.exe /c/.../Scripts/az`, which with (1)
#    can't open that path; and the script ends in os.execl, which on Windows returns at once with exit code 0 while
#    the real command runs in the background. So run `python.exe -m azure.cli` directly, as pip's az.bat does.
#    (The Microsoft installer's az is a bash wrapper and needs nothing.)
if command -v cygpath >/dev/null 2>&1; then
  _az="$(type -P az 2>/dev/null || true)"
  _l1=""; _l2=""
  [ -n "$_az" ] && { IFS= read -r _l1; IFS= read -r _l2; } < "$_az" 2>/dev/null || true
  case "$_l1" in
    '#!'*[Pp]ython*) _pip=1 ;;                                   # #!C:\Python313\python.exe
    '#!/bin/sh'*) case "$_l2" in *exec*[Pp]ython*) _pip=1 ;; esac ;;   # long-path form: '''exec' "...python.exe" "$0"
  esac
  if [ -n "${_pip:-}" ]; then
    for _py in "$(dirname "$_az")/python.exe" "$(dirname "$_az")/../python.exe"; do
      if [ -x "$_py" ]; then
        AZ_PY="$_py"
        az() { AZ_INSTALLER="${AZ_INSTALLER:-PIP}" "$AZ_PY" -m azure.cli "$@"; }
        break
      fi
    done
  fi
  unset _az _l1 _l2 _pip _py
fi
