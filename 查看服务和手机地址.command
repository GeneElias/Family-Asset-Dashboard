#!/bin/bash
cd "$(dirname "$0")" || exit 1
.venv/bin/python scripts/macos/manage.py status
printf '\n按回车关闭窗口。'
read -r _
