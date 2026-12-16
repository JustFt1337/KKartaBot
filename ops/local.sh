# Source once per disposable local run. No Telegram token.
unset KK_BOT_TOKEN BOT_TOKEN
export KK_MODE=local
export KK_TEST_SECRET="s1_$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
export KK_PROFILE=synthetic-local KK_SUBJECT=pilot-local KK_TEST_CHAT=1
export KK_UNTIL="$(($(date +%s)+86400))"
export KK_BIND=127.0.0.1 PORT=8080
export KK_DB="$(mktemp -d)/pilot.sqlite"
