DEV_PROJECT := kosa-dev-$(shell pwd | cksum | cut -d ' ' -f 1)
COMPOSE := docker compose --env-file .env.example -f compose.yaml -f infra/test.compose.yaml
# Source UI runtime (PRJ/docs/source-ui-runtime.md) joins the dev stack when its bundle folder exists.
UI_RUNTIME_HOST_DIR ?= $(HOME)/.local/share/studio-ui-runtime
export UI_RUNTIME_HOST_DIR
UI_RUNTIME := $(if $(wildcard $(UI_RUNTIME_HOST_DIR)),-f infra/ui-runtime.compose.yaml --profile ui-runtime)
# Committed original UI bundles that `make up` installs; public source repos only (this repo is public).
UI_BUNDLES := $(abspath PRJ/infra/native-ui-bundles.tgz)
DEV := NATIVE_UI_AUTH_MODE=supabase STUDIO_DEFAULT_PROJECT=$(DEV_PROJECT) docker compose --env-file .env --env-file .env.supabase -f compose.yaml -f infra/supabase.compose.yaml -f infra/dev.compose.yaml -f infra/native-ui.compose.yaml $(UI_RUNTIME)

.PHONY: help up ps logs down test e2e ui-bundles-export ui-bundles-import

help:
	@printf '%s\n' 'make up    Start Supabase Studio and print its addresses' \
		'make ps    Show local services and ports' \
		'make logs  Follow local service logs' \
		'make down  Stop local services and keep their data' \
		'make test  Run backend tests with an isolated PostgreSQL' \
		'make e2e   Run browser tests with an isolated Studio' \
		'make ui-bundles-export [FILE=...]  Save verified original UI bundles (default: PRJ/infra/native-ui-bundles.tgz)' \
		'make ui-bundles-import [FILE=...]  Install bundles from that file (never overwrites; make up runs it)'

up:
	cd PRJ && $(DEV) --profile supabase-tools run --build --rm --no-deps -T manage python -m app.manage migrate
	cd PRJ && $(DEV) run --build --rm --no-deps -T worker python -m app.prepare_embedding
	cd PRJ && $(DEV) up --build --detach --wait --wait-timeout 120 api worker web pdf-capture ui-builder ui-executor ui-dependencies ui-adapter-executor native-ui $(if $(UI_RUNTIME),ui-runtime)
	@$(if $(wildcard $(UI_BUNDLES)),cd PRJ && $(DEV) exec -T ui-builder python -m app.manage import-ui-bundles < "$(UI_BUNDLES)" \
		|| echo 'warning: some original UI bundles were not installed (see above); make up continues' >&2)
	@cd PRJ && web=$$($(DEV) port web 80) && api=$$($(DEV) port api 8000) && \
		printf 'Web: http://%s/\nAPI: http://%s/docs\n' "$$web" "$$api"
	@$(if $(UI_RUNTIME),cd PRJ && printf 'UI runtime: http://%s/ (bundles: %s)\n' "$$($(DEV) port ui-runtime 80)" "$(UI_RUNTIME_HOST_DIR)")

ps:
	cd PRJ && $(DEV) ps

logs:
	cd PRJ && $(DEV) logs --follow --tail=100

down:
	cd PRJ && $(DEV) down

test:
	@cd PRJ || exit 1; \
		project=kosa-test-$$$$; \
		trap 'result=$$?; $(COMPOSE) -p "$$project" --profile test down --rmi local || exit 1; exit "$$result"' EXIT; \
		trap 'exit 130' INT; trap 'exit 143' TERM; \
		$(COMPOSE) -p "$$project" --profile test run --build --rm test

e2e:
	cd PRJ && sh scripts/e2e.sh

ui-bundles-export ui-bundles-import: FILE ?= $(UI_BUNDLES)

ui-bundles-export:
	@test -n "$(FILE)" || { echo 'FILE=<path> is required' >&2; exit 2; }
	cd PRJ && $(DEV) exec -T ui-builder python -m app.manage export-ui-bundles > "$(abspath $(FILE)).part" \
		|| { echo 'export incomplete: missing or invalid bundles above; partial archive left at $(abspath $(FILE)).part' >&2; exit 1; }
	mv "$(abspath $(FILE)).part" "$(abspath $(FILE))"

ui-bundles-import:
	@test -f "$(FILE)" || { echo 'FILE=<existing path> is required' >&2; exit 2; }
	cd PRJ && $(DEV) exec -T ui-builder python -m app.manage import-ui-bundles < "$(abspath $(FILE))"
