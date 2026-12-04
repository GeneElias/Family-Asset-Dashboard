#!/bin/bash
cd "$(dirname "$0")" || exit 1
/bin/bash scripts/macos/setup.sh
mac_result=$?
printf '\n按回车关闭窗口。'
read -r _
exit "$mac_result"
